"""Aviso de privacidad y consentimiento para la huella. Integración sobre adms_test."""
import os
import uuid
from datetime import date

import pytest
import pytest_asyncio

from app.services import privacy

DB_URL = os.environ.get("INTEGRATION_DATABASE_URL")
if DB_URL and DB_URL.rstrip("/").split("/")[-1] == "adms_db":
    raise RuntimeError("INTEGRATION_DATABASE_URL apunta a la base de operación; use una base desechable.")


def test_aviso_contiene_elementos_del_art_15():
    company = {"empresa_nombre": "EMPRESA DE PRUEBA SA DE CV", "centro_domicilio": "Calle 1, CDMX",
               "privacidad_correo": "datos@prueba.mx"}
    texto = "\n".join(t + " " + " ".join(ps) for t, ps in privacy.aviso_secciones(company))
    for necesario in ("EMPRESA DE PRUEBA", "Calle 1", "sensibles", "Finalidades", "ARCO", "20 días hábiles",
                      "revocar", "Cambios a este aviso", "plantilla", "tinta", "recibos de nómina", "no puede prestarse",
                      "de forma manual", "conformidad"):
        assert necesario in texto, necesario
    h1 = privacy.aviso_hash(company)
    assert h1 == privacy.aviso_hash(dict(company)) and len(h1) == 64
    assert privacy.aviso_hash({**company, "empresa_nombre": "OTRA"}) != h1
    assert privacy.build_pdf(company)[:4] == b"%PDF"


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


@pytest.mark.skipif(not DB_URL, reason="INTEGRATION_DATABASE_URL no definido")
@pytest.mark.asyncio
async def test_consentimiento_enrolamiento_y_revocacion(db_session):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text
    from sqlalchemy.exc import DBAPIError

    from app.api.deps import get_current_user, get_db
    from app.main import app
    from app.models.command import DeviceCommand
    from app.models.device import Device
    from app.models.fingerprint import Fingerprint
    from app.models.user import BiometricUser
    from app.schemas.auth import UserProfile

    db = db_session
    dev = Device(id=uuid.uuid4(), sn=f"T-{uuid.uuid4().hex[:8]}", authorization_status="authorized")
    db.add(dev)
    await db.flush()
    pin = str(600000 + int(uuid.uuid4().int % 99999))
    u = BiometricUser(id=uuid.uuid4(), device_id=dev.id, pin=pin, name="PRUEBA PRIVACIDAD", nombres="Prueba",
                      apellido_paterno="Privacidad", is_active=True)
    db.add(u)
    await db.flush()
    db.add(Fingerprint(id=uuid.uuid4(), biometric_user_id=u.id, fid=6, size=10, valid=1, template_encrypted="x"))
    await db.flush()
    dev_id, uid = str(dev.id), u.id
    await db.commit()   # el endpoint hace rollback ante errores: los datos base deben quedar confirmados

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: UserProfile(
        id=uuid.uuid4(), username="admin@t", full_name="Admin Prueba", role="admin", is_superadmin=True)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            # Sin consentimiento no se puede enrolar
            r = await c.post(f"/api/v1/users/{pin}/enroll-fingerprint", json={"device_id": dev_id, "fid": 6})
            assert r.status_code == 409 and "acuse" in r.text

            r = await c.get(f"/api/v1/privacidad/formatos.pdf?pin={pin}")
            assert r.status_code == 200 and r.content[:4] == b"%PDF"

            # Fecha futura
            r = await c.post("/api/v1/privacidad/consentimientos", json={"pin": pin, "tipo": "otorgado",
                             "biometrico_reloj": True, "huella_documentos": True, "fecha_firma": "2099-01-01"})
            assert r.status_code == 422

            r = await c.post("/api/v1/privacidad/consentimientos", json={"pin": pin, "tipo": "otorgado",
                             "biometrico_reloj": True, "huella_documentos": True, "fecha_firma": "2026-12-01"})
            assert r.status_code == 201, r.text
            folio = r.json()["folio"]
            assert folio.startswith("PRIV-") and r.json()["estado"]["biometrico_reloj"] is True

            r = await c.post(f"/api/v1/users/{pin}/enroll-fingerprint", json={"device_id": dev_id, "fid": 6})
            assert r.status_code != 409 or "acuse" not in r.text

            # El consentimiento no se edita ni se borra
            with pytest.raises(DBAPIError):
                async with db.begin_nested():
                    await db.execute(text("UPDATE privacy_consents SET biometrico_reloj = false WHERE folio = :f"), {"f": folio})
            with pytest.raises(DBAPIError):
                async with db.begin_nested():
                    await db.execute(text("DELETE FROM privacy_consents WHERE folio = :f"), {"f": folio})

            est = (await c.get("/api/v1/privacidad/estado")).json()
            fila = next(x for x in est["trabajadores"] if x["pin"] == pin)
            assert fila["estado"] == "otorgado" and fila["aviso_vigente"] is True

            # El acuse de conformidad no se revoca; la plantilla se conserva
            r = await c.post("/api/v1/privacidad/consentimientos", json={"pin": pin, "tipo": "revocado", "fecha_firma": "2026-12-10"})
            assert r.status_code == 422 and "ARCO" in r.text
            assert (await db.execute(select(Fingerprint).where(Fingerprint.biometric_user_id == uid))).scalars().all()
            h = (await c.get(f"/api/v1/privacidad/consentimientos/{pin}")).json()
            assert [x["tipo"] for x in h["historial"]] == ["otorgado"]
            assert h["estado"]["biometrico_reloj"] is True and h["estado"]["huella_documentos"] is True
    finally:
        app.dependency_overrides.clear()
