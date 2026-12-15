import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.incident import EmployeeIncident, OFFICIAL_INCIDENT_CATALOG
from app.models.shift import Shift, UserShift
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.incident import EmployeeIncidentCreate
from app.workers.tasks.summary_calculator import calculate_daily_summary_async


@pytest.fixture
def hr_user():
    return UserProfile(
        id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        username="rrhh@empresa.com",
        full_name="Coordinador de Recursos Humanos",
        role="supervisor",
    )


def test_incident_catalog_endpoint(hr_user):
    """Verifica que el catálogo oficial de incidencias LFT/IMSS retorne todos los tipos normativos."""
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: hr_user

    response = client.get("/api/v1/incidents/catalog")
    assert response.status_code == 200
    catalog = response.json()
    assert len(catalog) >= 10

    # Verificar que Falta Injustificada es por default
    fi = next((c for c in catalog if c["codigo"] == "falta_injustificada"), None)
    assert fi is not None
    assert fi["es_default"] is True
    assert fi["con_goce_sueldo"] is False
    assert fi["requiere_folio_imss"] is False

    # Verificar que las incapacidades requieren Folio IMSS
    irt = next((c for c in catalog if c["codigo"] == "incapacidad_riesgo_trabajo"), None)
    assert irt is not None
    assert irt["es_incapacidad"] is True
    assert irt["requiere_folio_imss"] is True

    ieg = next((c for c in catalog if c["codigo"] == "incapacidad_enfermedad_general"), None)
    assert ieg is not None
    assert ieg["es_incapacidad"] is True
    assert ieg["requiere_folio_imss"] is True

    app.dependency_overrides.clear()


def test_incapacidad_validation_requires_imss_folio():
    """Valida que el schema de Pydantic rechace incapacidades si no se ingresa el Folio del IMSS."""
    user_id = uuid.uuid4()

    # Sin número de incapacidad -> debe fallar la validación
    with pytest.raises(ValueError, match="El Número de Incapacidad del IMSS.*obligatorio"):
        EmployeeIncidentCreate(
            biometric_user_id=user_id,
            tipo_incidencia="incapacidad_enfermedad_general",
            fecha_inicio=date(2026, 10, 10),
            fecha_fin=date(2026, 10, 12),
            numero_incapacidad_imss=None,
            motivo="Gastroenteritis aguda",
        )

    # Con número de incapacidad -> validación exitosa
    valid_inc = EmployeeIncidentCreate(
        biometric_user_id=user_id,
        tipo_incidencia="incapacidad_riesgo_trabajo",
        fecha_inicio=date(2026, 10, 10),
        fecha_fin=date(2026, 10, 12),
        numero_incapacidad_imss="RT-98765432",
        motivo="Accidente en trayecto",
    )
    assert valid_inc.numero_incapacidad_imss == "RT-98765432"


@pytest.mark.asyncio
async def test_summary_calculator_default_falta_injustificada():
    """
    Verifica que si un colaborador no tiene checadas en día laboral y no tiene
    incidencia previa registrada, se asigne automáticamente 'falta_injustificada'.
    """
    target_date = date(2026, 10, 14)  # Miércoles (día laboral)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(
        id=user_id,
        pin="5001",
        nombres="Carlos",
        apellido_paterno="Mendoza",
        is_active=True,
    )

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Mixto",
        hora_entrada=datetime.strptime("09:00", "%H:%M").time(),
        hora_salida=datetime.strptime("18:00", "%H:%M").time(),
        tolerancia_minutos=15,
        retardo_mayor_minutos=30,
        dias_laborales=[1, 2, 3, 4, 5],
        salida_automatica=False,
        is_active=True,
    )

    upserted_values = {}

    class MockAsyncSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

        async def execute(self, stmt):
            stmt_str = str(stmt)
            mock_res = MagicMock()
            if "FROM payroll_periods" in stmt_str or "FROM app_settings" in stmt_str or "FROM shift_day_schedules" in stmt_str or "FROM attendance_adjustments" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
                mock_res.scalars.return_value.all.return_value = []
                return mock_res
            if "FROM holidays" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in stmt_str:
                mock_res.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None  # Sin incidencia registrada
            elif "FROM shifts" in stmt_str:
                mock_res.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []  # Sin checadas
            elif "FROM break_schedule_overrides" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in stmt_str:
                # Interceptar valores guardados
                nonlocal upserted_values
                compiled = stmt.compile()
                upserted_values = compiled.params
            return mock_res

        async def commit(self):
            pass

        async def flush(self):
            pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockAsyncSession()):
        await calculate_daily_summary_async(target_date=target_date, employee_pin="5001")

    # Validar que se generó la falta injustificada por default
    assert upserted_values.get("status") == SummaryStatus.FALTA
    assert upserted_values.get("tipo_incidencia") == "falta_injustificada"
    assert upserted_values.get("con_goce_sueldo") is False


@pytest.mark.asyncio
async def test_summary_calculator_applies_approved_incapacidad():
    """
    Verifica que al existir una Incapacidad aprobada con número de IMSS,
    el calculador de asistencia asigne status JUSTIFICADO con el Folio IMSS correspondiente.
    """
    target_date = date(2026, 10, 15)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(
        id=user_id,
        pin="5002",
        nombres="Maria",
        apellido_paterno="Santos",
        is_active=True,
    )

    mock_incident = EmployeeIncident(
        id=uuid.uuid4(),
        biometric_user_id=user_id,
        employee_pin="5002",
        tipo_incidencia="incapacidad_enfermedad_general",
        fecha_inicio=date(2026, 10, 14),
        fecha_fin=date(2026, 10, 16),
        dias_duracion=3,
        numero_incapacidad_imss="EG-11223344",
        ramo_seguro="enfermedad_general",
        porcentaje_subsidio=60,
        con_goce_sueldo=False,
        motivo="Faringitis aguda",
        status="aprobado",
        registrado_por="RRHH",
    )

    upserted_values = {}

    class MockAsyncSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

        async def execute(self, stmt):
            stmt_str = str(stmt)
            mock_res = MagicMock()
            if "FROM payroll_periods" in stmt_str or "FROM app_settings" in stmt_str or "FROM shift_day_schedules" in stmt_str or "FROM attendance_adjustments" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
                mock_res.scalars.return_value.all.return_value = []
                return mock_res
            if "FROM holidays" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in stmt_str:
                mock_res.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in stmt_str:
                mock_res.scalar_one_or_none.return_value = mock_incident
            elif "FROM shifts" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
            elif "FROM attendance_logs" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            elif "FROM break_schedule_overrides" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in stmt_str:
                nonlocal upserted_values
                compiled = stmt.compile()
                upserted_values = compiled.params
            return mock_res

        async def commit(self):
            pass

        async def flush(self):
            pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockAsyncSession()):
        await calculate_daily_summary_async(target_date=target_date, employee_pin="5002")

    # Validar que se reconoció la incapacidad con folio IMSS
    assert upserted_values.get("status") == SummaryStatus.JUSTIFICADO
    assert upserted_values.get("tipo_incidencia") == "incapacidad_enfermedad_general"
    assert upserted_values.get("numero_incapacidad_imss") == "EG-11223344"
    assert upserted_values.get("con_goce_sueldo") is False
    assert upserted_values.get("horas_trabajadas") == Decimal("0.00")
