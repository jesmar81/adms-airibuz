"""Pruebas de las reglas de jornada LFT (reforma DOF 01-05-2026). Todo en minutos enteros."""
from datetime import date, datetime, time
from decimal import Decimal
import zoneinfo

import pytest

from app.core import labor_law as ll
from app.core.labor_law import BreakSpec, DaySchedule, OvertimeDayInput

mx = zoneinfo.ZoneInfo("America/Mexico_City")
H = 60  # minutos por hora


# ---------------------------------------------------------------- topes por fecha
@pytest.mark.parametrize("d,expected_h", [
    (date(2025, 6, 1), 48),
    (date(2026, 12, 31), 48),
    (date(2027, 1, 1), 46),
    (date(2027, 12, 31), 46),
    (date(2028, 1, 1), 44),
    (date(2028, 2, 29), 44),   # bisiesto
    (date(2029, 1, 1), 42),
    (date(2029, 12, 31), 42),
    (date(2030, 1, 1), 40),
    (date(2040, 1, 1), 40),
])
def test_weekly_ordinary_limit_by_date(d, expected_h):
    assert ll.weekly_ordinary_limit_minutes(d) == expected_h * H


@pytest.mark.parametrize("d,expected_h", [
    (date(2026, 6, 1), 9), (date(2027, 12, 31), 9), (date(2028, 1, 1), 10),
    (date(2029, 1, 1), 11), (date(2030, 1, 1), 12), (date(2031, 5, 5), 12),
])
def test_weekly_overtime_double_limit_by_date(d, expected_h):
    assert ll.weekly_overtime_double_limit_minutes(d) == expected_h * H


def test_reform_effective_date_changes_daily_overtime_rules():
    assert ll.overtime_daily_limit_minutes(date(2026, 4, 30)) == 3 * H
    assert ll.overtime_max_days_per_week(date(2026, 4, 30)) == 3
    assert ll.triple_weekly_limit_minutes(date(2026, 4, 30)) is None
    assert ll.daily_total_limit_minutes(date(2026, 4, 30)) is None
    assert ll.overtime_daily_limit_minutes(date(2026, 5, 1)) == 4 * H
    assert ll.overtime_max_days_per_week(date(2026, 5, 1)) == 4
    assert ll.triple_weekly_limit_minutes(date(2026, 5, 1)) == 4 * H
    assert ll.daily_total_limit_minutes(date(2026, 5, 1)) == 12 * H


# ---------------------------------------------------------------- semanas
@pytest.mark.parametrize("d,start_dow,expected", [
    (date(2027, 1, 1), 1, date(2026, 12, 28)),   # viernes -> lunes anterior
    (date(2027, 1, 1), 4, date(2026, 12, 31)),   # semana jueves-miércoles
    (date(2027, 1, 1), 7, date(2026, 12, 27)),   # semana domingo-sábado
    (date(2027, 1, 1), 5, date(2027, 1, 1)),     # mismo día de inicio
    (date(2028, 2, 29), 1, date(2028, 2, 28)),   # bisiesto
    (date(2029, 1, 1), 1, date(2029, 1, 1)),     # 2029-01-01 es lunes
])
def test_week_start_for(d, start_dow, expected):
    assert ll.week_start_for(d, start_dow) == expected


def test_week_start_invalid_day():
    with pytest.raises(ValueError):
        ll.week_start_for(date(2027, 1, 1), 0)


def test_week_days_spans_seven_calendar_days_across_year():
    days = ll.week_days(date(2026, 12, 28))
    assert days[0] == date(2026, 12, 28) and days[-1] == date(2027, 1, 3)
    assert len(days) == 7


def test_week_crossing_new_year_uses_strictest_limit():
    lim = ll.limits_for_week(date(2026, 12, 28))  # lun 28-dic-2026 .. dom 3-ene-2027
    assert lim.ordinary_minutes == 46 * H
    assert lim.crosses_limit_change is True
    lim = ll.limits_for_week(date(2027, 12, 27))  # .. dom 2-ene-2028
    assert lim.ordinary_minutes == 44 * H
    assert lim.overtime_double_minutes == 9 * H  # min(9 de 2027, 10 de 2028)


def test_week_not_crossing():
    lim = ll.limits_for_week(date(2029, 1, 1))
    assert lim.ordinary_minutes == 42 * H and lim.crosses_limit_change is False
    lim = ll.limits_for_week(date(2028, 12, 25))  # 25..31 dic 2028
    assert lim.ordinary_minutes == 44 * H and lim.crosses_limit_change is False


def test_week_crossing_reform_date_uses_old_stricter_overtime_rules():
    lim = ll.limits_for_week(date(2026, 4, 27))  # lun 27-abr .. dom 3-may-2026
    assert lim.overtime_daily_minutes == 3 * H
    assert lim.overtime_max_days == 3
    assert lim.triple_weekly_minutes == 4 * H  # el más estricto de los que sí existen


# ---------------------------------------------------------------- tipo de jornada (Art. 60)
@pytest.mark.parametrize("ini,fin,tipo", [
    (time(6, 0), time(14, 0), "diurna"),
    (time(8, 0), time(20, 0), "diurna"),
    (time(22, 0), time(6, 0), "nocturna"),
    (time(15, 0), time(23, 0), "mixta"),     # 3 h nocturnas
    (time(14, 0), time(22, 30), "mixta"),    # 2.5 h nocturnas
    (time(16, 0), time(23, 30), "nocturna"), # 3.5 h nocturnas -> nocturna
    (time(5, 0), time(13, 0), "mixta"),      # 1 h nocturna
])
def test_classify_jornada(ini, fin, tipo):
    assert ll.classify_jornada(ini, fin) == tipo


def test_span_minutes_crossing_midnight():
    assert ll.span_minutes(time(22, 0), time(6, 0)) == 8 * H
    assert ll.span_minutes(time(8, 0), time(17, 30)) == 9 * H + 30


# ---------------------------------------------------------------- validación de horarios
def _lv(entrada=time(8), salida=time(17), comida=60, descontable=True, dias=(1, 2, 3, 4, 5)):
    return [DaySchedule(d, entrada, salida, [BreakSpec("Comida", comida, descontable)]) for d in dias]


def test_40h_schedule_complies_every_year():
    proj = ll.compliance_projection(_lv())
    assert all(p["cumple"] for p in proj)
    assert proj[0]["semana_normal"]["efectivo_semanal_minutos"] == 40 * H


def test_lunch_not_deductible_counts_as_work_time():
    # Si el trabajador no puede salir en la comida, cuenta como jornada (Art. 64): 9 h x 5 = 45 h
    days = _lv(descontable=False)
    assert ll.schedule_effective_minutes(days) == 45 * H


def test_46h_schedule_ok_until_2027_fails_2028_including_frontier_week():
    days = _lv() + [DaySchedule(6, time(8), time(14), [BreakSpec("Descanso", 30, False)])]
    assert ll.schedule_effective_minutes(days) == 46 * H
    proj = {p["anio"]: p for p in ll.compliance_projection(days)}
    assert proj[2026]["cumple"] and proj[2027]["cumple"]
    assert not proj[2028]["cumple"]
    # La semana que contiene el 1-ene-2028 empieza el 27-dic-2027 y ya debe exigir 44 h
    frontera = proj[2028]["semana_de_cambio_de_anio"]
    assert frontera["limites"]["semana_inicio"] == "2027-12-27"
    assert frontera["holgura_minutos"] == -2 * H


def test_48h_schedule_fails_in_frontier_week_of_2027_even_if_part_is_2026():
    days = _lv() + [DaySchedule(6, time(8), time(16), [BreakSpec("Descanso", 30, False)])]
    assert ll.schedule_effective_minutes(days) == 48 * H
    res = ll.validate_weekly_schedule(days, date(2026, 12, 28))
    assert res["cumple"] is False
    codes = {h["codigo"] for h in res["hallazgos"]}
    assert "EXCEDE_JORNADA_SEMANAL" in codes and "SEMANA_CRUZA_CAMBIO_DE_TOPE" in codes
    assert ll.validate_weekly_schedule(days, date(2026, 12, 21))["cumple"] is True


def test_seven_working_days_violates_rest_day():
    days = _lv(entrada=time(8), salida=time(13), comida=0, dias=range(1, 8))
    res = ll.validate_weekly_schedule(days, date(2027, 3, 1))
    assert "SIN_DIA_DESCANSO" in {h["codigo"] for h in res["hallazgos"]}


def test_daily_over_8h_is_warning_but_over_12h_is_error():
    d = DaySchedule(1, time(7), time(17), [BreakSpec("Comida", 60, True)])  # 9 h
    codes = {(i.nivel, i.codigo) for i in ll.validate_daily_schedule(d)}
    assert ("advertencia", "EXCEDE_JORNADA_DIARIA") in codes
    d = DaySchedule(1, time(6), time(19), [BreakSpec("Comida", 30, True)])  # 12.5 h
    codes = {(i.nivel, i.codigo) for i in ll.validate_daily_schedule(d)}
    assert ("error", "EXCEDE_12H_DIARIAS") in codes


def test_missing_30_min_break_warning():
    d = DaySchedule(1, time(8), time(16), [])
    assert "SIN_DESCANSO_30_MIN" in {i.codigo for i in ll.validate_daily_schedule(d)}


# ---------------------------------------------------------------- tiempo extra semanal
def _ot(*items):
    return [OvertimeDayInput(fecha=d, minutos_autorizados=m) for d, m in items]


def test_overtime_2027_weekly_cap_9h():
    wk = date(2027, 3, 1)  # lunes
    res = ll.split_weekly_overtime(_ot(
        (date(2027, 3, 1), 4 * H), (date(2027, 3, 2), 4 * H), (date(2027, 3, 3), 3 * H), (date(2027, 3, 4), 1 * H),
    ), wk)
    d = res.dias
    assert (d[date(2027, 3, 1)].minutos_dobles, d[date(2027, 3, 1)].minutos_triples) == (240, 0)
    assert (d[date(2027, 3, 2)].minutos_dobles, d[date(2027, 3, 2)].minutos_triples) == (240, 0)
    assert (d[date(2027, 3, 3)].minutos_dobles, d[date(2027, 3, 3)].minutos_triples) == (60, 120)
    assert (d[date(2027, 3, 4)].minutos_dobles, d[date(2027, 3, 4)].minutos_triples) == (0, 60)
    assert res.total_dobles == 9 * H and res.total_triples == 3 * H
    assert res.alertas == []


def test_overtime_triples_over_4h_alert():
    wk = date(2027, 3, 1)
    res = ll.split_weekly_overtime(_ot(
        (date(2027, 3, 1), 4 * H), (date(2027, 3, 2), 4 * H), (date(2027, 3, 3), 4 * H), (date(2027, 3, 4), 2 * H),
    ), wk)
    assert res.total_dobles == 9 * H and res.total_triples == 5 * H
    assert any("Art. 68" in a for a in res.alertas)


def test_overtime_daily_cap_4h_and_max_4_days():
    wk = date(2028, 3, 6)  # 2028: tope 10 h
    res = ll.split_weekly_overtime(_ot(*[(date(2028, 3, 6 + i), 60) for i in range(5)]), wk)
    assert [res.dias[date(2028, 3, 6 + i)].minutos_dobles for i in range(5)] == [60, 60, 60, 60, 0]
    assert res.dias[date(2028, 3, 10)].minutos_triples == 60
    res = ll.split_weekly_overtime(_ot((date(2028, 3, 6), 5 * H)), wk)
    assert (res.total_dobles, res.total_triples) == (4 * H, 1 * H)


def test_overtime_order_independent_of_input_order():
    wk = date(2027, 3, 1)
    a = ll.split_weekly_overtime(_ot((date(2027, 3, 3), 300), (date(2027, 3, 1), 300)), wk)
    b = ll.split_weekly_overtime(_ot((date(2027, 3, 1), 300), (date(2027, 3, 3), 300)), wk)
    assert {k: (v.minutos_dobles, v.minutos_triples) for k, v in a.dias.items()} == \
           {k: (v.minutos_dobles, v.minutos_triples) for k, v in b.dias.items()}
    assert a.dias[date(2027, 3, 1)].minutos_dobles == 240


def test_overtime_forced_triple_and_out_of_week_ignored():
    wk = date(2027, 3, 1)
    res = ll.split_weekly_overtime([
        OvertimeDayInput(date(2027, 3, 1), 60, forzar_triple=True),
        OvertimeDayInput(date(2027, 3, 8), 60),  # siguiente semana: se ignora
    ], wk)
    assert (res.total_dobles, res.total_triples) == (0, 60)
    assert date(2027, 3, 8) not in res.dias


def test_overtime_12h_daily_alert():
    res = ll.split_weekly_overtime([OvertimeDayInput(date(2027, 3, 1), 4 * H, minutos_ordinarios_laborados=9 * H)], date(2027, 3, 1))
    assert any("12 h" in a for a in res.alertas)


def test_overtime_pre_reform_rules():
    wk = date(2026, 4, 6)
    res = ll.split_weekly_overtime(_ot(*[(date(2026, 4, 6 + i), 4 * H) for i in range(4)]), wk)
    # 3 h diarias, 3 días -> 9 h dobles; el resto triple, sin tope de triples
    assert res.total_dobles == 9 * H and res.total_triples == 7 * H
    assert res.alertas == []


def test_overtime_week_crossing_2028_uses_9h_cap():
    wk = date(2027, 12, 27)
    res = ll.split_weekly_overtime(_ot(
        (date(2027, 12, 27), 4 * H), (date(2027, 12, 28), 4 * H), (date(2028, 1, 1), 2 * H),
    ), wk)
    assert res.total_dobles == 9 * H and res.total_triples == 1 * H


# ---------------------------------------------------------------- tolerancia y descuentos
P = datetime(2027, 3, 1, 11, 0, tzinfo=mx)


@pytest.mark.parametrize("real,tol,expected", [
    (datetime(2027, 3, 1, 10, 55, tzinfo=mx), 10, (0, 0)),
    (datetime(2027, 3, 1, 11, 0, 59, tzinfo=mx), 10, (0, 0)),
    (datetime(2027, 3, 1, 11, 10, 0, tzinfo=mx), 10, (10, 0)),
    (datetime(2027, 3, 1, 11, 10, 59, tzinfo=mx), 10, (10, 0)),   # reloj marca 11:10 -> dentro de tolerancia
    (datetime(2027, 3, 1, 11, 11, 0, tzinfo=mx), 10, (11, 11)),    # 1 min fuera -> se descuentan los 11
    (datetime(2027, 3, 1, 11, 20, 0, tzinfo=mx), 10, (20, 20)),    # ejemplo de la empresa
    (datetime(2027, 3, 1, 11, 0, 45, tzinfo=mx), 0, (0, 0)),
    (datetime(2027, 3, 1, 11, 1, 0, tzinfo=mx), 0, (1, 1)),
    (datetime(2027, 3, 1, 11, 14, 0, tzinfo=mx), 15, (14, 0)),     # tolerancia configurable
])
def test_late_minutes_company_rule(real, tol, expected):
    assert ll.late_minutes(P, real, tol) == expected


def test_early_leave_minutes():
    prog = datetime(2027, 3, 1, 17, 0, tzinfo=mx)
    assert ll.early_leave_minutes(prog, datetime(2027, 3, 1, 16, 59, 30, tzinfo=mx)) == 1
    assert ll.early_leave_minutes(prog, datetime(2027, 3, 1, 17, 0, 30, tzinfo=mx)) == 0
    assert ll.early_leave_minutes(prog, datetime(2027, 3, 1, 16, 30, tzinfo=mx)) == 30


@pytest.mark.parametrize("h,m", [(Decimal("1.33"), 80), (Decimal("0.25"), 15), ("2.5", 150), (None, 0), (Decimal("0.01"), 1)])
def test_hours_to_minutes(h, m):
    assert ll.hours_to_minutes(h) == m


def test_minutes_to_hours():
    assert ll.minutes_to_hours(80) == Decimal("1.33")
    assert ll.minutes_to_hours(2760) == Decimal("46.00")
