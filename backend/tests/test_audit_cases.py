import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch
import zoneinfo
import pytest

from app.models.attendance import AttendanceLog
from app.models.overtime import OvertimeAuthorization
from app.models.payroll_period import PayrollPeriod
from app.models.shift import Shift
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.workers.tasks.summary_calculator import calculate_daily_summary_async
from app.api.v1.payroll_periods import compute_period_consolidated


mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")


@pytest.mark.asyncio
async def test_audit_case_1_accidental_double_punch_zero_hours():
    """
    HALLAZGO CRÍTICO #1: Doble checada accidental en la entrada (Double-tap).
    Un colaborador checa a las 08:00:10 y por dudar del pitido checa a las 08:00:25 (15s después).
    El calculador toma punches[0] como entrada y punches[-1] como salida, resultando en:
    - salida_punch = 08:00:25
    - horas_trabajadas = 0.00
    - status = NORMAL
    El trabajador pierde todo su salario del día sin alerta alguna.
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
        salida_automatica=True,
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

    # EVIDENCIA DEL FALLO:
    # Registra salida a las 08:00:25 y calcula 0.00 horas trabajadas con status NORMAL
    assert upserted["horas_trabajadas"] == Decimal("0.00")
    assert upserted["salida"] == p2.punch_time
    assert upserted["status"] == SummaryStatus.NORMAL


@pytest.mark.asyncio
async def test_audit_case_2_cross_midnight_night_shift_failure():
    """
    HALLAZGO CRÍTICO #2: Turnos que cruzan la medianoche (Turno Nocturno 22:00 -> 06:00).
    El calculador filtra checadas estrictamente entre 00:00:00 y 23:59:59 del target_date.
    Para una jornada nocturna:
    - Día 1 (Entrada 22:00): La salida de las 06:00 del Día 2 queda fuera del filtro.
      Si salida_automatica está activo: combina Day 1 con hora_salida (06:00), dando una duración
      NEGATIVA de -16 horas (Day 1 06:00 - Day 1 22:00), resultando en max(0.0, -16) = 0.00 horas.
    - Día 2 (Salida 06:00): Es evaluada como ENTRADA a las 06:00 con 8 horas de retardo contra las 22:00.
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
        salida_automatica=True,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    # Solo checada de entrada a las 22:00 en Day 1
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="9002",
        punch_time=datetime(2026, 10, 21, 22, 0, 0, tzinfo=mx_tz),
        status=0,
    )

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_night_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p_in]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9002")

    # EVIDENCIA DEL FALLO:
    # La salida automática genera datetime(2026, 10, 21, 06:00), anterior a las 22:00, arrojando 0.00 horas
    assert upserted["horas_trabajadas"] == Decimal("0.00")
    assert upserted["salida"] == datetime(2026, 10, 21, 6, 0, tzinfo=mx_tz)


@pytest.mark.asyncio
async def test_audit_case_3_retardo_mayor_discounts_full_day_wage():
    """
    HALLAZGO CRÍTICO #3: Retardo mayor (>30 min) borra el día trabajado de la Nómina (dias_pagaderos - 1).
    Si un empleado llega a las 08:35 (nominal 08:00, tolerancia 10m, retardo mayor 30m) y trabaja
    hasta las 17:00 (7.5 horas efectivas):
    1. summary_calculator le asigna status = INCIDENCIA.
    2. compute_period_consolidated solo suma d_trab si status in ('normal', 'retardo').
       Por tener status = INCIDENCIA, d_trab = 0.
    3. dias_pagaderos = d_trab + d_desc + d_fest. Se pierde el pago de todo el día trabajado.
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

    # Resumen con 7.5 horas trabajadas pero status = INCIDENCIA por retardo mayor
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
            if "FROM biometric_users" in s:
                m.scalars.return_value.all.return_value = [user]
            elif "FROM attendance_summaries" in s:
                m.scalars.return_value.all.return_value = [s1]
            return m

    consolidated, _, _, _ = await compute_period_consolidated(period, MockSession())
    emp = consolidated[0]

    # EVIDENCIA DEL FALLO:
    # Horas trabajadas = 7.50h, pero días trabajados = 0 y días pagaderos = 0.0!
    assert emp.horas_trabajadas_total == 7.50
    assert emp.incidencias == 1
    assert emp.dias_trabajados == 0  # <--- FALLA: no se contó como laborado
    assert emp.dias_pagaderos == 0.0  # <--- FALLA: se le descuenta el salario completo


@pytest.mark.asyncio
async def test_audit_case_4_overtime_split_reset_on_recalculation():
    """
    HALLAZGO ALTO #4: summary_calculator sobreescribe y elimina el desglose legal de Horas Triples.
    En la LFT (Art. 66/67/68), el límite semanal de horas dobles es 9h; el excedente es triple.
    overtime.py realiza el desglose (ej. si había 8h previas y se autorizan 3h: 1h doble + 2h triples).
    Sin embargo, al correr calculate_daily_summary_async:
    - approved_ot.tipo es 'doble'
    - Asigna summary.horas_extra_dobles = approved_ot.horas_autorizadas (todas como dobles)
    - summary.horas_extra_triples = 0.00
    Elimina por completo la separación de horas triples ordenada por la LFT.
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

    # Checadas de 08:00 a 19:00 (3h extras)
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

    # Autorización registrada con tipo='doble' pero horas_autorizadas=3.00
    # (El colaborador ya acumulaba 8h previas en la semana, por lo que legalmente 1h es doble y 2h triples)
    mock_ot = OvertimeAuthorization(
        id=uuid.uuid4(),
        biometric_user_id=user_id,
        fecha=target_date,
        horas_detectadas=Decimal("3.00"),
        horas_autorizadas=Decimal("3.00"),
        tipo="doble",
        status="aprobado",
        motivo="Cierre mensual",
    )

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p_in, p_out]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = mock_ot
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9004")

    # EVIDENCIA DEL FALLO:
    # summary_calculator asigna las 3.00 horas a dobles y 0.00 a triples, ignorando el tope legal de 9h
    assert upserted["horas_extra_dobles"] == Decimal("3.00")
    assert upserted["horas_extra_triples"] == Decimal("0.00")


@pytest.mark.asyncio
async def test_audit_case_5_early_departure_unflagged():
    """
    HALLAZGO MEDIO #5: Salida anticipada no detectada ni clasificada.
    Un empleado con horario 08:00 a 17:00 checa salida a las 12:00 (se retira 5 horas antes).
    El calculador califica el estatus como NORMAL (Puntual) simplemente porque checó puntual a las 08:00.
    No se genera alerta de salida prematura ni abandono de jornada.
    """
    target_date = date(2026, 10, 23)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(id=user_id, pin="9005", is_active=True)

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Completo",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
        is_active=True,
    )

    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="9005",
        punch_time=datetime(2026, 10, 23, 8, 0, 0, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="9005",
        punch_time=datetime(2026, 10, 23, 12, 0, 0, tzinfo=mx_tz),  # Se fue 5h antes
        status=1,
    )

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p_in, p_out]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9005")

    # EVIDENCIA DEL FALLO:
    # Marca NORMAL a pesar de que el colaborador se fue a mitad del turno
    assert upserted["status"] == SummaryStatus.NORMAL
    assert upserted["notes"] is None


@pytest.mark.asyncio
async def test_audit_case_6_blind_lunch_deduction_without_actual_lunch():
    """
    HALLAZGO MEDIO #6: Deducción ciega de comida sin verificar checadas de comedor ni jornada reducida.
    Si un empleado labora jornada de medio día (ej. sábado de 08:00 a 13:00, 5 horas sin descanso para comer),
    el turno descuenta automáticamente shift.minutos_comida (60 min = 1.0h).
    El empleado trabaja 5.0h pero el sistema le reporta 4.0h.
    """
    target_date = date(2026, 10, 24)
    user_id = uuid.uuid4()
    mock_user = BiometricUser(id=user_id, pin="9006", is_active=True)

    mock_shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Sabatino",
        hora_entrada=time(8, 0),
        hora_salida=time(13, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,  # 1 hora configurada en turno
        salida_automatica=False,
        dias_laborales=[6],
        is_active=True,
    )

    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="9006",
        punch_time=datetime(2026, 10, 24, 8, 0, 0, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="9006",
        punch_time=datetime(2026, 10, 24, 13, 0, 0, tzinfo=mx_tz),
        status=1,
    )

    upserted = {}

    class MockSession:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def execute(self, stmt):
            s = str(stmt)
            m = MagicMock()
            if "FROM holidays" in s: m.scalar_one_or_none.return_value = None
            elif "FROM biometric_users" in s: m.scalars.return_value.all.return_value = [mock_user]
            elif "FROM employee_incidents" in s: m.scalar_one_or_none.return_value = None
            elif "FROM shifts" in s: m.scalar_one_or_none.return_value = mock_shift
            elif "FROM attendance_logs" in s: m.scalars.return_value.all.return_value = [p_in, p_out]
            elif "FROM break_schedule_overrides" in s: m.scalars.return_value.all.return_value = []
            elif "FROM overtime_authorizations" in s: m.scalar_one_or_none.return_value = None
            elif "INSERT INTO attendance_summaries" in s:
                nonlocal upserted
                upserted = stmt.compile().params
            return m
        async def commit(self): pass
        async def flush(self): pass

    with patch("app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal", return_value=MockSession()):
        await calculate_daily_summary_async(target_date, employee_pin="9006")

    # EVIDENCIA DEL FALLO:
    # 13:00 - 08:00 = 5.0h, pero net_h = 5.0 - 1.0 = 4.0h
    assert upserted["horas_trabajadas"] == Decimal("4.00")
    assert upserted["horas_comida"] == Decimal("1.00")
