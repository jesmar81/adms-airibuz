"""Identificación de checadas (entrada, salida/regreso de comida y descanso, salida) y su efecto en el día."""
from datetime import date, datetime, time
from types import SimpleNamespace as N
import zoneinfo

import pytest

from app.models.attendance import AttendanceLog
from app.models.summary import SummaryStatus
from app.services.attendance_calculation import AttendanceCalculationEngine as E
from app.services.punch_classifier import PausaProgramada, classify
from tests.helpers import make_shift, view

TZ = zoneinfo.ZoneInfo("America/Mexico_City")
D = date(2026, 12, 14)
T = lambda h, m=0: datetime(D.year, D.month, D.day, h, m, tzinfo=TZ)
PAUSAS = [PausaProgramada("descanso", T(10), T(10, 15), 15), PausaProgramada("comida", T(14), T(15), 60)]


def checadas(*horas, tipos=None):
    tipos = tipos or {}
    return [N(punch_time=T(*h), status=tipos.get(i, 0), is_manual=i in tipos) for i, h in enumerate(horas)]


def resumen(c):
    f = lambda p: p.punch_time.strftime("%H:%M") if p else None
    return (f(c.entrada), f(c.salida), {p.nombre: (f(p.salida), f(p.regreso), p.exceso) for p in c.pausas}, c.faltantes)


@pytest.mark.parametrize("horas,esperado", [
    ([(8, 0), (17, 30)], ("08:00", "17:30", {"descanso": (None, None, 0), "comida": (None, None, 0)}, [])),
    ([(8, 0), (10, 0), (10, 20), (14, 0), (15, 10), (17, 30)],
     ("08:00", "17:30", {"descanso": ("10:00", "10:20", 5), "comida": ("14:00", "15:10", 10)}, [])),
    # Dos checadas cercanas a la comida: la primera es la entrada y la segunda la salida a comer.
    ([(13, 50), (14, 0), (15, 0), (17, 30)],
     ("13:50", "17:30", {"descanso": (None, None, 0), "comida": ("14:00", "15:00", 0)}, [])),
    ([(8, 0), (14, 0), (17, 30)],
     ("08:00", "17:30", {"descanso": (None, None, 0), "comida": ("14:00", None, 0)}, ["comida:regreso"])),
    ([(8, 0), (15, 0), (17, 30)],
     ("08:00", "17:30", {"descanso": (None, None, 0), "comida": (None, "15:00", 0)}, ["comida:salida"])),
    ([(8, 0), (12, 0)], ("08:00", "12:00", {"descanso": (None, None, 0), "comida": (None, None, 0)}, [])),
])
def test_classification(horas, esperado):
    assert resumen(classify(checadas(*horas), T(8), T(17, 30), PAUSAS)) == esperado


def test_repeated_punch_is_ignored():
    c = classify(checadas((8, 0), (8, 5), (17, 30)), T(8), T(17, 30), PAUSAS)
    assert [p.punch_time.strftime("%H:%M") for p in c.ignoradas] == ["08:05"] and c.salida is not None


def test_type_defined_by_a_person_wins():
    c = classify(checadas((14, 0), (15, 0), (17, 30), tipos={0: 2}), T(8), T(17, 30), PAUSAS)
    assert c.entrada is None and c.faltantes == ["entrada"] and c.pausas[1].salida is not None


def test_live_mode_only_flags_what_is_already_due():
    en_comida = classify(checadas((8, 0), (14, 0)), T(8), T(17, 30), PAUSAS, ahora=T(14, 5))
    assert en_comida.pausas[1].salida is not None and en_comida.faltantes == []
    no_regresa = classify(checadas((8, 0), (14, 0)), T(8), T(17, 30), PAUSAS, ahora=T(15, 30))
    assert no_regresa.faltantes == ["comida:regreso"]
    assert classify([], T(8), T(17, 30), PAUSAS, ahora=T(7, 50)).faltantes == []


def p(h, m):
    return AttendanceLog(pin="1", punch_time=T(h, m), status=0, is_manual=False)


def dia(punches):
    shift, rows = make_shift(salida=time(17, 30), comida=60, comida_ventana=(time(14), time(15)))
    return E.calculate_day(target_date=D, employee_pin="1", shift=view(shift, rows, D), raw_punches=punches)


def test_late_return_from_lunch_is_discounted_and_recorded():
    r = dia([p(8, 0), p(14, 0), p(15, 20), p(17, 30)])
    assert (r.minutos_laborados, r.minutos_no_laborados) == (490, 20)
    assert r.pausas == [{"tipo": "comida", "salida": "14:00", "regreso": "15:20", "minutos": 80, "permitidos": 60, "exceso": 20}]


def test_missing_return_from_lunch_needs_review():
    r = dia([p(8, 0), p(14, 0), p(17, 30)])
    assert r.status == SummaryStatus.PENDIENTE_REVISION and "regreso de comida" in r.notes


def test_left_for_lunch_and_never_came_back():
    r = dia([p(8, 0), p(14, 5)])
    assert r.status != SummaryStatus.PENDIENTE_REVISION
    # 14:00-14:05 ya era su comida (no se paga): 360 laborados + 150 no laborados = 510 programados
    assert (r.minutos_laborados, r.minutos_no_laborados) == (360, 150)
    assert "no regresó" in r.notes
