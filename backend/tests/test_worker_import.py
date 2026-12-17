"""Importación de trabajadores desde Excel: plantilla, lectura y validación."""
import io
import os
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
from openpyxl import load_workbook

from app.services import worker_import as wi

HOY = date(2026, 12, 17)
TURNOS = {"turno general": SimpleNamespace(nombre="Turno General"), "nocturno": SimpleNamespace(nombre="Nocturno")}
CURP_OK = "PELJ850315HDFRPN01"


def _row(**kw):
    base = {"pin": "101", "nombres": "JUAN", "apellido_paterno": "PÉREZ", "fecha_alta": "2022-03-15",
            "turno": "Turno General", "puesto": "Operador", "curp": CURP_OK}
    base.update(kw)
    return base


def _check(rows, existentes=None, mode="upsert"):
    return wi.validate_rows(rows, existentes or {}, TURNOS, HOY, mode)


# ---------------------------------------------------------------- plantilla y lectura

def test_template_roundtrip_keeps_leading_zeros_and_dates():
    content = wi.build_template(["Turno General"], [{
        "pin": "7", "nombres": "ANA", "apellido_paterno": "RUIZ", "fecha_alta": date(2024, 1, 2),
        "codigo_postal": "06000", "nss_imss": "01234567890", "salario_diario": 315.04, "turno": "Turno General",
    }])
    wb = load_workbook(io.BytesIO(content))
    assert wb.sheetnames == ["Trabajadores", "Catálogos", "Instrucciones"]
    ws = wb["Trabajadores"]
    assert ws["A1"].value == "PIN *"
    assert ws.data_validations.dataValidation  # listas de turno/estado y fechas

    rows = wi.parse_xlsx(content)
    assert len(rows) == 1
    r = rows[0]
    assert r["fila"] == 2 and r["pin"] == "7"
    assert r["codigo_postal"] == "06000" and r["nss_imss"] == "01234567890"
    assert r["fecha_alta"] == "2024-01-02"
    assert r["salario_diario"] == "315.04"


def test_numeric_cells_recover_leading_zeros_and_dates():
    from openpyxl import Workbook
    from datetime import datetime
    wb = Workbook()
    ws = wb.active
    ws.append(["PIN *", "C.P.", "NSS (IMSS)", "Fecha de alta *", "Nombre(s) *"])
    ws.append([101, 6000, 1234567890, datetime(2023, 5, 1), "LUIS"])
    ws.append([None, None, None, None, None])  # renglón vacío: se ignora
    buf = io.BytesIO()
    wb.save(buf)
    rows = wi.parse_xlsx(buf.getvalue())
    assert rows == [{"fila": 2, "pin": "101", "codigo_postal": "06000", "nss_imss": "01234567890",
                     "fecha_alta": "2023-05-01", "nombres": "LUIS"}]


def test_file_without_pin_column_is_rejected():
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["Nombre", "Apellido"])
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(wi.ArchivoInvalido):
        wi.parse_xlsx(buf.getvalue())
    with pytest.raises(wi.ArchivoInvalido):
        wi.parse_xlsx(b"esto no es excel")


# ---------------------------------------------------------------- validación

def test_valid_row_is_created_without_errors():
    [r] = _check([_row()])
    assert r.accion == "crear" and r.errores == [] and r.avisos == []


@pytest.mark.parametrize("campo,valor,texto", [
    ("pin", "", "Falta el PIN"),
    ("pin", "A12", "PIN «A12» no válido"),
    ("curp", "PELJ850315", "CURP"),
    ("rfc", "PEL850315", "RFC"),
    ("nss_imss", "123", "NSS"),
    ("codigo_postal", "6000", "C.P."),
    ("fecha_alta", "31/02/2024", "Fecha de alta"),
    ("turno", "Turno Fantasma", "no existe"),
    ("salario_diario", "abc", "no es un número"),
    ("salario_diario", "-5", "mayor a cero"),
])
def test_invalid_fields_are_errors(campo, valor, texto):
    [r] = _check([_row(**{campo: valor})])
    assert r.accion == "error"
    assert any(texto in e for e in r.errores), r.errores


def test_new_worker_without_name_is_error():
    [r] = _check([{"pin": "5", "turno": "Turno General"}])
    assert any("Falta el nombre" in e for e in r.errores)


def test_duplicates_in_file_and_against_database():
    rows = [_row(pin="1", numero_trabajador="E1"),
            _row(pin="1", curp="GAHM900801MDFRRN02", numero_trabajador="E2"),
            _row(pin="2", curp=CURP_OK, numero_trabajador="E1")]
    r1, r2, r3 = _check(rows)
    assert r1.errores == []
    assert any("PIN repetido" in e and "fila 2" in e for e in r2.errores)
    assert any("CURP repetida" in e for e in r3.errores)
    assert any("No. trabajador repetido" in e for e in r3.errores)

    existentes = {"9": {"activo": True, "curp": CURP_OK, "numero_trabajador": "E9", "tiene_turno": True}}
    [r] = _check([_row(pin="10", numero_trabajador="E9")], existentes)
    assert any("PIN 9" in e for e in r.errores)


def test_age_rules():
    [r] = _check([_row(fecha_nacimiento="2015-01-01", curp=None)])
    assert any("menores de 15" in e for e in r.errores)
    [r] = _check([_row(fecha_nacimiento="2010-01-01", fecha_alta="2026-12-01", curp=None)])
    assert r.errores == [] and any("Menor de edad (16" in a for a in r.avisos)
    [r] = _check([_row(fecha_nacimiento="1985-03-16")])
    assert any("no coincide con la CURP" in a for a in r.avisos)


def test_warnings_do_not_block():
    [r] = _check([_row(turno=None, puesto=None, curp=None, fecha_alta=None)])
    assert r.accion == "crear" and r.errores == []
    texto = " ".join(r.avisos)
    assert "Sin turno" in texto and "Sin puesto" in texto and "Sin CURP" in texto and "Sin fecha de alta" in texto


def test_existing_worker_update_and_modes():
    existentes = {"101": {"activo": False, "curp": CURP_OK, "numero_trabajador": "EMP-101", "tiene_turno": True,
                          "turno": "Turno General", "puesto": "Operador", "nombre": "JUAN PÉREZ"}}
    # Para actualizar basta el PIN y lo que cambia.
    [r] = _check([{"pin": "101", "turno": "Nocturno"}], existentes)
    assert r.accion == "actualizar" and r.errores == [] and r.nombre == "JUAN PÉREZ"
    assert any("dado de baja" in a for a in r.avisos)
    assert any("Cambia de turno" in a for a in r.avisos)
    [r] = _check([{"pin": "101"}], existentes, mode="create_only")
    assert r.accion == "omitir"


def test_curp_birthdate_century():
    assert wi._curp_birthdate("PELJ850315HDFRPN01") == date(1985, 3, 15)
    assert wi._curp_birthdate("PELJ050315HDFRPNA1") == date(2005, 3, 15)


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


@pytest.mark.skipif(not DB_URL, reason="INTEGRATION_DATABASE_URL no definido")
@pytest.mark.asyncio
async def test_import_end_to_end_is_all_or_nothing_and_never_overlaps_shifts(db_session):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select
    from app.api.deps import get_current_user, get_db
    from app.core.hoy import hoy_mx
    from app.main import app
    from app.models.device import Device
    from app.models.shift import Shift, UserShift
    from app.models.user import BiometricUser
    from app.schemas.auth import UserProfile

    db = db_session
    dev = Device(id=uuid.uuid4(), sn=f"T-{uuid.uuid4().hex[:8]}", authorization_status="authorized")
    from datetime import time
    s1 = Shift(id=uuid.uuid4(), nombre=f"Imp A {uuid.uuid4().hex[:4]}", is_active=True,
               hora_entrada=time(8), hora_salida=time(16))
    s2 = Shift(id=uuid.uuid4(), nombre=f"Imp B {uuid.uuid4().hex[:4]}", is_active=True,
               hora_entrada=time(22), hora_salida=time(6))
    db.add_all([dev, s1, s2])
    await db.flush()

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: UserProfile(
        id=uuid.uuid4(), username="t@t", full_name="T", role="admin", is_superadmin=True)
    pin = str(900000 + int(uuid.uuid4().int % 99999))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            alta = {"pin": pin, "nombres": "Prueba", "apellido_paterno": "Importación", "fecha_alta": "2026-12-01",
                    "turno": s1.nombre, "puesto": "Operador", "curp": CURP_OK}
            # Un renglón malo bloquea todo.
            r = await c.post("/api/v1/users/import", json={"default_device_id": str(dev.id), "users": [
                alta, {"pin": "X1", "nombres": "Malo", "apellido_paterno": "Malo"}]})
            assert r.status_code == 200 and r.json()["errores"] == 1 and r.json()["creados"] == 0
            assert (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin))).scalar_one_or_none() is None

            r = await c.post("/api/v1/users/import", json={"default_device_id": str(dev.id), "users": [alta]})
            assert r.json()["creados"] == 1, r.json()
            u = (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin))).scalar_one()
            assert u.name == "PRUEBA IMPORTACIÓN" and u.puesto == "Operador" and u.fecha_alta == date(2026, 12, 1)

            # Cambio de turno: el anterior termina ayer, el nuevo empieza hoy; celdas vacías no borran.
            r = await c.post("/api/v1/users/import", json={"users": [{"pin": pin, "turno": s2.nombre}]})
            assert r.json()["actualizados"] == 1, r.json()
            asign = (await db.execute(select(UserShift).where(UserShift.biometric_user_id == u.id)
                                      .order_by(UserShift.start_date))).scalars().all()
            hoy = hoy_mx()
            assert [(a.shift_id, a.start_date, a.end_date) for a in asign] == [
                (s1.id, date(2026, 12, 1), hoy - timedelta(days=1)), (s2.id, hoy, None)]
            await db.refresh(u)
            assert u.curp == CURP_OK and u.puesto == "Operador"
    finally:
        app.dependency_overrides.clear()
