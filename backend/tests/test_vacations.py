import uuid
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.incident import EmployeeIncident
from app.models.shift import Shift, UserShift
from app.models.summary import SummaryStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.services.attendance_calculation import AttendanceCalculationEngine
from app.services.vacation_service import (
    get_vacation_entitlement_by_years,
    calculate_seniority,
    calculate_incident_days_breakdown,
)


@pytest.fixture
def supervisor_user():
    return UserProfile(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        username="supervisor@empresa.com",
        full_name="Supervisor de Nómina",
        role="admin",
    )


def test_vacation_entitlement_scale():
    """Verifica que la tabla de vacaciones anuales aplique los días correctos por antigüedad."""
    assert get_vacation_entitlement_by_years(0) == 0
    assert get_vacation_entitlement_by_years(1) == 12
    assert get_vacation_entitlement_by_years(2) == 14
    assert get_vacation_entitlement_by_years(3) == 16
    assert get_vacation_entitlement_by_years(4) == 18
    assert get_vacation_entitlement_by_years(5) == 20
    assert get_vacation_entitlement_by_years(6) == 22
    assert get_vacation_entitlement_by_years(10) == 22
    assert get_vacation_entitlement_by_years(11) == 24
    assert get_vacation_entitlement_by_years(15) == 24
    assert get_vacation_entitlement_by_years(16) == 26
    assert get_vacation_entitlement_by_years(20) == 26
    assert get_vacation_entitlement_by_years(25) == 28
    assert get_vacation_entitlement_by_years(30) == 30
    assert get_vacation_entitlement_by_years(35) == 32
    assert get_vacation_entitlement_by_years(36) == 34


def test_seniority_calculation():
    """Valida el cómputo exacto de años, meses y días de servicio del colaborador."""
    hire = date(2023, 3, 15)
    as_of = date(2026, 10, 16)
    years, months, days = calculate_seniority(hire, as_of)
    assert years == 3
    assert months == 7
    assert days == 1


def test_calculate_day_vacation_excludes_rest_days():
    """
    Verifica que en el motor AttendanceCalculationEngine:
    1. Si es día de descanso semanal (ej. Sábado), NO se descuente vacaciones ni se marque incidencia de vacaciones;
       se marca como DIA_LIBRE / descanso_semanal con goce de salario de descanso (1.0000 d) y 0.00 h trabajadas.
    2. Si es día laboral (ej. Miércoles), se asigna JUSTIFICADO / vacaciones con 8.00 h y 1.0000 d pagadero.
    """
    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Administrativo",
        hora_entrada=datetime.strptime("09:00", "%H:%M").time(),
        hora_salida=datetime.strptime("18:00", "%H:%M").time(),
        tolerancia_minutos=15,
        dias_laborales=[1, 2, 3, 4, 5],  # Lunes a Viernes
        minutos_comida=60,
        comida_descontable=True,
    )

    mock_vacation_incident = EmployeeIncident(
        id=uuid.uuid4(),
        biometric_user_id=uuid.uuid4(),
        employee_pin="1001",
        tipo_incidencia="vacaciones",
        fecha_inicio=date(2026, 10, 12),  # Lunes
        fecha_fin=date(2026, 10, 18),     # Domingo
        dias_duracion=5,
        con_goce_sueldo=True,
        motivo="Vacaciones Anuales",
        status="aprobado",
        registrado_por="RRHH",
    )

    # Caso A: Sábado 2026-10-17 (Día de descanso semanal dentro del periodo de vacaciones)
    sabado = date(2026, 10, 17)
    assert sabado.isoweekday() == 6  # Sábado no está en [1, 2, 3, 4, 5]

    res_sabado = AttendanceCalculationEngine.calculate_day(
        target_date=sabado,
        employee_pin="1001",
        shift=mock_shift,
        raw_punches=[],
        incident=mock_vacation_incident,
        holiday=None,
    )

    assert res_sabado.status == SummaryStatus.DIA_LIBRE
    assert res_sabado.tipo_incidencia == "descanso_semanal"
    assert res_sabado.dias_pagaderos == Decimal("1.0000")
    assert res_sabado.horas_trabajadas == Decimal("0.00")
    assert "Descanso semanal durante periodo vacacional" in res_sabado.notes

    # Caso B: Miércoles 2026-10-14 (Día laboral dentro del periodo de vacaciones)
    miercoles = date(2026, 10, 14)
    assert miercoles.isoweekday() == 3  # Miércoles sí está en [1, 2, 3, 4, 5]

    res_miercoles = AttendanceCalculationEngine.calculate_day(
        target_date=miercoles,
        employee_pin="1001",
        shift=mock_shift,
        raw_punches=[],
        incident=mock_vacation_incident,
        holiday=None,
    )

    assert res_miercoles.status == SummaryStatus.JUSTIFICADO
    assert res_miercoles.tipo_incidencia == "vacaciones"
    assert res_miercoles.dias_pagaderos == Decimal("1.0000")
    assert res_miercoles.horas_trabajadas == Decimal("8.00")
    assert "Vacaciones: Vacaciones Anuales" in res_miercoles.notes


@pytest.mark.asyncio
async def test_calculate_incident_days_breakdown_service():
    """
    Verifica que el servicio calculate_incident_days_breakdown consulte el horario
    del trabajador y excluya los fines de semana y festivos al computar vacaciones.
    """
    user_id = uuid.uuid4()
    mock_user = BiometricUser(
        id=user_id,
        pin="2002",
        nombres="Laura",
        apellido_paterno="Gómez",
        is_active=True,
    )

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Oficina",
        hora_entrada=datetime.strptime("08:30", "%H:%M").time(),
        hora_salida=datetime.strptime("17:30", "%H:%M").time(),
        dias_laborales=[1, 2, 3, 4, 5],  # Lunes a Viernes
        is_active=True,
    )

    class MockAsyncSession:
        async def get(self, model, ident):
            if model == BiometricUser and ident == user_id:
                return mock_user
            return None

        async def execute(self, stmt):
            stmt_str = str(stmt)
            mock_res = MagicMock()
            if "FROM payroll_periods" in stmt_str or "FROM app_settings" in stmt_str or "FROM shift_day_schedules" in stmt_str or "FROM attendance_adjustments" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
                mock_res.scalars.return_value.all.return_value = []
                return mock_res
            if "FROM shifts" in stmt_str:
                mock_res.scalar_one_or_none.return_value = mock_shift
            elif "FROM holidays" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            elif "FROM employee_incidents" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            return mock_res

    # Periodo del Lunes 2026-10-12 al Domingo 2026-10-18 (7 días naturales)
    breakdown = await calculate_incident_days_breakdown(
        db=MockAsyncSession(),
        biometric_user_id=user_id,
        fecha_inicio=date(2026, 10, 12),
        fecha_fin=date(2026, 10, 18),
        tipo_incidencia="vacaciones",
    )

    assert breakdown["dias_totales"] == 7
    assert breakdown["dias_laborales"] == 5
    assert breakdown["dias_descanso"] == 2
    assert breakdown["dias_festivos"] == 0
    assert breakdown["dias_efectivos"] == 5  # Solo 5 días laborales efectivos para vacaciones
    assert len(breakdown["desglose"]) == 7


def test_api_calculate_days_endpoint(supervisor_user):
    """Verifica que el endpoint GET /api/v1/incidents/calculate-days funcione correctamente."""
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    user_id = uuid.uuid4()
    mock_user = BiometricUser(
        id=user_id,
        pin="3003",
        nombres="Roberto",
        apellido_paterno="Sánchez",
        is_active=True,
    )

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Planta Operativa",
        hora_entrada=datetime.strptime("07:00", "%H:%M").time(),
        hora_salida=datetime.strptime("15:00", "%H:%M").time(),
        dias_laborales=[1, 2, 3, 4, 5, 6],  # Lunes a Sábado (descanso solo domingo)
        is_active=True,
    )

    class MockAsyncSession:
        async def get(self, model, ident):
            if model == BiometricUser:
                return mock_user
            return None

        async def execute(self, stmt):
            stmt_str = str(stmt)
            mock_res = MagicMock()
            if "FROM payroll_periods" in stmt_str or "FROM app_settings" in stmt_str or "FROM shift_day_schedules" in stmt_str or "FROM attendance_adjustments" in stmt_str:
                mock_res.scalar_one_or_none.return_value = None
                mock_res.scalars.return_value.all.return_value = []
                return mock_res
            if "FROM shifts" in stmt_str:
                mock_res.scalar_one_or_none.return_value = mock_shift
            elif "FROM holidays" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            elif "FROM employee_incidents" in stmt_str:
                mock_res.scalars.return_value.all.return_value = []
            return mock_res

    app.dependency_overrides[get_db] = lambda: MockAsyncSession()

    res = client.get(
        f"/api/v1/incidents/calculate-days?biometric_user_id={user_id}&fecha_inicio=2026-10-12&fecha_fin=2026-10-18&tipo_incidencia=vacaciones"
    )
    assert res.status_code == 200
    data = res.json()
    assert data["dias_totales"] == 7
    assert data["dias_laborales"] == 6  # Lun-Sáb son 6 laborales
    assert data["dias_descanso"] == 1   # Solo domingo es descanso
    assert data["dias_efectivos"] == 6

    app.dependency_overrides.clear()
