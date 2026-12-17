"""Doble verificación (TOTP) y bloqueo por intentos fallidos."""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pyotp
import pytest
import pytest_asyncio

from app.models.user_profile import UserProfileModel
from app.services import mfa

DB_URL = os.environ.get("INTEGRATION_DATABASE_URL")
if DB_URL and DB_URL.rstrip("/").split("/")[-1] == "adms_db":
    raise RuntimeError("INTEGRATION_DATABASE_URL apunta a la base de operación; use una base desechable.")

T0 = 1_800_000_000.0  # instante fijo, múltiplo de 30 s


def usuario(role="admin", superadmin=False) -> UserProfileModel:
    return UserProfileModel(id=uuid.uuid4(), username="a@t", full_name="A", role=role, hashed_password="x",
                            is_superadmin=superadmin, mfa_activo=False, login_fallidos=0)


def semilla(u):
    s, uri, svg = mfa.nueva_semilla(u)
    assert uri.startswith("otpauth://totp/") and "issuer=" in uri and svg.startswith("<svg")
    assert s not in (u.mfa_secreto or "")  # la semilla se guarda cifrada
    return pyotp.TOTP(s)


def test_codigo_valido_una_sola_vez_y_con_desfase():
    u = usuario()
    totp = semilla(u)
    assert mfa.verificar_totp(u, totp.at(T0), ahora=T0)
    assert not mfa.verificar_totp(u, totp.at(T0), ahora=T0)            # repetido
    assert mfa.verificar_totp(u, totp.at(T0 + 30), ahora=T0 + 50)      # el siguiente sí
    assert not mfa.verificar_totp(u, totp.at(T0 - 60), ahora=T0 + 60)  # muy viejo
    assert not mfa.verificar_totp(u, "12345", ahora=T0) and not mfa.verificar_totp(u, "abcdef", ahora=T0)


def test_un_intervalo_de_desfase_se_acepta():
    u = usuario()
    totp = semilla(u)
    assert mfa.verificar_totp(u, totp.at(T0 - 30), ahora=T0 + 5)  # celular 30 s atrasado


def test_activar_y_codigos_de_recuperacion():
    u = usuario()
    totp = pyotp.TOTP(mfa.nueva_semilla(u)[0])
    assert mfa.activar(u, "000000") is None and not u.mfa_activo
    codigos = mfa.activar(u, totp.now())
    assert u.mfa_activo and len(codigos) == 10 and len(set(codigos)) == 10
    assert all(len(c) == 11 and c[5] == "-" for c in codigos)
    assert codigos[0] not in str(u.mfa_recuperacion)  # solo hashes
    assert mfa.verificar(u, codigos[0].upper().replace("-", " "))  # tolera mayúsculas y separadores
    assert not mfa.verificar(u, codigos[0])                        # un solo uso
    assert mfa.estado(u)["codigos_recuperacion_restantes"] == 9


def test_requerido_solo_para_administradores():
    assert mfa.requerido(usuario("admin")) and mfa.requerido(usuario("rh", superadmin=True))
    assert not mfa.requerido(usuario("supervisor")) and not mfa.requerido(usuario("consulta"))
    u = usuario("admin")
    assert mfa.pendiente_configurar(u)
    u.mfa_activo = True
    assert not mfa.pendiente_configurar(u)


def test_bloqueo_tras_intentos_fallidos():
    u = usuario()
    ahora = datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc)
    for _ in range(4):
        mfa.registrar_fallo(u, ahora)
    assert mfa.bloqueado(u, ahora) is None
    mfa.registrar_fallo(u, ahora)
    assert mfa.bloqueado(u, ahora) == 16 and mfa.bloqueado(u, ahora + timedelta(minutes=14, seconds=30)) == 1
    assert mfa.bloqueado(u, ahora + timedelta(minutes=15)) is None
    mfa.registrar_exito(u)
    assert u.login_fallidos == 0 and u.bloqueado_hasta is None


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
async def test_flujo_completo_de_inicio_de_sesion(db_session):
    from httpx import ASGITransport, AsyncClient

    from app.api.deps import get_db
    from app.core.security import get_password_hash
    from app.main import app

    db = db_session
    correo = f"mfa-{uuid.uuid4().hex[:8]}@prueba.mx"
    clave = "ClaveSegura123!"
    db.add(UserProfileModel(id=uuid.uuid4(), username=correo, full_name="Admin MFA", role="admin",
                            hashed_password=get_password_hash(clave), is_active=True))
    await db.commit()

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            login = lambda **kw: c.post("/api/v1/auth/login", json={"username": correo, "password": clave, **kw})
            r = await login()
            assert r.status_code == 200 and r.json()["user"]["mfa_pendiente"] is True
            h = {"Authorization": f"Bearer {r.json()['access_token']}"}
            # Sin configurar la doble verificación, solo puede ir a configurarla
            assert (await c.get("/api/v1/users", headers=h)).json()["detail"] == "mfa_configuracion_requerida"
            assert (await c.get("/api/v1/auth/me", headers=h)).status_code == 200

            assert (await c.post("/api/v1/auth/2fa/iniciar", headers=h, json={"password": "mala"})).status_code == 400
            r = await c.post("/api/v1/auth/2fa/iniciar", headers=h, json={"password": clave})
            totp = pyotp.TOTP(r.json()["semilla"])
            r = await c.post("/api/v1/auth/2fa/activar", headers=h, json={"codigo": totp.now()})
            assert r.status_code == 200, r.text
            recuperacion = r.json()["codigos_recuperacion"]
            h2 = {"Authorization": f"Bearer {r.json()['sesion']['access_token']}"}
            assert (await c.get("/api/v1/users?limit=1", headers=h2)).status_code == 200
            # La sesión abierta sin segundo factor ya no sirve
            assert (await c.get("/api/v1/auth/me", headers=h)).status_code == 401

            assert (await login()).json()["detail"] == "mfa_requerido"
            assert (await login(codigo=totp.now())).status_code == 401  # ese código ya se usó al activar
            r = await login(codigo=recuperacion[0])
            assert r.status_code == 200 and r.json()["user"]["mfa_activo"] is True

            # 5 fallos bloquean la cuenta, aun con la contraseña correcta
            for _ in range(5):
                await c.post("/api/v1/auth/login", json={"username": correo, "password": "incorrecta"})
            r = await login(codigo=recuperacion[1])
            assert r.status_code == 429 and "bloqueada" in r.json()["detail"]
    finally:
        app.dependency_overrides.clear()
