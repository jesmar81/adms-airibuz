import uuid
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.device import Device
from app.models.shift import Shift, UserShift
from app.models.user import BiometricUser
from app.models.vacation import VacationInitialBalance
from app.schemas.auth import UserProfile


@pytest.fixture
def supervisor_user():
    return UserProfile(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        username="supervisor@empresa.com",
        full_name="Supervisor de Recursos Humanos",
        role="admin",
    )


def test_user_import_template_endpoint(supervisor_user):
    """Verifica que la plantilla CSV de trabajadores se descargue con UTF-8 BOM y cabeceras correctas."""
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    res = client.get("/api/v1/users/import/template")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "attachment" in res.headers["content-disposition"]
    text = res.content.decode("utf-8-sig")
    assert "pin" in text
    assert "fecha_alta" in text
    assert "salario_diario" in text
    assert "turno" in text

    app.dependency_overrides.clear()


def test_vacation_import_template_endpoint(supervisor_user):
    """Verifica que la plantilla CSV de vacaciones restantes se descargue con formato adecuado."""
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    res = client.get("/api/v1/vacations/import/template")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    text = res.content.decode("utf-8-sig")
    assert "pin" in text
    assert "dias_saldo_restante" in text
    assert "fecha_corte" in text

    app.dependency_overrides.clear()


def test_user_import_endpoint_creates_and_upserts(supervisor_user):
    """Verifica que el endpoint POST /api/v1/users/import cree nuevos trabajadores y asigne turno."""
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    dev_id = uuid.uuid4()
    mock_dev = Device(id=dev_id, sn="SILK-TEST-01", alias="Reloj Entrada")
    mock_shift = Shift(id=uuid.uuid4(), nombre="Turno General", is_active=True)

    added_objects = []

    class MockAsyncSession:
        async def execute(self, stmt):
            stmt_str = str(stmt)
            mock_res = MagicMock()
            if "FROM payroll_periods" in stmt_str or "FROM app_settings" in stmt_str or "FROM shift_day_schedules" in stmt_str or "FROM attendance_adjustments" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
                mock_res.scalars.return_value.all.return_value = []
                return mock_res
            if "FROM devices" in stmt_str:
                mock_res.scalars.return_value.first.return_value = mock_dev
            elif "FROM shifts" in stmt_str:
                mock_res.scalars.return_value.all.return_value = [mock_shift]
            elif "FROM biometric_users" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            elif "FROM user_shifts" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
            return mock_res

        def add(self, obj):
            added_objects.append(obj)

        async def commit(self):
            pass

    app.dependency_overrides[get_db] = lambda: MockAsyncSession()

    payload = {
        "mode": "upsert",
        "default_device_id": str(dev_id),
        "users": [
            {
                "pin": "501",
                "numero_trabajador": "EMP-501",
                "nombres": "Laura",
                "apellido_paterno": "Méndez",
                "fecha_alta": "2023-01-15",
                "turno": "Turno General",
                "salario_diario": 500.0,
                "curp": "MEL800101MDFRRN01",
                "rfc": "MEL800101HA1",
            }
        ],
    }

    res = client.post("/api/v1/users/import", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["total_procesados"] == 1
    assert data["creados"] == 1
    assert data["errores"] == 0
    assert len(data["detalles"]) == 1
    assert data["detalles"][0]["pin"] == "501"
    assert data["detalles"][0]["action"] == "creado"

    # Confirmar que se creó el BiometricUser y el UserShift
    created_user = next((o for o in added_objects if isinstance(o, BiometricUser)), None)
    assert created_user is not None
    assert created_user.pin == "501"
    assert created_user.name == "LAURA MÉNDEZ"
    assert created_user.fecha_alta == date(2023, 1, 15)

    created_shift = next((o for o in added_objects if isinstance(o, UserShift)), None)
    assert created_shift is not None
    assert created_shift.shift_id == mock_shift.id

    app.dependency_overrides.clear()


def test_vacation_import_endpoint_assigns_balance(supervisor_user):
    """Verifica que POST /api/v1/vacations/import registre el saldo restante y compute los días gozados previos."""
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    user_id = uuid.uuid4()
    mock_user = BiometricUser(
        id=user_id,
        pin="501",
        name="LAURA MÉNDEZ",
        fecha_alta=date(2023, 1, 15),  # En 2026 tiene 3 años cumplidos -> 12 + 14 + 16 = 42 días acumulados
        is_active=True,
    )

    added_objects = []

    class MockAsyncSession:
        async def execute(self, stmt):
            stmt_str = str(stmt)
            mock_res = MagicMock()
            if "FROM payroll_periods" in stmt_str or "FROM app_settings" in stmt_str or "FROM shift_day_schedules" in stmt_str or "FROM attendance_adjustments" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
                mock_res.scalars.return_value.all.return_value = []
                return mock_res
            if "FROM biometric_users" in stmt_str:
                mock_res.scalars.return_value.all.return_value = [mock_user]
            elif "FROM vacation_initial_balances" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            return mock_res

        def add(self, obj):
            added_objects.append(obj)

        async def commit(self):
            pass

    app.dependency_overrides[get_db] = lambda: MockAsyncSession()

    payload = {
        "fecha_corte_default": "2026-10-16",
        "items": [
            {
                "pin": "501",
                "dias_saldo_restante": 10.0,
                "observaciones": "Corte de migración inicial",
            }
        ],
    }

    res = client.post("/api/v1/vacations/import", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["total_procesados"] == 1
    assert data["actualizados"] == 1
    assert data["errores"] == 0

    det = data["detalles"][0]
    assert det["pin"] == "501"
    assert det["success"] is True
    assert float(det["dias_saldo_asignado"]) == 10.0
    # Derecho acumulado a los 3 años: 12 + 14 + 16 = 42 días. Si le quedan 10 días, disfrutó 32 días previamente.
    assert float(det["dias_disfrutados_historicos"]) == 32.0

    init_bal = next((o for o in added_objects if isinstance(o, VacationInitialBalance)), None)
    assert init_bal is not None
    assert init_bal.biometric_user_id == user_id
    assert init_bal.dias_saldo_inicial == Decimal("10.0")
    assert init_bal.dias_disfrutados_previos == Decimal("32.0")

    app.dependency_overrides.clear()
