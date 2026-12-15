import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import zoneinfo
import pytest
from fastapi import HTTPException

from app.models.attendance import AttendanceLog
from app.models.shift import Shift
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.time_replacement import TimeReplacementPermit
from app.models.payroll_period import PayrollPeriod
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.services.attendance_calculation import AttendanceCalculationEngine
from app.api.v1.payroll_periods import (
    compute_period_consolidated,
    close_payroll_period,
    export_contpaqi_layout,
    export_aspel_noi_layout,
    export_prenomina_excel,
    export_payroll_period_batch_pdf,
)

mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")


def test_retardo_within_tolerance_no_deduction():
    """Checada dentro del rango de tolerancia (<= 10 min): no genera descuento ni retardo."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Matutino",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1001",
        punch_time=datetime(2026, 10, 19, 8, 8, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1001",
        punch_time=datetime(2026, 10, 19, 17, 0, tzinfo=mx_tz),
        status=1,
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1001",
        shift=shift,
        raw_punches=[p_in, p_out],
    )

    assert res.status == SummaryStatus.NORMAL
    assert res.retardo_minutos == 0
    assert res.minutos_no_laborados == 0
    assert res.dias_pagaderos == Decimal("1.0000")
    assert res.horas_trabajadas == Decimal("7.87")  # 8h 52m brutas - 1h comida = 7h 52m = 7.87h


def test_retardo_exceeding_tolerance_deducts_all_minutes():
    """Tolerancia excedida (> 10 min): se descuentan todos los minutos desde la hora programada (08:00)."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Matutino",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    # Entrada a las 08:15 (15 minutos desde 08:00)
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1001",
        punch_time=datetime(2026, 10, 19, 8, 15, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1001",
        punch_time=datetime(2026, 10, 19, 17, 0, tzinfo=mx_tz),
        status=1,
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1001",
        shift=shift,
        raw_punches=[p_in, p_out],
    )

    assert res.status == SummaryStatus.RETARDO
    assert res.retardo_minutos == 15
    assert res.retardo_segundos == 900
    assert res.minutos_no_laborados == 15
    # Turno 08:00 a 17:00 = 540 min. Descuento = 15/540 = 0.02777... -> dias_pagaderos = 1 - 0.0278 = 0.9722
    assert res.dias_pagaderos == Decimal("0.9722")


def test_early_departure_and_tardiness_combined_formula():
    """Retardo + salida anticipada: ambos se suman a minutos no laborados."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Completo",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 30),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    # Retardo: 15 min (08:15) + Salida anticipada: 15 min (17:15)
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1002",
        punch_time=datetime(2026, 10, 19, 8, 15, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1002",
        punch_time=datetime(2026, 10, 19, 17, 15, tzinfo=mx_tz),
        status=1,
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1002",
        shift=shift,
        raw_punches=[p_in, p_out],
    )

    assert res.retardo_minutos == 15
    assert res.salida_anticipada_segundos == 900
    assert res.minutos_no_laborados == 30
    # Turno 08:00 a 17:30 = 570 min. Descuento = 30 / 570 = 0.0526315... -> dias_pagaderos = 0.9474
    assert res.dias_pagaderos == Decimal("0.9474")


def test_pin_27_case_exact_calculation():
    """
    Caso de auditoría PIN 27 (2026-09-22):
    Turno nominal: 08:00 a 17:30 (570 min). Entrada real: 09:12 (72 min de retardo).
    Fórmula exacta: dias_pagaderos = (570 - 72) / 570 = 498 / 570 = 0.8737 (con ROUND_HALF_UP a 4 decimales).
    Horas trabajadas: 8h 18m brutas - 1h comida = 7.30h (corrige el error previo de 7.29h por doble resta de comida).
    """
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno 08:00-17:30",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 30),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="27",
        punch_time=datetime(2026, 9, 22, 9, 12, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="27",
        punch_time=datetime(2026, 9, 22, 17, 30, tzinfo=mx_tz),
        status=1,
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 9, 22),
        employee_pin="27",
        shift=shift,
        raw_punches=[p_in, p_out],
    )

    assert res.retardo_minutos == 72
    assert res.minutos_no_laborados == 72
    assert res.status == SummaryStatus.INCIDENCIA  # Retardo mayor
    assert res.dias_pagaderos == Decimal("0.8737")
    assert res.horas_trabajadas == Decimal("7.30")
    assert res.horas_comida == Decimal("1.00")


def test_time_replacement_permit_offsets_unworked_minutes():
    """Un permiso de reposición de tiempo aprobado compensa los minutos no laborados."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno 08:00-17:30",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 30),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1003",
        punch_time=datetime(2026, 10, 19, 9, 0, tzinfo=mx_tz),  # 60 min retardo
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1003",
        punch_time=datetime(2026, 10, 19, 17, 30, tzinfo=mx_tz),
        status=1,
    )

    permit = TimeReplacementPermit(
        id=uuid.uuid4(),
        biometric_user_id=uuid.uuid4(),
        employee_pin="1003",
        fecha_incidencia=date(2026, 10, 19),
        minutos_autorizados=60,
        motivo="Reposición por tiempo previo extraordinario",
        status="aprobado",
        solicitado_por_user_id=uuid.uuid4(),
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1003",
        shift=shift,
        raw_punches=[p_in, p_out],
        replacement_permits=[permit],
    )

    assert res.retardo_minutos == 60
    assert res.minutos_no_laborados == 0  # 60 min no laborados - 60 min repuestos = 0
    assert res.dias_pagaderos == Decimal("1.0000")


def test_missing_exit_punch_produces_pendiente_revision():
    """Falta de checada de salida sin salida automática: jornada incompleta con PENDIENTE_REVISION."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno Sin Auto-Exit",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        salida_automatica=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1004",
        punch_time=datetime(2026, 10, 19, 8, 0, tzinfo=mx_tz),
        status=0,
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1004",
        shift=shift,
        raw_punches=[p_in],
    )

    assert res.status == SummaryStatus.PENDIENTE_REVISION
    assert res.salida is None
    assert res.dias_pagaderos == Decimal("0.0000")
    assert res.tipo_incidencia == "jornada_incompleta"


@pytest.mark.asyncio
async def test_period_close_and_exports_blocked_when_pendiente_revision():
    """Valida el bloqueo con HTTP 400 del cierre de periodo y exportaciones si hay jornadas pendientes de revisión."""
    from unittest.mock import AsyncMock, MagicMock

    user = BiometricUser(
        id=uuid.uuid4(),
        pin="1005",
        nombres="Alberto",
        apellido_paterno="Solis",
        is_active=True,
    )

    period_id = uuid.uuid4()
    period = PayrollPeriod(
        id=period_id,
        nombre="Semana 43 - 2026",
        tipo="semanal",
        fecha_inicio=date(2026, 10, 19),
        fecha_fin=date(2026, 10, 25),
        status="abierto",
    )

    pending_summary = AttendanceSummary(
        id=uuid.uuid4(),
        employee_pin="1005",
        fecha=date(2026, 10, 19),
        status=SummaryStatus.PENDIENTE_REVISION,
        horas_trabajadas=Decimal("0.00"),
        dias_pagaderos=Decimal("0.0000"),
    )

    admin_user = UserProfile(
        id=uuid.uuid4(),
        username="admin",
        role="admin",
        full_name="Admin Sistema",
    )

    mock_db = AsyncMock()
    mock_db.get.return_value = period

    mock_res_users = MagicMock()
    mock_res_users.scalars.return_value.all.return_value = [user]

    mock_res_sum = MagicMock()
    mock_res_sum.scalars.return_value.all.return_value = [pending_summary]

    async def mock_execute(stmt):
        s = str(stmt)
        if "biometric_users" in s:
            return mock_res_users
        elif "attendance_summaries" in s:
            return mock_res_sum
        return MagicMock()

    mock_db.execute = AsyncMock(side_effect=mock_execute)

    # 1. Cierre bloqueado
    with pytest.raises(HTTPException) as exc_close:
        await close_payroll_period(period_id=period_id, db=mock_db, current_user=admin_user)
    assert exc_close.value.status_code == 400
    assert "pendiente(s) de revisión" in exc_close.value.detail

    # 2. Exportación CONTPAQi bloqueada
    with pytest.raises(HTTPException) as exc_c:
        await export_contpaqi_layout(period_id=period_id, db=mock_db, current_user=admin_user)
    assert exc_c.value.status_code == 400

    # 3. Exportación Aspel NOI bloqueada
    with pytest.raises(HTTPException) as exc_noi:
        await export_aspel_noi_layout(period_id=period_id, db=mock_db, current_user=admin_user)
    assert exc_noi.value.status_code == 400

    # 4. Exportación PreNómina Excel bloqueada
    with pytest.raises(HTTPException) as exc_xl:
        await export_prenomina_excel(period_id=period_id, db=mock_db, current_user=admin_user)
    assert exc_xl.value.status_code == 400

    # 5. Exportación Expediente PDF Lote bloqueada
    with pytest.raises(HTTPException) as exc_pdf:
        await export_payroll_period_batch_pdf(period_id=period_id, db=mock_db, current_user=admin_user)
    assert exc_pdf.value.status_code == 400


def test_lunch_deducted_only_when_checkbox_checked():
    """AUD-006: La deducción de comida solo aplica si el turno tiene marcado el checkbox comida_descontable."""
    # 1. Turno con comida_descontable = True (marcado)
    shift_descontable = Shift(
        id=uuid.uuid4(),
        nombre="Turno 6h Con Comida Descontable",
        hora_entrada=time(8, 0),
        hora_salida=time(14, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        comida_descontable=True,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1006",
        punch_time=datetime(2026, 10, 19, 8, 0, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1006",
        punch_time=datetime(2026, 10, 19, 14, 0, tzinfo=mx_tz),
        status=1,
    )

    res_desc = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1006",
        shift=shift_descontable,
        raw_punches=[p_in, p_out],
    )
    # 6h brutas - 1h comida = 5.00h netas
    assert res_desc.horas_comida == Decimal("1.00")
    assert res_desc.horas_trabajadas == Decimal("5.00")

    # 2. Turno con comida_descontable = False (desmarcado)
    shift_no_descontable = Shift(
        id=uuid.uuid4(),
        nombre="Turno 6h Sin Deducción Comida",
        hora_entrada=time(8, 0),
        hora_salida=time(14, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        comida_descontable=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )

    res_no_desc = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1006",
        shift=shift_no_descontable,
        raw_punches=[p_in, p_out],
    )
    # Sin descuento de comida: 6h brutas = 6.00h netas trabajadas
    assert res_no_desc.horas_comida == Decimal("0.00")
    assert res_no_desc.horas_trabajadas == Decimal("6.00")


def test_overtime_split_mixed_criteria_daily_and_weekly_caps():
    """AUD-004: Desglose mixto de horas extra con tope diario (3h) y semanal (9h / 12h)."""
    # 1. Tope diario (3h): 5h autorizadas en un solo día sin acumulación previa
    # -> 3.00h dobles y 2.00h triples
    d1, t1 = AttendanceCalculationEngine.calculate_overtime_split(
        horas_autorizadas=Decimal("5.00"),
        tipo="doble",
        accumulated_weekly_doubles=Decimal("0.00"),
    )
    assert d1 == Decimal("3.00")
    assert t1 == Decimal("2.00")

    # 2. Tope semanal: 2h autorizadas hoy con 8h dobles acumuladas en la semana
    # -> 1.00h doble (llega a 9h) y 1.00h triple
    d2, t2 = AttendanceCalculationEngine.calculate_overtime_split(
        horas_autorizadas=Decimal("2.00"),
        tipo="doble",
        accumulated_weekly_doubles=Decimal("8.00"),
    )
    assert d2 == Decimal("1.00")
    assert t2 == Decimal("1.00")

    # 3. Tope semanal agotado: 3h autorizadas hoy con 9h ya acumuladas
    # -> 0.00h dobles y 3.00h triples
    d3, t3 = AttendanceCalculationEngine.calculate_overtime_split(
        horas_autorizadas=Decimal("3.00"),
        tipo="doble",
        accumulated_weekly_doubles=Decimal("9.00"),
    )
    assert d3 == Decimal("0.00")
    assert t3 == Decimal("3.00")

    # 4. Parámetro configurable expandido a 12h semanales
    # -> 10h acumuladas, 4h autorizadas hoy:
    # Candidato diario = min(4, 3) = 3h
    # Capacidad semanal = 12 - 10 = 2h
    # Dobles = min(3, 2) = 2.00h; Triples = 4 - 2 = 2.00h
    d4, t4 = AttendanceCalculationEngine.calculate_overtime_split(
        horas_autorizadas=Decimal("4.00"),
        tipo="doble",
        accumulated_weekly_doubles=Decimal("10.00"),
        max_weekly_doubles=Decimal("12.00"),
    )
    assert d4 == Decimal("2.00")
    assert t4 == Decimal("2.00")

    # 5. Tipo explícito "triple"
    d5, t5 = AttendanceCalculationEngine.calculate_overtime_split(
        horas_autorizadas=Decimal("3.50"),
        tipo="triple",
        accumulated_weekly_doubles=Decimal("0.00"),
    )
    assert d5 == Decimal("0.00")
    assert t5 == Decimal("3.50")


def test_calculate_day_with_approved_overtime():
    """AUD-004: calculate_day integra el cálculo de horas extra dobles y triples."""
    shift = Shift(
        id=uuid.uuid4(),
        nombre="Turno 8h",
        hora_entrada=time(8, 0),
        hora_salida=time(16, 0),
        tolerancia_minutos=10,
        retardo_mayor_minutos=30,
        minutos_comida=60,
        comida_descontable=False,
        dias_laborales=[1, 2, 3, 4, 5],
    )
    p_in = AttendanceLog(
        id=uuid.uuid4(),
        pin="1007",
        punch_time=datetime(2026, 10, 19, 8, 0, tzinfo=mx_tz),
        status=0,
    )
    p_out = AttendanceLog(
        id=uuid.uuid4(),
        pin="1007",
        punch_time=datetime(2026, 10, 19, 20, 0, tzinfo=mx_tz),
        status=1,
    )

    res = AttendanceCalculationEngine.calculate_day(
        target_date=date(2026, 10, 19),
        employee_pin="1007",
        shift=shift,
        raw_punches=[p_in, p_out],
        approved_overtime_hours=Decimal("4.00"),
        approved_overtime_type="doble",
        accumulated_weekly_doubles=Decimal("7.50"),
    )

    assert res.horas_extra == Decimal("4.00")
    # Candidato diario = min(4, 3) = 3; Capacidad semanal = 9 - 7.5 = 1.5h
    assert res.horas_extra_dobles == Decimal("1.50")
    assert res.horas_extra_triples == Decimal("2.50")

