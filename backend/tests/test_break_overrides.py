import uuid
from datetime import date, time, datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.break_override import BreakScheduleOverride
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile


@pytest.fixture
def supervisor_user():
    return UserProfile(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        username="supervisor@empresa.com",
        full_name="Supervisor de Planta",
        role="supervisor",
    )


@pytest.fixture
def admin_user():
    return UserProfile(
        id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        username="admin@empresa.com",
        full_name="Super Administrador",
        role="admin",
    )


def test_create_break_override_as_supervisor(client: TestClient, supervisor_user):
    """Valida que un supervisor pueda autorizar el cambio de horario de descanso/comida."""
    mock_db = AsyncMock()

    test_user_id = uuid.uuid4()
    mock_user = BiometricUser(
        id=test_user_id,
        pin="1001",
        name="Carlos Perez",
        nombres="Carlos",
        apellido_paterno="Perez",
    )
    mock_db.get.return_value = mock_user
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    try:
        payload = {
            "biometric_user_id": str(test_user_id),
            "fecha": "2026-10-15",
            "tipo": "descanso",
            "hora_inicio_autorizada": "11:30:00",
            "hora_fin_autorizada": "11:40:00",
            "minutos_autorizados": 10,
            "motivo": "Mantenimiento extraordinario en celda de ensamble",
            "status": "aprobado",
        }
        resp = client.post("/api/v1/break-overrides", json=payload)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["tipo"] == "descanso"
        assert data["hora_inicio_autorizada"] == "11:30:00"
        assert data["hora_fin_autorizada"] == "11:40:00"
        assert data["minutos_autorizados"] == 10
        assert data["motivo"] == "Mantenimiento extraordinario en celda de ensamble"
        assert data["status"] == "aprobado"
        assert data["autorizado_por"] == "Supervisor de Planta"
        assert data["rol_autorizador"] == "supervisor"
    finally:
        app.dependency_overrides.clear()


def test_create_break_override_validation(client: TestClient, supervisor_user):
    """Verifica que falle si no se especifica ni usuario ni turno."""
    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    try:
        payload = {
            "fecha": "2026-10-15",
            "tipo": "comida",
            "hora_inicio_autorizada": "14:00:00",
            "hora_fin_autorizada": "15:00:00",
            "motivo": "Sin usuario ni turno",
        }
        resp = client.post("/api/v1/break-overrides", json=payload)
        assert resp.status_code == 400
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summary_calculator_applies_authorized_rest_break():
    """Descanso descontable de 10 min ampliado a 45 min por autorización: 08:00-17:30 - 60 - 45 = 465 min."""
    from unittest.mock import patch
    import zoneinfo
    from app.models.attendance import AttendanceLog
    from app.workers.tasks.summary_calculator import calculate_daily_summary_async
    from tests.helpers import WorkerSession, make_shift

    mx = zoneinfo.ZoneInfo("America/Mexico_City")
    user = BiometricUser(id=uuid.uuid4(), pin="1010", is_active=True)
    shift, rows = make_shift(salida=time(17, 30), comida=60, descanso=10, descanso_descontable=True)
    target = date(2026, 10, 19)
    punches = [
        AttendanceLog(id=uuid.uuid4(), pin="1010", punch_time=datetime(2026, 10, 19, 8, 0, tzinfo=mx), status=0),
        AttendanceLog(id=uuid.uuid4(), pin="1010", punch_time=datetime(2026, 10, 19, 17, 30, tzinfo=mx), status=1),
    ]
    override = BreakScheduleOverride(
        id=uuid.uuid4(), biometric_user_id=user.id, shift_id=shift.id, fecha=target, tipo="descanso",
        hora_inicio_autorizada=time(15, 0), hora_fin_autorizada=time(15, 45), minutos_autorizados=45,
        motivo="Permiso extraordinario autorizado", status="aprobado", autorizado_por="Supervisor Turno",
    )
    session = WorkerSession(user, shift, rows, punches, overrides=[override])
    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=session):
        await calculate_daily_summary_async(target, employee_pin="1010")

    assert session.upserted["minutos_laborados"] == 465
    assert "Descanso autorizado 15:00-15:45 por Supervisor Turno" in session.upserted["notes"]
