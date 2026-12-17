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


def test_short_break_returning_on_time_is_a_break():
    # Descanso programado de 15 min (10:00-10:15): regresar a los 14 es una pausa válida, no una checada repetida.
    c = classify(checadas((8, 0), (10, 0), (10, 14), (17, 30)), T(8), T(17, 30), PAUSAS)
    assert resumen(c)[2]["descanso"] == ("10:00", "10:14", 0) and c.ignoradas == []


def test_min_pause_is_proportional():
    from app.services.punch_classifier import min_pausa
    assert (min_pausa(15), min_pausa(20), min_pausa(60), min_pausa(5)) == (5, 6, 15, 3)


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
    # Queda pendiente hasta que alguien confirme "Terminar jornada" o registre el regreso.
    assert r.status == SummaryStatus.PENDIENTE_REVISION and r.tipo_incidencia == "sin_regreso_pausa"
    # 14:00-14:05 ya era su comida (no se paga): 360 laborados + 150 no laborados = 510 programados
    assert (r.minutos_laborados, r.minutos_no_laborados) == (360, 150)
    assert "no regresó" in r.notes


def test_end_of_day_confirmed_at_lunch_is_not_pending():
    # Ajuste "Terminar jornada" aprobado: la salida a comer se define como salida.
    fin = AttendanceLog(pin="1", punch_time=T(14, 5), status=1, is_manual=True, manual_reason="Permiso de salida")
    r = dia([p(8, 0), fin])
    assert r.status != SummaryStatus.PENDIENTE_REVISION
    assert (r.minutos_laborados, r.minutos_no_laborados) == (360, 150)
    assert "Fin de jornada definido por ajuste: Permiso de salida" in r.notes


def test_end_of_day_confirmed_after_morning_break():
    fin = AttendanceLog(pin="1", punch_time=T(10, 0), status=1, is_manual=True, manual_reason="Decidió no regresar")
    r = dia([p(8, 0), fin])
    assert r.status != SummaryStatus.PENDIENTE_REVISION
    # 08:00-10:00 = 120 laborados; 10:00-17:30 menos la comida 14-15 = 390 no laborados
    assert (r.minutos_laborados, r.minutos_no_laborados) == (120, 390)
    assert r.minutos_laborados + r.minutos_no_laborados == 510


@pytest.mark.asyncio
@pytest.mark.parametrize("solicitado", [False, True])
async def test_live_report_keeps_no_return_after_shift_end(monkeypatch, solicitado):
    """Salió a comer a las 14:05 y no volvió: a las 18:00 sigue 'no ha regresado' (no 'ya salió')."""
    import uuid
    from unittest.mock import MagicMock
    from app.services import live_status as ls

    punches = [AttendanceLog(id=uuid.uuid4(), pin="1", punch_time=T(8, 0), status=0, is_manual=False),
               AttendanceLog(id=uuid.uuid4(), pin="1", punch_time=T(14, 5), status=0, is_manual=False)]

    async def fake_load(db, pin, fecha, v):
        return punches, None, None
    monkeypatch.setattr(ls, "load_day_punches", fake_load)

    class S:
        async def execute(self, stmt):
            m = MagicMock()
            m.scalars.return_value.all.return_value = []
            m.first.return_value = ("id",) if solicitado and "attendance_adjustments" in str(stmt) else None
            return m

    shift, rows = make_shift(salida=time(17, 30), comida=60, comida_ventana=(time(14), time(15)))
    u = N(id=uuid.uuid4(), pin="1", nombre_completo="Prueba")
    r = await ls._estado_trabajador(S(), u, D, view(shift, rows, D), T(18, 0), 60)
    assert r["estado"] == "no_ha_regresado"
    assert (r["pausa_actual"]["tipo"], r["pausa_actual"]["salida"], r["pausa_actual"]["exceso"]) == ("comida", "14:05", 175)
    assert r["pausa_actual"]["fin_jornada_por_aprobar"] is solicitado


@pytest.mark.parametrize("con_goce,no_laborados,permiso", [(False, 150, 0), (True, 0, 150)])
def test_end_of_day_with_paid_or_unpaid_permit(con_goce, no_laborados, permiso):
    fin = AttendanceLog(pin="1", punch_time=T(14, 5), status=1, is_manual=True, manual_reason="Terminar jornada: permiso")
    fin.permiso_con_goce = con_goce
    r = dia([p(8, 0), fin])
    assert r.status != SummaryStatus.PENDIENTE_REVISION
    # 360 trabajados; las 150 restantes (14:05-17:30 sin la comida) se descuentan o se pagan como permiso
    assert (r.minutos_laborados, r.minutos_no_laborados, r.minutos_permiso_con_goce) == (360, no_laborados, permiso)
    assert r.minutos_laborados + r.minutos_no_laborados + r.minutos_permiso_con_goce == 510


def test_paid_permit_minutes_go_to_payroll_without_discount():
    from app.services.prenomina import incidencias_from_days
    concepts = {c: {"nombre": c, "tipo": t, "unidad": "minutos", "activo": True}
                for c, t in (("TIEMPO_NO_LABORADO", "deduccion"), ("PERMISO_CON_GOCE_MINUTOS", "informativo"))}
    dias = [{"fecha": "2026-12-14", "estatus": "normal", "minutos_no_laborados": 0, "minutos_permiso_con_goce": 150}]
    assert [(i["concepto"], i["cantidad"]) for i in incidencias_from_days(dias, concepts)] == [("PERMISO_CON_GOCE_MINUTOS", 150)]
