"""
Motor diario: todo en minutos enteros.
Regla de la empresa: dentro de la tolerancia no hay descuento; fuera de ella se descuenta TODO el
retraso desde la hora de entrada (a minuto de reloj).
"""
import uuid
from datetime import date, datetime, time
import zoneinfo

from app.models.attendance import AttendanceLog
from app.models.break_override import BreakScheduleOverride
from app.models.summary import SummaryStatus
from app.models.time_replacement import TimeReplacementPermit
from app.services.attendance_calculation import AttendanceCalculationEngine
from tests.helpers import make_shift, view

MX = zoneinfo.ZoneInfo("America/Mexico_City")
LUNES = date(2026, 10, 19)


def punch(h, m, s=0, d=LUNES, st=0):
    return AttendanceLog(id=uuid.uuid4(), pin="1001", punch_time=datetime(d.year, d.month, d.day, h, m, s, tzinfo=MX), status=st)


def calc(shift_rows, punches, fecha=LUNES, **kw):
    shift, rows = shift_rows
    return AttendanceCalculationEngine.calculate_day(fecha, "1001", view(shift, rows, fecha), punches, **kw)


def test_within_tolerance_no_deduction():
    res = calc(make_shift(), [punch(8, 8), punch(17, 0)])
    assert res.status == SummaryStatus.NORMAL
    assert (res.retardo_minutos, res.minutos_no_laborados) == (0, 0)
    assert res.minutos_programados == 480  # 9 h - 60 min de comida
    assert res.minutos_laborados == 472  # 08:08-17:00 = 532 - 60


def test_tolerance_edge_compares_clock_minutes():
    """08:10:59 sigue siendo minuto 10 (dentro); 08:11 ya es retraso completo de 11 min."""
    assert calc(make_shift(), [punch(8, 10, 59), punch(17, 0)]).retardo_minutos == 0
    res = calc(make_shift(), [punch(8, 11), punch(17, 0)])
    assert (res.retardo_minutos, res.minutos_no_laborados, res.status) == (11, 11, SummaryStatus.RETARDO)


def test_beyond_tolerance_deducts_whole_delay():
    res = calc(make_shift(), [punch(8, 20), punch(17, 0)])
    assert (res.retardo_minutos, res.minutos_no_laborados) == (20, 20)


def test_tolerance_is_configurable():
    res = calc(make_shift(tolerancia=15), [punch(8, 14), punch(17, 0)])
    assert res.retardo_minutos == 0
    res = calc(make_shift(tolerancia=0), [punch(8, 1), punch(17, 0)])
    assert res.retardo_minutos == 1


def test_late_plus_early_leave():
    res = calc(make_shift(), [punch(8, 15), punch(16, 30)])
    assert (res.retardo_minutos, res.minutos_salida_anticipada, res.minutos_no_laborados) == (15, 30, 45)
    assert res.minutos_laborados == 435  # 08:15-16:30 = 495 - 60


def test_pin_27_major_delay():
    res = calc(make_shift(salida=time(17, 30)), [punch(9, 12, d=date(2026, 9, 22)), punch(17, 30, d=date(2026, 9, 22))], fecha=date(2026, 9, 22))
    assert (res.retardo_minutos, res.minutos_no_laborados) == (72, 72)
    assert res.status == SummaryStatus.INCIDENCIA  # retardo mayor (> 30)
    assert res.minutos_laborados == 438  # 09:12-17:30 = 498 - 60
    assert res.minutos_comida == 60


def test_replacement_permit_offsets_unworked_minutes():
    permit = TimeReplacementPermit(id=uuid.uuid4(), biometric_user_id=uuid.uuid4(), employee_pin="1001",
                                   fecha_incidencia=LUNES, minutos_autorizados=60, motivo="Reposición",
                                   status="aprobado", solicitado_por_user_id=uuid.uuid4())
    res = calc(make_shift(salida=time(17, 30)), [punch(9, 0), punch(17, 30)], replacement_permits=[permit])
    assert res.retardo_minutos == 60
    assert res.minutos_no_laborados == 0


def test_missing_exit_is_pending_review():
    res = calc(make_shift(), [punch(8, 0)])
    assert res.status == SummaryStatus.PENDIENTE_REVISION
    assert res.salida is None
    assert res.tipo_incidencia == "jornada_incompleta"
    assert res.minutos_no_laborados == 480


def test_automatic_exit_uses_schedule():
    res = calc(make_shift(salida_automatica=True), [punch(8, 0)])
    assert res.salida_automatica_aplicada is True
    assert res.minutos_laborados == 480


def test_absence_loses_effective_scheduled_minutes():
    res = calc(make_shift(), [])
    assert res.status == SummaryStatus.FALTA
    assert res.minutos_no_laborados == 480  # no 540: la comida no se paga
    assert res.minutos_comida == 0


def test_lunch_only_deducted_when_marked():
    assert calc(make_shift(comida=60, comida_descontable=True), [punch(8, 0), punch(17, 0)]).minutos_laborados == 480
    assert calc(make_shift(comida=30, comida_descontable=False), [punch(8, 0), punch(17, 0)]).minutos_laborados == 540


def test_deductible_rest_break_is_subtracted():
    res = calc(make_shift(comida=60, descanso=10, descanso_descontable=True), [punch(8, 0), punch(17, 0)])
    assert res.minutos_programados == 470
    assert res.minutos_laborados == 470


def test_authorized_break_override_replaces_minutes():
    ov = BreakScheduleOverride(id=uuid.uuid4(), fecha=LUNES, tipo="comida", hora_inicio_autorizada=time(14, 0),
                               hora_fin_autorizada=time(14, 30), minutos_autorizados=30, motivo="Junta", autorizado_por="RH")
    res = calc(make_shift(), [punch(8, 0), punch(17, 0)], overrides=[ov])
    assert res.minutos_comida == 30
    assert res.minutos_laborados == 510


def test_rest_day_with_punches_records_time():
    domingo = date(2026, 10, 25)
    res = calc(make_shift(), [punch(9, 0, d=domingo), punch(13, 0, d=domingo)], fecha=domingo)
    assert res.status == SummaryStatus.DIA_LIBRE
    assert res.minutos_programados == 0
    assert res.minutos_laborados == 240 - 60  # la comida del turno se descuenta del lapso


def test_day_specific_schedule_saturday():
    """Horario distinto el sábado (08:00-13:00 sin comida)."""
    from app.models.shift_day_schedule import ShiftDaySchedule
    shift, rows = make_shift()
    rows.append(ShiftDaySchedule(id=uuid.uuid4(), shift_id=shift.id, dia_semana=6, hora_entrada=time(8, 0),
                                 hora_salida=time(13, 0), minutos_comida=0, comida_descontable=True,
                                 minutos_descanso=0, descanso_descontable=False))
    sab = date(2026, 10, 24)
    res = calc((shift, rows), [punch(8, 0, d=sab), punch(12, 0, d=sab)], fecha=sab)
    assert res.minutos_programados == 300
    assert res.minutos_salida_anticipada == 60


def test_night_shift_crosses_midnight():
    res = calc(make_shift(entrada=time(22, 0), salida=time(6, 0), comida=30),
               [punch(22, 5), punch(6, 0, d=date(2026, 10, 20))])
    assert res.retardo_minutos == 0
    assert res.minutos_programados == 450
    assert res.minutos_laborados == 445


def test_bounce_punches_are_discarded():
    res = calc(make_shift(), [punch(8, 0, 10), punch(8, 0, 25)])
    assert res.status == SummaryStatus.PENDIENTE_REVISION
