"""Trabajadores enviados por Frappe → ADMS (POST /api/v1/empleados, firmado). Corre sobre adms_test."""
import hashlib
import hmac
import json
import os
import time as _time
import uuid

import pytest
import pytest_asyncio

DB_URL = os.environ.get("INTEGRATION_DATABASE_URL")
if DB_URL and DB_URL.rstrip("/").split("/")[-1] == "adms_db":
    raise RuntimeError("INTEGRATION_DATABASE_URL apunta a la base de operación; use una base desechable.")

SECRET = "e" * 32


@pytest_asyncio.fixture
async def db_session():
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    url = DB_URL if "+asyncpg" in DB_URL else DB_URL.replace("postgresql://", "postgresql+asyncpg://")
    engine = create_async_engine(url)
    conn = await engine.connect()
    tr = await conn.begin()
    session = AsyncSession(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        await session.close()
        await tr.rollback()
        await conn.close()
        await engine.dispose()


def _signed(body: dict, secret: str = SECRET, ts: int = None):
    raw = json.dumps(body, ensure_ascii=False).encode()
    ts = str(ts if ts is not None else int(_time.time()))
    sig = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return raw, {"Content-Type": "application/json", "X-Frappe-Timestamp": ts, "X-Frappe-Signature": sig}


def _emp(emp_id: str, **kw) -> dict:
    base = {"esquema": "frappe.empleado.v1", "evento": "empleado.upsert", "empleado_id": emp_id,
            "nombres": "Ana María", "apellido_paterno": "López", "apellido_materno": "Ruiz",
            "fecha_ingreso": "2026-11-02", "estatus": "activo", "puesto": "Operaria"}
    base.update(kw)
    return base


@pytest.mark.skipif(not DB_URL, reason="INTEGRATION_DATABASE_URL no definido")
@pytest.mark.asyncio
async def test_alta_actualizacion_baja_desde_frappe(db_session):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text

    from app.api.deps import get_current_user, get_db
    from app.main import app
    from app.models.command import DeviceCommand
    from app.models.device import Device
    from app.models.user import BiometricUser
    from app.schemas.auth import UserProfile

    db = db_session
    dev = Device(id=uuid.uuid4(), sn=f"T-{uuid.uuid4().hex[:8]}", authorization_status="authorized")
    db.add(dev)
    await db.flush()
    # Trabajador que ya existía en ADMS antes de la integración (se liga por PIN, no se duplica).
    pin_viejo = str(700000 + int(uuid.uuid4().int % 99999))
    viejo = BiometricUser(id=uuid.uuid4(), device_id=dev.id, pin=pin_viejo, name="JUAN PEREZ", nombres="Juan",
                          apellido_paterno="Pérez", curp="PEGJ800101HDFRRN09", is_active=True)
    db.add(viejo)
    await db.flush()

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: UserProfile(
        id=uuid.uuid4(), username="admin@t", full_name="Admin Prueba", role="admin", is_superadmin=True)
    sfx = uuid.uuid4().hex[:6]
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            await db.execute(text("DELETE FROM app_settings WHERE key = 'empleados_secret'"))
            raw, h = _signed(_emp(f"HR-EMP-A{sfx}"))
            r = await c.post("/api/v1/empleados", content=raw, headers=h)
            assert r.status_code == 503

            assert (await c.put("/api/v1/empleados/secreto", json={"secreto": SECRET})).status_code == 200
            assert (await c.get("/api/v1/empleados/secreto")).json() == {"configurado": True}

            # Firma mala y marca de tiempo vieja
            r = await c.post("/api/v1/empleados", content=raw, headers={**h, "X-Frappe-Signature": "sha256=00"})
            assert r.status_code == 401
            raw_old, h_old = _signed(_emp(f"HR-EMP-A{sfx}"), ts=int(_time.time()) - 3600)
            assert (await c.post("/api/v1/empleados", content=raw_old, headers=h_old)).status_code == 401

            # Alta sin PIN: ADMS lo asigna y lo devuelve
            r = await c.post("/api/v1/empleados", content=raw, headers=h)
            assert r.status_code == 200, r.text
            j = r.json()
            assert j["accion"] == "creado" and j["pin"].isdigit()
            assert any("PIN" in a for a in j["avisos"]) and any("turno" in a for a in j["avisos"])
            pin_a = j["pin"]
            u = (await db.execute(select(BiometricUser).where(BiometricUser.frappe_employee_id == f"HR-EMP-A{sfx}"))).scalar_one()
            assert u.name == "ANA MARÍA LÓPEZ RUIZ" and u.puesto == "Operaria" and str(u.fecha_alta) == "2026-11-02"
            assert u.salario_diario is None
            cmds = (await db.execute(select(DeviceCommand.cmd_text).where(DeviceCommand.device_id == u.device_id,
                    DeviceCommand.cmd_text.like(f"DATA UPDATE USERINFO PIN={pin_a}\t%")))).scalars().all()
            assert len(cmds) == 1

            # Reenvío idéntico: sin cambios y sin otra orden al reloj
            raw2, h2 = _signed(_emp(f"HR-EMP-A{sfx}", pin=pin_a))
            j = (await c.post("/api/v1/empleados", content=raw2, headers=h2)).json()
            assert j["accion"] == "sin_cambios" and j["pin"] == pin_a
            cmds = (await db.execute(select(DeviceCommand).where(DeviceCommand.cmd_text.like(f"DATA UPDATE USERINFO PIN={pin_a}\t%")))).scalars().all()
            assert len(cmds) == 1

            # Cambiar el PIN desde Frappe no se permite
            raw3, h3 = _signed(_emp(f"HR-EMP-A{sfx}", pin="999999998"))
            r = await c.post("/api/v1/empleados", content=raw3, headers=h3)
            assert r.status_code == 409 and r.json()["error"] == "cambio_de_pin"

            # Cambio de nombre → actualizado y nueva orden al reloj
            raw4, h4 = _signed(_emp(f"HR-EMP-A{sfx}", apellido_materno="Díaz"))
            j = (await c.post("/api/v1/empleados", content=raw4, headers=h4)).json()
            assert j["accion"] == "actualizado"
            cmds = (await db.execute(select(DeviceCommand).where(DeviceCommand.cmd_text.like(f"DATA UPDATE USERINFO PIN={pin_a}\t%")))).scalars().all()
            assert len(cmds) == 2

            # Datos inválidos
            raw5, h5 = _signed(_emp(f"HR-EMP-B{sfx}", curp="NOVALIDA"))
            r = await c.post("/api/v1/empleados", content=raw5, headers=h5)
            assert r.status_code == 422 and r.json()["errores"]

            # Trabajador existente: se liga por PIN si la CURP coincide; con otra CURP se rechaza
            raw6, h6 = _signed(_emp(f"HR-EMP-C{sfx}", pin=pin_viejo, nombres="Juan", apellido_paterno="Pérez",
                                    apellido_materno="Gómez", curp="PEGJ800101HDFRRN08"))
            r = await c.post("/api/v1/empleados", content=raw6, headers=h6)
            assert r.status_code == 409 and r.json()["error"] == "curp_no_coincide"
            raw7, h7 = _signed(_emp(f"HR-EMP-C{sfx}", pin=pin_viejo, nombres="Juan", apellido_paterno="Pérez",
                                    apellido_materno="Gómez", curp="PEGJ800101HDFRRN09"))
            j = (await c.post("/api/v1/empleados", content=raw7, headers=h7)).json()
            assert j["accion"] == "actualizado" and j["adms_id"] == str(viejo.id)
            n = (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin_viejo))).scalars().all()
            assert len(n) == 1 and n[0].frappe_employee_id == f"HR-EMP-C{sfx}"
            # Ese PIN ya no puede ligarse a otro empleado de Frappe
            raw8, h8 = _signed(_emp(f"HR-EMP-D{sfx}", pin=pin_viejo))
            r = await c.post("/api/v1/empleados", content=raw8, headers=h8)
            assert r.status_code == 409 and r.json()["error"] == "pin_en_uso"

            # Baja: desactiva, quita del reloj y conserva el registro
            raw9, h9 = _signed({"esquema": "frappe.empleado.v1", "evento": "empleado.baja",
                                "empleado_id": f"HR-EMP-A{sfx}", "estatus": "baja", "fecha_baja": "2026-12-15"})
            j = (await c.post("/api/v1/empleados", content=raw9, headers=h9)).json()
            assert j["accion"] == "baja" and j["activo"] is False
            await db.refresh(u)
            assert u.is_active is False and str(u.fecha_baja) == "2026-12-15"
            borrar = (await db.execute(select(DeviceCommand).where(DeviceCommand.cmd_text == f"DATA DELETE USERINFO PIN={pin_a}"))).scalars().all()
            assert len(borrar) == 1
            j = (await c.post("/api/v1/empleados", content=raw9, headers=h9)).json()
            assert j["accion"] == "sin_cambios"
            raw10, h10 = _signed({"esquema": "frappe.empleado.v1", "evento": "empleado.baja", "empleado_id": "NO-EXISTE"})
            assert (await c.post("/api/v1/empleados", content=raw10, headers=h10)).status_code == 404

            # Carga masiva: un renglón malo no detiene a los demás
            bulk = {"esquema": "frappe.empleados.v1", "evento": "empleados.sincronizar", "empleados": [
                {k: v for k, v in _emp(f"HR-EMP-E{sfx}", nombres="Luis", apellido_materno="Sol").items() if k != "esquema"},
                {k: v for k, v in _emp(f"HR-EMP-F{sfx}", curp="MALA").items() if k != "esquema"},
                {k: v for k, v in _emp(f"HR-EMP-A{sfx}", estatus="activo", apellido_materno="Díaz").items() if k != "esquema"},
            ]}
            rawb, hb = _signed(bulk)
            jb = (await c.post("/api/v1/empleados", content=rawb, headers=hb)).json()
            assert jb["total"] == 3 and jb["creados"] == 1 and jb["errores"] == 1 and jb["actualizados"] == 1
            assert jb["ok"] is False
            await db.refresh(u)
            assert u.is_active is True and u.fecha_baja is None     # reactivado
            assert any("huellas" in a for a in jb["resultados"][2]["avisos"])
            pins = {x["pin"] for x in jb["resultados"] if x.get("ok")}
            assert len(pins) == 2

            # Esquema desconocido
            rawx, hx = _signed({"esquema": "otro"})
            assert (await c.post("/api/v1/empleados", content=rawx, headers=hx)).status_code == 422
    finally:
        app.dependency_overrides.clear()
