import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch
import zoneinfo
import pytest
from fastapi import HTTPException

from app.models.attendance import AttendanceLog
from app.models.overtime import OvertimeAuthorization
from app.models.payroll_period import PayrollPeriod
from app.models.shift import Shift
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.workers.tasks.summary_calculator import calculate_daily_summary_async
from app.api.v1.payroll_periods import compute_period_consolidated
from app.api.v1.attendances import delete_punch


mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")


@pytest.mark.asyncio
async def test_audit_case_1a_double_punch_with_real_exit():
    """
    PASO 0 - AUD-001 (Caso A):
    Doble checada 08:00:10 y 08:00:25 en la entrada + salida real a las 17:00:
    - La segunda checada dentro del umbral configurable (default 60s) debe descartarse como rebote.
    - Con salida real a las 17:00 (salida_automatica=False), debe computar la jornada completa (8.00h netas),
      descartando el rebote y tomando p1 (08:00:10) y p3 (17:00:00).
    """
    target_date = date(2026, 10, 20)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(id=user_id, pin="9001", is_active=True)

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Diurno",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    p1 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 8, 0, 10, tzinfo=mx_tz),
        status=0,
    )
    p2 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 8, 0, 25, tzinfo=mx_tz),
        status=0,
    )
    p3 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 13, 0, 0, tzinfo=mx_tz),
        status=0,
    )
    p4 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 14, 0, 0, tzinfo=mx_tz),
        status=0,
    )
    p5 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 17, 0, 0, tzinfo=mx_tz),
        status=1,
    )

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p1, p2, p3, p4, p5]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9001")

    # AFIRMACIÓN CORRECTA:
    # El rebote p2 (08:00:25) debe descartarse; si no se descarta, se toma como salida de comida corrompiendo horas_comida a 4.58h
    assert upserted.get("salida") != p2.punch_time
    assert upserted.get("salida") == p5.punch_time
    assert upserted.get("horas_comida") == Decimal("1.00")
    assert upserted.get("horas_trabajadas") == Decimal("8.00")
    assert upserted.get("status") == SummaryStatus.NORMAL


@pytest.mark.asyncio
async def test_audit_case_1b_double_punch_without_real_exit():
    """
    PASO 0 - AUD-001 (Caso B):
    Doble checada 08:00:10 y 08:00:25 en la entrada SIN salida real (salida_automatica=False):
    - La segunda checada a los 15s debe tratarse como duplicada/rebote y descartarse.
    - Al faltar la checada de salida real: debe marcarse la jornada como INCOMPLETA / INCIDENCIA para revisión.
    - NUNCA debe calcular 0.00h en silencio con salida a las 08:00:25 y status NORMAL.
    """
    target_date = date(2026, 10, 20)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(id=user_id, pin="9001", is_active=True)

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Diurno",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    p1 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 8, 0, 10, tzinfo=mx_tz),
        status=0,
    )
    p2 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 8, 0, 25, tzinfo=mx_tz),
        status=0,
    )

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p1, p2]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9001")

    # AFIRMACIÓN CORRECTA:
    # 1. No debe computar 0.00h con salida 08:00:25 y NORMAL
    assert not (upserted.get("horas_trabajadas") == Decimal("0.00") and upserted.get("status") == SummaryStatus.NORMAL and upserted.get("salida") == p2.punch_time)
    # 2. Debe quedar como INCIDENCIA / INCOMPLETA / PENDIENTE_REVISION por omisión de checada de salida
    assert upserted.get("salida") is None
    assert upserted.get("status") in (SummaryStatus.INCIDENCIA, "incidencia", "incompleta", SummaryStatus.PENDIENTE_REVISION, "pendiente_revision")
    assert "omisión" in (upserted.get("notes") or "").lower() or "incompleta" in (upserted.get("notes") or "").lower() or "revisión" in (upserted.get("notes") or "").lower()


@pytest.mark.asyncio
async def test_audit_case_2_cross_midnight_night_shift_correct_hours():
    """
    PASO 0 - AUD-002:
    Turno que cruza la medianoche (22:00 a 06:00 del día siguiente):
    - Debe asignarse al día laboral de la entrada (Día 1, target_date).
    - La salida de las 06:00 del día siguiente debe emparejarse con la entrada de las 22:00.
    - Las horas trabajadas deben computarse correctamente (7.5h o 7.0h o 8.0h brutas menos comida),
      NUNCA 0.00h.
    - La salida de las 06:00 NO debe evaluarse como un retardo falso en el Día 2.
    """
    target_date = date(2026, 10, 21)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(id=user_id, pin="9002", is_active=True)

    mock_night_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Nocturno",
        hora_entrada=time(22, 0),
        hora_salida=time(6, 0),  # Cruza medianoche
        tolerancia_minutos=15,
        retardo_mayor_minutos=30,
        minutos_comida=30,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="9002",
        punch_time=datetime(2026, 10, 21, 22, 0, 0, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="9002",
        punch_time=datetime(2026, 10, 22, 6, 0, 0, tzinfo=mx_tz),
        status=1,
    )

    upserted_day1 = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_night_shift
            elif "FROM attendance_logs" in s:
                # El código actual filtra punch_time <= 2026-10-21 23:59:59 y por tanto
                # p_out (2026-10-22 06:00) NO es devuelto por la base de datos
                # Simulamos la consulta real de la app:
                params = stmt.compile().params
                res_logs = []
                for p in [p_in, p_out]:
                    if "punch_time_1" in params and p.punch_time < params["punch_time_1"]:
                        continue
                    if "punch_time_2" in params and p.punch_time > params["punch_time_2"]:
                        continue
                    res_logs.append(p)
                m.scalars.return_value.all.return_value = res_logs
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted_day1
                upserted_day1 = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9002")

    # AFIRMACIÓN CORRECTA:
    # Día 1 debe reconocer la salida a las 06:00 del día siguiente y computar las horas reales
    assert upserted_day1.get("salida") == datetime(2026, 10, 22, 6, 0, 0, tzinfo=mx_tz)
    assert upserted_day1.get("horas_trabajadas") >= Decimal("7.00")
    assert upserted_day1.get("status") == SummaryStatus.NORMAL

    # Paso 2: Ejecutar Día 2 (2026-10-22) y verificar que la salida de las 06:00 NO genere retardo falso
    target_date_day2 = date(2026, 10, 22)
    upserted_day2 = {}

    class MockSessionDay2:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_night_shift
            elif "FROM attendance_logs" in s:
                params = stmt.compile().params
                res_logs = []
                for p in [p_in, p_out]:
                    if "punch_time_1" in params and p.punch_time < params["punch_time_1"]:
                        continue
                    if "punch_time_2" in params and p.punch_time > params["punch_time_2"]:
                        continue
                    res_logs.append(p)
                m.scalars.return_value.all.return_value = res_logs
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted_day2
                upserted_day2 = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSessionDay2()):
        await calculate_daily_summary_async(target_date_day2, employee_pin="9002")

    # En Día 2, la salida de las 06:00 no debe tomarse como una entrada con retardo falso de 8 horas:
    assert upserted_day2.get("retardo_minutos") == 0


@pytest.mark.asyncio
async def test_audit_case_3_retardo_mayor_preserves_paid_day_wage():
    """
    PASO 0 - AUD-003:
    Retardo de 35 minutos con 7.5 horas efectivamente trabajadas:
    - Se registra la incidencia disciplinaria de retardo mayor.
    - Pero dias_pagaderos DEBE ser 1.0 (no 0.0), sin descontar el salario por el trabajo devengado.
    """
    user = BiometricUser(
        id=uuid.uuid4(),
        pin="9003",
        nombres="Roberto",
        apellido_paterno="Perez",
        is_active=True,
    )

    period = PayrollPeriod(
        id=uuid.uuid4(),
        nombre="Semana 42",
        tipo="semanal",
        fecha_inicio=date(2026, 10, 19),
        fecha_fin=date(2026, 10, 25),
        status="abierto",
    )

    # Resumen con 7.5 horas trabajadas y status = INCIDENCIA por retardo de 35 min
    s1 = AttendanceSummary(
        id=uuid.uuid4(),
        employee_pin="9003",
        fecha=date(2026, 10, 19),
        status=SummaryStatus.INCIDENCIA,
        retardo_minutos=35,
        horas_trabajadas=Decimal("7.50"),
        horas_comida=Decimal("1.00"),
        horas_extra_dobles=Decimal("0.00"),
        horas_extra_triples=Decimal("0.00"),
    )

    class MockSession:
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM biometric_users" in s:
                m.scalars.return_value.all.return_value = [user]
            elif "FROM attendance_summaries" in s:
                m.scalars.return_value.all.return_value = [s1]
            return m

    consolidated, _, _, _ = await compute_period_consolidated(period, MockSession())
    emp = consolidated[0]

    # AFIRMACIÓN CORRECTA:
    # 7.5h trabajadas deben contar como 1 día trabajado y 1.0 día pagadero
    assert emp.horas_trabajadas_total == 7.50
    assert emp.incidencias >= 1
    assert emp.dias_trabajados == 1
    assert emp.dias_pagaderos == 1.0


@pytest.mark.asyncio
async def test_audit_case_4_overtime_respects_9h_weekly_cap():
    """
    PASO 0 - AUD-004:
    Tope de horas extras semanales:
    - El colaborador ya acumulaba 8.0 horas extras en la semana.
    - Hoy labora 3.0 horas extras autorizadas.
    - El tope legal de horas dobles es de 9 horas a la semana.
    - Por ende: 1.0 hora debe ser DOBLE (8 + 1 = 9h) y las 2.0 horas restantes deben ser TRIPLES.
    """
    target_date = date(2026, 10, 22)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(id=user_id, pin="9004", is_active=True)

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno 8h",
        hora_entrada=time(8, 0),
        hora_salida=time(16, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="9004",
        punch_time=datetime(2026, 10, 22, 8, 0, 0, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="9004",
        punch_time=datetime(2026, 10, 22, 19, 0, 0, tzinfo=mx_tz),
        status=1,
    )

    mock_ot = OvertimeAuthorization(
        id=uuid.uuid4(),
        biometric_user_id=user_id,
        fecha=target_date,
        horas_detectadas=Decimal("3.00"),
        horas_autorizadas=Decimal("3.00"),
        tipo="doble",
        status="aprobado",
        motivo="Cierre",
    )

    # Semana (lunes a domingo): lunes 4h y martes 4h autorizadas (8h dobles) + hoy 3h.
    monday = target_date - timedelta(days=target_date.weekday())
    ot_mon = OvertimeAuthorization(id=uuid.uuid4(), biometric_user_id=user_id, fecha=monday,
                                   horas_autorizadas=Decimal("4.00"), tipo="doble", status="aprobado")
    ot_tue = OvertimeAuthorization(id=uuid.uuid4(), biometric_user_id=user_id, fecha=monday + timedelta(days=1),
                                   horas_autorizadas=Decimal("4.00"), tipo="doble", status="aprobado")
    week_sums = [
        AttendanceSummary(id=uuid.uuid4(), biometric_user_id=user_id, employee_pin="9004", fecha=f,
                          laborado_segundos=8 * 3600)
        for f in (monday, monday + timedelta(days=1), target_date)
    ]
    today_sum = week_sums[-1]

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            elif "FROM attendance_summaries" in s:
                m.scalars.return_value.all.return_value = week_sums
            elif "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p_in, p_out]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s:
                m.scalar_one_or_none.return_value = mock_ot
                m.scalars.return_value.all.return_value = [ot_mon, ot_tue, mock_ot]
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9004")

    # Tope semanal 9h dobles (2026): lunes 4 + martes 4 + hoy 1 = 9 dobles; las 2h restantes de hoy son triples.
    assert upserted.get("minutos_extra_autorizados") == 180
    assert today_sum.minutos_extra_dobles == 60
    assert today_sum.minutos_extra_triples == 120
    assert today_sum.horas_extra_dobles == Decimal("1.00")
    assert today_sum.horas_extra_triples == Decimal("2.00")
    assert week_sums[0].minutos_extra_dobles == 240 and week_sums[1].minutos_extra_dobles == 240


@pytest.mark.asyncio
async def test_audit_case_5_delete_punch_is_rejected():
    """
    PASO 0 - AUD-005:
    Intento de borrar físicamente una checada original en AttendanceLog.
    Debe ser RECHAZADO (HTTPException 400, 403 o 405) para garantizar la inmutabilidad y preservar
    la evidencia probatoria laboral.
    """
    mock_log = AttendanceLog(
        id=uuid.uuid4(),
        pin="9005",
        punch_time=datetime(2026, 10, 20, 8, 0, tzinfo=mx_tz),
        status=0,
    )
    mock_user = UserProfile(
        id=uuid.uuid4(),
        username="supervisor",
        full_name="Supervisor General",
        role="admin",
    )

    class MockSession:
        async def execute(self, stmt):
            m = MagicMock()
            m.scalar_one_or_none.return_value = mock_log
            return m
        async def delete(self, obj): pass
        async def commit(self): pass

    # AFIRMACIÓN CORRECTA:
    # El intento de eliminación física debe lanzar una excepción HTTP de rechazo
    with pytest.raises(HTTPException) as exc_info:
        await delete_punch(
            punch_id=mock_log.id,
            db=MockSession(),
            current_user=mock_user,
        )

    assert exc_info.value.status_code in (400, 403, 405)


@pytest.mark.asyncio
async def test_audit_case_blocking_a1_rebote_sin_salida_flags_pendiente_revision():
    """
    VERIFICACIÓN BLOQUEANTE A.1 (RESUELTA CON AUD-001 + AUD-003):
    - Un colaborador checa entrada a las 08:00:10 y rebota a las 08:00:25 (sin salida en la tarde).
    - AUD-001 descarta el rebote de las 08:00:25.
    - AUD-003 clasifica la jornada como PENDIENTE_REVISION requiriendo ajuste de supervisor.
    - El consolidador de nómina detecta la jornada pendiente (jornadas_pendientes = 1)
      y bloquea el cierre o exportación indebida sin revisión.
    """
    target_date = date(2026, 10, 20)
    user_id = uuid.uuid4()
    user = BiometricUser(
        id=user_id,
        pin="9001",
        nombres="Carlos",
        apellido_paterno="López",
        is_active=True,
    )

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Diurno",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    p1 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 8, 0, 10, tzinfo=mx_tz),
        status=0,
    )
    p2 = AttendanceLog(
        id=uuid.uuid4(),
        pin="9001",
        punch_time=datetime(2026, 10, 20, 8, 0, 25, tzinfo=mx_tz),
        status=0,
    )

    generated_summary = None

    class MockWorkerSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p1, p2]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal generated_summary
                params = stmt.compile().params
                generated_summary = AttendanceSummary(
                    id=uuid.uuid4(),
                    employee_pin="9001",
                    fecha=target_date,
                    status=params.get("status"),
                    entrada=params.get("entrada"),
                    salida=params.get("salida"),
                    horas_trabajadas=params.get("horas_trabajadas"),
                    retardo_minutos=params.get("retardo_minutos"),
                    notes=params.get("notes"),
                )
            return m
        async def commit(self): pass
        async def flush(self): pass

    # Paso 1: Ejecutar calculate_daily_summary_async (con AUD-001)
    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockWorkerSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9001")

    assert generated_summary is not None
    assert generated_summary.status in (SummaryStatus.INCIDENCIA, SummaryStatus.PENDIENTE_REVISION, "pendiente_revision")

    # Paso 2: Ejecutar consolidación de nómina para el periodo
    period = PayrollPeriod(
        id=uuid.uuid4(),
        nombre="Semana 43",
        tipo="semanal",
        fecha_inicio=date(2026, 10, 19),
        fecha_fin=date(2026, 10, 25),
        status="abierto",
    )

    class MockConsolidatedSession:
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM payroll_periods" in s or "FROM app_settings" in s or "FROM shift_day_schedules" in s or "FROM attendance_adjustments" in s:
                m.scalar_one_or_none.return_value = None
                m.scalars.return_value.all.return_value = []
                return m
            if "FROM biometric_users" in s:
                m.scalars.return_value.all.return_value = [user]
            elif "FROM attendance_summaries" in s:
                m.scalars.return_value.all.return_value = [generated_summary]
            return m

    consolidated, summaries, _, totales = await compute_period_consolidated(period, MockConsolidatedSession())
    emp = consolidated[0]

    # Afirmación del resultado correcto con AUD-001 y AUD-003:
    # 1. El resumen diario queda formalmente en PENDIENTE_REVISION
    assert generated_summary.status in (SummaryStatus.PENDIENTE_REVISION, "pendiente_revision")
    assert "omisión de checada de salida" in (generated_summary.notes or "").lower()

    # 2. El consolidador de nómina identifica la jornada pendiente de revisión para alertar a RRHH
    assert totales["jornadas_pendientes"] == 1
    assert emp.incidencias >= 1
