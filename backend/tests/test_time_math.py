"""
Matemáticas del día: lo laborado + lo no laborado siempre suma lo programado, y la comida no pagada
nunca se descuenta como tiempo no laborado.
Turno 08:00-17:30, comida 13:00-14:00 descontable (510 min efectivos), tolerancia 10.
"""
from datetime import date, datetime, time
import zoneinfo

import pytest

from app.models.attendance import AttendanceLog
from app.services.attendance_calculation import AttendanceCalculationEngine as E
from tests.helpers import make_shift, view

TZ = zoneinfo.ZoneInfo("America/Mexico_City")
LUNES = date(2026, 12, 14)
MARTES = date(2026, 12, 15)


def p(h, m, s=0, d=LUNES):
    return AttendanceLog(pin="1", punch_time=datetime(d.year, d.month, d.day, h, m, s, tzinfo=TZ))


def calc(punches, comida_ventana=(time(13), time(14)), entrada=time(8), salida=time(17, 30), comida=60, d=LUNES):
    shift, rows = make_shift(entrada=entrada, salida=salida, comida=comida, comida_ventana=comida_ventana)
    return E.calculate_day(target_date=d, employee_pin="1", shift=view(shift, rows, d), raw_punches=punches)


@pytest.mark.parametrize("nombre,punches,laborados,no_laborados", [
    ("jornada completa", [p(8, 0), p(17, 30)], 510, 0),
    ("dentro de tolerancia (segundos ignorados)", [p(8, 10, 59), p(17, 30)], 500, 0),
    ("fuera de tolerancia: se descuenta todo", [p(8, 20), p(17, 30)], 490, 20),
    ("sale medio día antes de comer", [p(8, 0), p(12, 0)], 240, 270),
    ("llega después de comer", [p(15, 0), p(17, 30)], 150, 360),
    ("llega a media comida", [p(13, 30), p(17, 30)], 210, 300),
    ("sale a media comida", [p(8, 0), p(13, 30)], 300, 210),
    ("retardo y salida anticipada", [p(8, 20), p(16, 30)], 430, 80),
    ("comida de 45 min: no gana tiempo", [p(8, 0), p(13, 0), p(13, 45), p(17, 30)], 510, 0),
    ("comida de 90 min: se descuentan los 30 de más", [p(8, 0), p(13, 0), p(14, 30), p(17, 30)], 480, 30),
])
def test_daily_minutes_add_up(nombre, punches, laborados, no_laborados):
    r = calc(punches)
    assert (r.minutos_laborados, r.minutos_no_laborados) == (laborados, no_laborados), nombre
    if r.minutos_laborados <= 510 and "tolerancia (" not in nombre:  # la tolerancia perdona minutos no trabajados
        assert r.minutos_laborados + r.minutos_no_laborados == r.minutos_programados == 510, nombre


def test_night_shift_meal_after_midnight():
    noche = dict(entrada=time(22), salida=time(6), comida=30, comida_ventana=(time(2), time(2, 30)))
    assert calc([p(22, 0), p(6, 0, d=MARTES)], **noche).minutos_laborados == 450
    r = calc([p(22, 0), p(1, 0, d=MARTES)], **noche)  # se va antes de su comida
    assert (r.minutos_laborados, r.minutos_no_laborados) == (180, 270)


def test_without_meal_window_the_full_meal_is_deducted():
    r = calc([p(8, 0), p(12, 0)], comida_ventana=None)
    assert (r.minutos_laborados, r.minutos_no_laborados) == (180, 330)


def test_rest_day_work_only_deducts_meal_if_it_overlaps():
    sab = date(2026, 12, 19)
    assert calc([p(8, 0, d=sab), p(12, 0, d=sab)], d=sab).minutos_laborados == 240
    assert calc([p(8, 0, d=sab), p(17, 30, d=sab)], d=sab).minutos_laborados == 510


@pytest.mark.asyncio
async def test_punch_with_1970_clock_blocks_until_adjusted():
    from unittest.mock import MagicMock
    from app.services.prenomina import MX, invalid_clock_punches

    recibida = datetime(2026, 12, 15, 15, 50, tzinfo=MX)
    log = AttendanceLog(pin="10", punch_time=datetime(1970, 1, 1, 5, 1, tzinfo=MX), created_at=recibida)

    class S:
        def __init__(self, ajustado):
            self.ajustado = ajustado

        async def execute(self, stmt):
            m = MagicMock()
            if "attendance_adjustments" in str(stmt):
                m.first.return_value = ("id",) if self.ajustado else None
            else:
                m.all.return_value = [(log, "Reloj OMX")]
            return m

    rango = (datetime(2026, 12, 14, tzinfo=MX), datetime(2026, 12, 21, tzinfo=MX))
    pend = await invalid_clock_punches(S(False), *rango)
    assert [(p["codigo"], p["pin"], p["fecha"]) for p in pend] == [("CHECADA_FECHA_INVALIDA", "10", "2026-12-15")]
    assert "15:50" in pend[0]["mensaje"] and "1970-01-01" in pend[0]["mensaje"]
    assert await invalid_clock_punches(S(True), *rango) == []
