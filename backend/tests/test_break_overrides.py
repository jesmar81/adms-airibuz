import uuid
from decimal import Decimal
from datetime import date, time, datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.break_override import BreakScheduleOverride
from app.models.shift import Shift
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
    """Valida que un supervisor pueda autorizar el cambio de horario de picnic/comida."""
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
            "tipo": "picnic",
            "hora_inicio_autorizada": "11:30:00",
            "hora_fin_autorizada": "11:40:00",
            "minutos_autorizados": 10,
            "motivo": "Mantenimiento extraordinario en celda de ensamble",
            "status": "aprobado",
        }
        resp = client.post("/api/v1/break-overrides", json=payload)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["tipo"] == "picnic"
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


def test_shift_picnic_fields_instantiation():
    """Valida que el modelo Shift soporte los campos editables de picnic."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Matutino con Picnic",
        hora_entrada=time(7, 0),
        hora_salida=time(16, 0),
        hora_inicio_comida=time(13, 0),
        hora_fin_comida=time(14, 0),
        minutos_comida=60,
        hora_inicio_picnic=time(11, 0),
        hora_fin_picnic=time(11, 10),
        minutos_picnic=10,
        picnic_descontable=False,
    )
    assert shift.hora_inicio_picnic == time(11, 0)
    assert shift.hora_fin_picnic == time(11, 10)
    assert shift.minutos_picnic == 10
    assert shift.picnic_descontable is False


def test_shift_multiple_custom_pauses_instantiation():
    """Valida que el modelo Shift soporte múltiples pausas adicionales configurables con todas las reglas."""
    pausas = [
        {
            "id": "pausa-activa-1",
            "nombre": "Pausa Activa Matutina",
            "tipo": "pausa_activa",
            "hora_inicio": "10:30",
            "hora_fin": "10:45",
            "minutos": 15,
            "tolerancia_minutos": 3,
            "es_descontable": False,
            "es_obligatoria": True,
            "requiere_checada": False,
            "dias_aplicables": [1, 2, 3, 4, 5],
        },
        {
            "id": "pausa-lactancia",
            "nombre": "Horario de Lactancia Art. 170 LFT",
            "tipo": "lactancia",
            "hora_inicio": "15:00",
            "hora_fin": "15:30",
            "minutos": 30,
            "tolerancia_minutos": 5,
            "es_descontable": False,
            "es_obligatoria": True,
            "requiere_checada": True,
            "dias_aplicables": [1, 2, 3, 4, 5],
        },
        {
            "id": "descanso-extra",
            "nombre": "Descanso Especial Extraordinario",
            "tipo": "descanso",
            "hora_inicio": "17:00",
            "hora_fin": "17:20",
            "minutos": 20,
            "tolerancia_minutos": 0,
            "es_descontable": True,
            "es_obligatoria": False,
            "requiere_checada": False,
            "dias_aplicables": [1, 2, 3, 4, 5],
        },
    ]

    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Mixto Industrial con Múltiples Pausas",
        hora_entrada=time(7, 0),
        hora_salida=time(17, 0),
        pausas_adicionales=pausas,
    )

    assert len(shift.pausas_adicionales) == 3
    assert shift.pausas_adicionales[0]["nombre"] == "Pausa Activa Matutina"
    assert shift.pausas_adicionales[0]["es_descontable"] is False
    assert shift.pausas_adicionales[1]["tipo"] == "lactancia"
    assert shift.pausas_adicionales[2]["es_descontable"] is True
    assert shift.pausas_adicionales[2]["minutos"] == 20


@pytest.mark.asyncio
async def test_summary_calculator_deductible_and_exempt_pauses():
    """Valida que summary_calculator aplique correctamente la deducción de pausas descontables y no descontables."""
    from app.workers.tasks.summary_calculator import calculate_daily_summary_async
    from app.models.shift import Shift
    from app.models.user import BiometricUser
    from app.models.attendance import AttendanceLog
    from app.models.break_override import BreakScheduleOverride
    from datetime import datetime, timezone
    import zoneinfo
    from unittest.mock import AsyncMock, MagicMock, patch

    user_id = uuid.uuid4()
    shift_id = uuid.uuid4()

    mock_user = MagicMock(spec=BiometricUser)
    mock_user.id = user_id
    mock_user.pin = "1010"
    mock_user.name = "Operador MultiPausas"
    mock_user.is_active = True

    shift = Shift(
        id=shift_id,
        nombre="Turno Diurno",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        dias_laborales=[1, 2, 3, 4, 5],
        minutos_comida=60,
        picnic_descontable=False,
        minutos_picnic=10,
        pausas_adicionales=[
            {
                "id": "pausa-1",
                "nombre": "Pausa Activa",
                "tipo": "pausa_activa",
                "minutos": 15,
                "es_descontable": False,  # Remunerada por ley
                "dias_aplicables": [1, 2, 3, 4, 5],
            },
            {
                "id": "pausa-2",
                "nombre": "Pausa Personal",
                "tipo": "descanso_personal",
                "minutos": 30,
                "es_descontable": True,   # Descontable de la jornada
                "dias_aplicables": [1, 2, 3, 4, 5],
            },
        ],
    )

    target_date = date(2026, 10, 19)  # Lunes (weekday=1)
    mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")

    punch_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1010",
        punch_time=datetime(2026, 10, 19, 8, 0, tzinfo=mx_tz),
        status=0,
        raw_line="raw-in",
    )
    punch_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1010",
        punch_time=datetime(2026, 10, 19, 17, 30, tzinfo=mx_tz),  # 9.5 horas brutas
        status=1,
        raw_line="raw-out",
    )

    override = BreakScheduleOverride(
        id=uuid.uuid4(),
        biometric_user_id=user_id,
        shift_id=shift_id,
        fecha=target_date,
        tipo="descanso_personal",
        pausa_id="pausa-2",
        hora_inicio_autorizada=time(15, 0),
        hora_fin_autorizada=time(15, 45),
        minutos_autorizados=45,
        motivo="Permiso extraordinario autorizado",
        status="aprobado",
        autorizado_por="Supervisor Turno",
    )

    mock_db = AsyncMock()
    captured_insert_stmt = None

    async def mock_execute(stmt):
        nonlocal captured_insert_stmt
        mock_result = MagicMock()
        stmt_str = str(stmt)
        if "insert into attendance_summaries" in stmt_str.lower():
            captured_insert_stmt = stmt
            return mock_result

        if "from attendance_adjustments" in stmt_str.lower() or "from shift_day_schedules" in stmt_str.lower():
            mock_result.scalars.return_value.all.return_value = []
        elif "holiday" in stmt_str.lower():
            mock_result.scalar_one_or_none.return_value = None
        elif "biometric_users" in stmt_str.lower():
            mock_result.scalars.return_value.all.return_value = [mock_user]
        elif "shifts" in stmt_str.lower():
            mock_result.scalar_one_or_none.return_value = shift
        elif "break_schedule_override" in stmt_str.lower():
            mock_result.scalars.return_value.all.return_value = [override]
        elif "attendance_log" in stmt_str.lower():
            mock_result.scalars.return_value.all.return_value = [punch_in, punch_out]
        elif "overtime_authorization" in stmt_str.lower():
            mock_result.scalar_one_or_none.return_value = None
        else:
            mock_result.scalars.return_value.all.return_value = []
            mock_result.scalar_one_or_none.return_value = None
        return mock_result

    mock_db.execute = AsyncMock(side_effect=mock_execute)
    mock_db.commit = AsyncMock()
    mock_db.flush = AsyncMock()

    class MockContextManager:
        async def __aenter__(self):
            return mock_db
        async def __aexit__(self, exc_type, exc, tb):
            pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockContextManager()):
        await calculate_daily_summary_async(target_date, employee_pin="1010")

    assert captured_insert_stmt is not None
    # Extraer parámetros de inserción
    inserted_vals = captured_insert_stmt.compile().params
    # Duración bruta = 9.5h (08:00 a 17:30)
    # Deducción = 1.0h (comida 60m) + 0.75h (pausa_personal 45m autorizada) = 1.75h
    # Horas trabajadas netas = 9.5 - 1.75 = 7.75 hrs
    assert inserted_vals["horas_trabajadas"] == Decimal("7.75")
    assert "Pausa Personal autorizada 15:00-15:45 por Supervisor Turno" in inserted_vals["notes"]


