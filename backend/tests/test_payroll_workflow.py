"""Flujo semanal: activación desde el 4-ene-2027, publicar → reclamaciones (Frappe/acuse) → cierre."""
import hashlib
import hmac
import json
import os
import time as _time
import uuid
from datetime import date, datetime, time, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from app.core.hoy import MX
from app.services.payroll_workflow import plazos

# ---------------------------------------------------------------- fechas (puro)


def test_plazo_publicada_lunes_cierra_miercoles():
    hasta, cierre = plazos(date(2027, 1, 11), 2, time(9), [])
    assert hasta == datetime(2027, 1, 13, 0, 0, tzinfo=MX)       # reclama lunes y martes
    assert cierre == datetime(2027, 1, 13, 9, 0, tzinfo=MX)      # miércoles 09:00


def test_plazo_miercoles_festivo_cierra_jueves():
    hasta, cierre = plazos(date(2027, 1, 11), 2, time(9), [date(2027, 1, 13)])
    assert hasta == datetime(2027, 1, 13, 0, 0, tzinfo=MX)
    assert cierre == datetime(2027, 1, 14, 9, 0, tzinfo=MX)


def test_plazo_nunca_cierra_en_domingo_ni_festivo_seguido():
    # Publicada el viernes 15: el domingo 17 no cuenta y el lunes 18 es festivo → martes 19.
    _, cierre = plazos(date(2027, 1, 15), 2, time(9), [date(2027, 1, 18)])
    assert cierre == datetime(2027, 1, 19, 9, 0, tzinfo=MX)


def test_plazo_publicada_martes():
    hasta, cierre = plazos(date(2027, 1, 12), 2, time(9), [])
    assert hasta == datetime(2027, 1, 14, 0, 0, tzinfo=MX) and cierre.date() == date(2027, 1, 14)


# ---------------------------------------------------------------- integración (adms_test)

DB_URL = os.environ.get("INTEGRATION_DATABASE_URL")
if DB_URL and DB_URL.rstrip("/").split("/")[-1] == "adms_db":
    raise RuntimeError("INTEGRATION_DATABASE_URL apunta a la base de operación; use una base desechable.")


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


def _signed(secret: str, body: dict, ts: int = None):
    raw = json.dumps(body).encode()
    ts = str(ts if ts is not None else int(_time.time()))
    sig = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return raw, {"Content-Type": "application/json", "X-Frappe-Timestamp": ts, "X-Frappe-Signature": sig,
                 "Idempotency-Key": body["solicitud_id"]}


@pytest.mark.skipif(not DB_URL, reason="INTEGRATION_DATABASE_URL no definido")
@pytest.mark.asyncio
async def test_flujo_completo_publicar_reclamar_cerrar(db_session):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text
    from app.api.deps import get_current_user, get_db
    from app.core.config import settings
    from app.main import app
    from app.models.holiday import Holiday
    from app.models.payroll_period import PayrollPeriod
    from app.models.prenomina import CorrectionRequest, PayrollPeriodSnapshot, WebhookDelivery, WebhookEndpoint
    from app.models.user import BiometricUser
    from app.schemas.auth import UserProfile
    from app.services.webhooks import encrypt_secret

    db = db_session
    lunes = date(2030, 3, 4)                      # semana de prueba lejana: sin checadas en adms_test
    period = PayrollPeriod(id=uuid.uuid4(), nombre="Semana prueba flujo", tipo="semanal",
                           fecha_inicio=lunes, fecha_fin=lunes + timedelta(days=6), status="abierto")
    pin = str(800000 + int(uuid.uuid4().int % 99999))
    from app.models.device import Device
    dev = Device(id=uuid.uuid4(), sn=f"T-{uuid.uuid4().hex[:8]}", authorization_status="authorized")
    db.add(dev)
    await db.flush()
    worker = BiometricUser(id=uuid.uuid4(), device_id=dev.id, pin=pin, name="Prueba Flujo", nombres="Prueba", apellido_paterno="Flujo",
                           is_active=True)
    ep = WebhookEndpoint(id=uuid.uuid4(), nombre="Frappe prueba", url="http://frappe.invalid/x",
                         secret_enc=encrypt_secret("s" * 32), activo=True,
                         eventos=["prenomina.tiempos", "prenomina.incidencias", "prenomina.cierre", "correccion.resuelta"])
    db.add_all([period, worker, ep])
    miercoles = lunes + timedelta(days=9)          # miércoles 13 de marzo de 2030
    if not (await db.execute(select(Holiday).where(Holiday.fecha == miercoles))).scalar_one_or_none():
        db.add(Holiday(id=uuid.uuid4(), fecha=miercoles, nombre="Festivo de prueba", tipo="empresa"))
    await db.flush()

    pid = period.id
    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: UserProfile(
        id=uuid.uuid4(), username="admin@t", full_name="Admin Prueba", role="admin", is_superadmin=True)
    W = "app.services.payroll_workflow"
    lunes_sig = datetime.combine(lunes + timedelta(days=7), time(10), tzinfo=MX)   # lunes 11, 10:00
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            # 1. No se activa antes del 4 de enero de 2027
            with patch(f"{W}.hoy_mx", return_value=date(2027, 1, 3)):
                r = await c.put("/api/v1/prenomina/flujo", json={"activo": True})
            assert r.status_code == 409 and "04/01/2027" in r.text
            assert settings.REGISTRO_INICIO == date(2027, 1, 4)

            with patch(f"{W}.hoy_mx", return_value=date(2027, 1, 4)), patch(f"{W}.ahora_mx", return_value=lunes_sig):
                r = await c.put("/api/v1/prenomina/flujo", json={"activo": True})
            assert r.status_code == 200 and r.json()["activo"] is True, r.text

            # 2. No se publica antes de que termine la semana
            with patch(f"{W}.hoy_mx", return_value=lunes + timedelta(days=6)), \
                 patch(f"{W}._recalcular", new_callable=AsyncMock):
                r = await c.put(f"/api/v1/payroll-periods/{pid}/publicar")
            assert r.status_code == 409 and "termina" in r.text

            # 3. Publicar el lunes siguiente: v1 "publicado", plazo hasta el miércoles; miércoles festivo → jueves
            with patch(f"{W}.hoy_mx", return_value=lunes_sig.date()), patch(f"{W}.ahora_mx", return_value=lunes_sig), \
                 patch(f"{W}._recalcular", new_callable=AsyncMock):
                r = await c.put(f"/api/v1/payroll-periods/{pid}/publicar")
            assert r.status_code == 200, r.text
            p = r.json()
            assert p["status"] == "publicado" and p["version"] == 1
            assert datetime.fromisoformat(p["reclamaciones_hasta"]) == datetime(2030, 3, 13, tzinfo=MX)
            assert datetime.fromisoformat(p["cierre_programado"]) == datetime(2030, 3, 14, 9, tzinfo=MX)
            snap1 = (await db.execute(select(PayrollPeriodSnapshot).where(
                PayrollPeriodSnapshot.period_id == pid, PayrollPeriodSnapshot.version == 1))).scalar_one()
            assert json.loads(snap1.payload)["periodo"]["estado"] == "publicado"
            evs = (await db.execute(select(WebhookDelivery.evento).where(WebhookDelivery.period_id == pid,
                                                       WebhookDelivery.endpoint_id == ep.id))).scalars().all()
            assert sorted(evs) == ["prenomina.incidencias", "prenomina.tiempos"]   # para verla; aún no se paga

            # Sin cambios no hay "versión corregida"
            with patch(f"{W}.hoy_mx", return_value=lunes_sig.date()), patch(f"{W}._recalcular", new_callable=AsyncMock):
                r = await c.put(f"/api/v1/payroll-periods/{pid}/publicar")
            assert r.status_code == 409 and "No hay cambios" in r.text

            # Un administrador extiende el plazo: hasta el jueves 14 → cierre el viernes 15 a las 09:00
            r = await c.put(f"/api/v1/payroll-periods/{pid}/plazo", json={"hasta": "2030-03-14", "motivo": "Trabajadores de viaje"})
            assert r.status_code == 200, r.text
            assert datetime.fromisoformat(r.json()["reclamaciones_hasta"]) == datetime(2030, 3, 15, tzinfo=MX)
            assert datetime.fromisoformat(r.json()["cierre_programado"]) == datetime(2030, 3, 15, 9, tzinfo=MX)

            # 4. Reclamación desde Frappe
            body = {"esquema": "adms.correccion.v1", "solicitud_id": str(uuid.uuid4()), "pin": pin,
                    "fecha": (lunes + timedelta(days=2)).isoformat(), "tipo": "checada_faltante",
                    "hora_propuesta": "08:00", "sentido_propuesto": "entrada",
                    "motivo": "Checé a las 8:00 y no aparece mi entrada", "solicitado_por": "Prueba Flujo",
                    "referencia": {"periodo_id": str(pid), "version": 1, "documento_sha256": snap1.payload_hash}}
            raw, h = _signed("c" * 32, body)
            r = await c.post("/api/v1/correcciones", content=raw, headers=h)
            assert r.status_code == 503                                   # sin secreto configurado
            r = await c.put("/api/v1/prenomina/flujo/secreto-correcciones", json={"secreto": "c" * 32})
            assert r.status_code == 200
            r = await c.post("/api/v1/correcciones", content=raw, headers={**h, "X-Frappe-Signature": "sha256=00"})
            assert r.status_code == 401
            raw_old, h_old = _signed("c" * 32, body, ts=int(_time.time()) - 600)
            assert (await c.post("/api/v1/correcciones", content=raw_old, headers=h_old)).status_code == 401
            mal = {**body, "solicitud_id": str(uuid.uuid4()), "referencia": {**body["referencia"], "documento_sha256": "0" * 64}}
            raw_m, h_m = _signed("c" * 32, mal)
            r = await c.post("/api/v1/correcciones", content=raw_m, headers=h_m)
            assert r.status_code == 422 and r.json()["error"] == "documento_no_coincide"
            fuera = {**body, "solicitud_id": str(uuid.uuid4()), "fecha": (lunes - timedelta(days=1)).isoformat()}
            raw_f, h_f = _signed("c" * 32, fuera)
            assert (await c.post("/api/v1/correcciones", content=raw_f, headers=h_f)).status_code in (409, 422)

            r = await c.post("/api/v1/correcciones", content=raw, headers=h)
            assert r.status_code == 202, r.text
            folio = r.json()["folio"]
            assert folio == "REC-20300304-001"
            r = await c.post("/api/v1/correcciones", content=raw, headers=h)          # reintento de Frappe
            assert r.status_code == 202 and r.json()["duplicado"] is True and r.json()["folio"] == folio

            # 5. Reclamación en persona
            r = await c.post(f"/api/v1/payroll-periods/{pid}/correcciones",
                             json={"pin": pin, "motivo": "Dice que el jueves salió a las 18:00", "tipo": "otro"})
            assert r.status_code == 201, r.text
            presencial = r.json()

            # 6. No se cierra con el plazo abierto ni con reclamaciones pendientes
            r = await c.put(f"/api/v1/payroll-periods/{pid}/close")
            assert r.status_code == 409 and "plazo" in r.text
            await db.execute(text("UPDATE payroll_periods SET reclamaciones_hasta = now() - interval '1 minute', "
                                  "cierre_programado = now() - interval '1 minute' WHERE id = :i"), {"i": pid})
            await db.commit()  # (sólo cierra el savepoint de la prueba)
            db.expire_all()
            r = await c.put(f"/api/v1/payroll-periods/{pid}/close")
            assert r.status_code == 400 and "reclamaci" in r.text
            # el cierre automático tampoco: deja anotado por qué
            from app.services.payroll_workflow import cerrar_vencidos
            with patch(f"{W}._recalcular", new_callable=AsyncMock):
                res = await cerrar_vencidos(db)
            assert any("bloqueado" in x for x in res)
            await db.refresh(period)
            assert period.status == "publicado" and "reclamaci" in (period.cierre_bloqueo or "")

            # Después del plazo ya no se aceptan reclamaciones
            tarde = {**body, "solicitud_id": str(uuid.uuid4())}
            raw_t, h_t = _signed("c" * 32, tarde)
            r = await c.post("/api/v1/correcciones", content=raw_t, headers=h_t)
            assert r.status_code == 409 and r.json()["error"] == "plazo_vencido"

            # 7. Resolver: la de Frappe genera la respuesta firmada; resuelta ya no cambia
            corr = (await db.execute(select(CorrectionRequest).where(CorrectionRequest.folio == folio))).scalar_one()
            r = await c.put(f"/api/v1/correcciones/{corr.id}/resolver",
                            json={"estatus": "aprobada", "comentario": "Se agrega la entrada con ajuste aprobado"})
            assert r.status_code == 200 and r.json()["estatus"] == "aprobada"
            d = (await db.execute(select(WebhookDelivery).where(WebhookDelivery.correction_id == corr.id,
                                                       WebhookDelivery.endpoint_id == ep.id))).scalar_one()
            await db.refresh(corr)
            doc = json.loads(corr.resolucion)
            assert d.evento == "correccion.resuelta" and doc["solicitud_id"] == body["solicitud_id"]
            assert hashlib.sha256(corr.resolucion.encode()).hexdigest() == d.body_hash
            assert (await c.put(f"/api/v1/correcciones/{corr.id}/resolver",
                                json={"estatus": "rechazada", "comentario": "otra vez"})).status_code == 409
            r = await c.put(f"/api/v1/correcciones/{presencial['id']}/resolver",
                            json={"estatus": "rechazada", "comentario": "El reloj registra la salida a las 17:30"})
            assert r.status_code == 200
            # La base impide alterar lo que el trabajador reclamó o borrar la reclamación
            from sqlalchemy.exc import DBAPIError
            for sql in ("UPDATE correction_requests SET motivo = 'otro' WHERE id = :i",
                        "DELETE FROM correction_requests WHERE id = :i"):
                sp = await db.begin_nested()
                with pytest.raises(DBAPIError):
                    await db.execute(text(sql), {"i": corr.id})
                await sp.rollback()

            # 8. Cierre: sin cambios desde la versión publicada no hay versión nueva; se confirma la v1
            with patch(f"{W}._recalcular", new_callable=AsyncMock):
                r = await c.put(f"/api/v1/payroll-periods/{pid}/close")
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "cerrado" and r.json()["version"] == 1 and r.json()["cierre_bloqueo"] is None
            cierre = (await db.execute(select(WebhookDelivery).where(
                WebhookDelivery.period_id == pid, WebhookDelivery.endpoint_id == ep.id,
                WebhookDelivery.evento == "prenomina.cierre"))).scalar_one()
            cb = json.loads(cierre.body)
            assert (cb["periodo_id"], cb["version"], cb["documento_sha256"]) == (str(pid), 1, snap1.payload_hash)
            assert cb["cerrada_en"] and hashlib.sha256(cierre.body.encode()).hexdigest() == cierre.body_hash
            # El cierre no sale antes que los datos de esa versión
            from app.services.webhooks import deliver
            client_mock = AsyncMock()
            d = await deliver(db, cierre.id, client=client_mock)
            assert d.status == "pendiente" and d.attempts == 0 and "En espera" in d.last_error
            client_mock.post.assert_not_called()

            # Al cerrar no se generan acuses nuevos: los firmados son los de la versión publicada
            from app.models.prenomina import PayrollAcknowledgment
            assert not (await db.execute(select(PayrollAcknowledgment).where(
                PayrollAcknowledgment.period_id == pid, PayrollAcknowledgment.version == 2))).scalars().all()

            # 9. Con la semana cerrada ya no hay reclamaciones
            r = await c.post(f"/api/v1/payroll-periods/{pid}/correcciones",
                             json={"pin": pin, "motivo": "Reclamo tardío del lunes"})
            assert r.status_code == 409
    finally:
        app.dependency_overrides.clear()
