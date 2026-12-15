"""
Casos de auditoría del cálculo diario completo (calculate_daily_summary_async) en minutos enteros.
"""
import uuid
from datetime import date, datetime, time, timedelta
from unittest.mock import MagicMock, patch
import zoneinfo

import pytest
from fastapi import HTTPException

from app.api.v1.attendances import delete_punch
from app.api.v1.payroll_periods import consolidate_from_payload
from app.models.attendance import AttendanceLog
from app.models.overtime import OvertimeAuthorization
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.workers.tasks.summary_calculator import calculate_daily_summary_async
from tests.helpers import WorkerSession, make_shift

MX = zoneinfo.ZoneInfo("America/Mexico_City")
PATCH = "app.workers.tasks.summary_calculator.AsyncWorkerSessionLocal"


def log(pin, dt, st=0):
    return AttendanceLog(id=uuid.uuid4(), pin=pin, punch_time=dt.replace(tzinfo=MX), status=st)


async def run(session: WorkerSession, fecha: date, pin: str) -> dict:
    with patch(PATCH, return_value=session):
        await calculate_daily_summary_async(fecha, employee_pin=pin)
    return session.upserted


@pytest.mark.asyncio
async def test_double_punch_with_real_exit_discards_bounce():
    """AUD-001: 08:00:10 y 08:00:25 (rebote) + comida + salida 17:00 → 480 min laborados."""
    d = date(2026, 10, 20)
    user = BiometricUser(id=uuid.uuid4(), pin="9001", is_active=True)
    shift, rows = make_shift()
    punches = [log("9001", datetime(2026, 10, 20, 8, 0, 10)), log("9001", datetime(2026, 10, 20, 8, 0, 25)),
               log("9001", datetime(2026, 10, 20, 13, 0)), log("9001", datetime(2026, 10, 20, 14, 0)),
               log("9001", datetime(2026, 10, 20, 17, 0), 1)]
    up = await run(WorkerSession(user, shift, rows, punches), d, "9001")
    assert up["salida"] == punches[-1].punch_time
    assert up["minutos_comida"] == 60
    assert up["minutos_laborados"] == 480
    assert up["minutos_no_laborados"] == 0
    assert up["status"] == SummaryStatus.NORMAL


@pytest.mark.asyncio
async def test_double_punch_without_exit_is_pending_review():
    d = date(2026, 10, 20)
    user = BiometricUser(id=uuid.uuid4(), pin="9001", is_active=True)
    shift, rows = make_shift()
    punches = [log("9001", datetime(2026, 10, 20, 8, 0, 10)), log("9001", datetime(2026, 10, 20, 8, 0, 25))]
    up = await run(WorkerSession(user, shift, rows, punches), d, "9001")
    assert up["salida"] is None
    assert up["status"] == SummaryStatus.PENDIENTE_REVISION
    assert "omisión de checada de salida" in up["notes"].lower()


@pytest.mark.asyncio
async def test_night_shift_pairs_next_day_exit_and_no_false_tardiness():
    """AUD-002: 22:00 → 06:00 del día siguiente."""
    user = BiometricUser(id=uuid.uuid4(), pin="9002", is_active=True)
    shift, rows = make_shift(entrada=time(22, 0), salida=time(6, 0), comida=30, tolerancia=15)
    p_in, p_out = log("9002", datetime(2026, 10, 21, 22, 0)), log("9002", datetime(2026, 10, 22, 6, 0), 1)

    up1 = await run(WorkerSession(user, shift, rows, [p_in, p_out], punch_filter=True), date(2026, 10, 21), "9002")
    assert up1["salida"] == p_out.punch_time
    assert up1["minutos_laborados"] == 450
    assert up1["status"] == SummaryStatus.NORMAL

    up2 = await run(WorkerSession(user, shift, rows, [p_in, p_out], punch_filter=True), date(2026, 10, 22), "9002")
    assert up2["retardo_minutos"] == 0


@pytest.mark.asyncio
async def test_weekly_overtime_cap_splits_doubles_and_triples():
    """
    Art. 66/68 reformados, 2026: tope de 9 h dobles por semana.
    Lunes 240 + martes 240 aprobados; hoy 180 → 60 dobles y 120 triples.
    """
    d = date(2026, 10, 22)  # jueves
    uid = uuid.uuid4()
    user = BiometricUser(id=uid, pin="9004", is_active=True)
    shift, rows = make_shift(salida=time(16, 0), comida=0)
    monday = d - timedelta(days=d.weekday())
    ot_today = OvertimeAuthorization(biometric_user_id=uid, fecha=d, minutos_detectados=180, minutos_autorizados=180,
                                     tipo="doble", status="aprobado")
    ots = [OvertimeAuthorization(biometric_user_id=uid, fecha=f, minutos_autorizados=240, tipo="doble", status="aprobado")
           for f in (monday, monday + timedelta(days=1))] + [ot_today]
    week_sums = [AttendanceSummary(fecha=f, employee_pin="9004", minutos_laborados=480 + 240, minutos_programados=480,
                                   minutos_extra_dobles=0, minutos_extra_triples=0, alertas_legales=[])
                 for f in (monday, monday + timedelta(days=1))]
    week_sums.append(AttendanceSummary(fecha=d, employee_pin="9004", minutos_laborados=480 + 180, minutos_programados=480,
                                       minutos_extra_dobles=0, minutos_extra_triples=0, alertas_legales=[]))
    punches = [log("9004", datetime(2026, 10, 22, 8, 0)), log("9004", datetime(2026, 10, 22, 19, 0), 1)]

    up = await run(WorkerSession(user, shift, rows, punches, ot=ot_today, week_ots=ots, week_sums=week_sums), d, "9004")
    assert up["minutos_extra_autorizados"] == 180
    assert [s.minutos_extra_dobles for s in week_sums] == [240, 240, 60]
    assert week_sums[-1].minutos_extra_triples == 120


@pytest.mark.asyncio
async def test_overtime_is_detected_in_minutes_when_leaving_late():
    d = date(2026, 10, 20)
    user = BiometricUser(id=uuid.uuid4(), pin="9005", is_active=True)
    shift, rows = make_shift()
    session = WorkerSession(user, shift, rows, [log("9005", datetime(2026, 10, 20, 8, 0)), log("9005", datetime(2026, 10, 20, 18, 25, 40), 1)])
    await run(session, d, "9005")
    detected = [o for o in session.added if isinstance(o, OvertimeAuthorization)]
    assert len(detected) == 1
    assert detected[0].minutos_detectados == 85  # 17:00 → 18:25 (los segundos no cuentan)
    assert detected[0].status == "pendiente"
    assert session.upserted["minutos_extra_autorizados"] == 0


@pytest.mark.asyncio
async def test_delete_punch_is_rejected():
    """AUD-005: las checadas originales no se borran."""
    mock_log = log("9006", datetime(2026, 10, 20, 8, 0))
    admin = UserProfile(id=uuid.uuid4(), username="supervisor", full_name="Supervisor General", role="admin")

    class S:
        async def execute(self, stmt):
            m = MagicMock()
            m.scalar_one_or_none.return_value = mock_log
            return m

        async def delete(self, obj):
            pass

    with pytest.raises(HTTPException) as exc:
        await delete_punch(punch_id=mock_log.id, db=S(), current_user=admin)
    assert exc.value.status_code in (400, 403, 405)


def test_screen_summary_comes_from_the_payroll_document():
    """La pantalla del periodo usa el mismo documento que se envía a nómina (sin un segundo cálculo)."""
    def dia(fecha, estatus, entrada, retardo, no_lab, laborado):
        return {"fecha": fecha, "estatus": estatus, "tipo_incidencia": None, "entrada": entrada,
                "minutos_retardo": retardo, "minutos_salida_anticipada": 0, "minutos_no_laborados": no_lab,
                "minutos_laborados": laborado}
    payload = {"empleados": [{
        "pin": "9007", "nombre": "Carlos López", "numero_trabajador": "7", "rfc": None, "curp": None, "nss": None,
        "dias": [dia("2026-10-19", "incidencia", "2026-10-19T08:35:00-06:00", 35, 35, 445),
                 dia("2026-10-20", "pendiente_revision", "2026-10-20T08:00:00-06:00", 0, 480, 0)],
        "totales": {"minutos_programados": 960, "minutos_laborados": 445, "minutos_no_laborados": 35,
                    "minutos_extra_dobles": 0, "minutos_extra_triples": 0, "faltas": 0, "retardos": 1},
    }]}
    employees, totales = consolidate_from_payload(payload)
    e = employees[0]
    assert (e.dias_trabajados, e.jornadas_pendientes) == (1, 1)
    assert (e.minutos_laborados, e.minutos_retardo, e.minutos_no_laborados) == (445, 35, 35)
    assert totales["jornadas_pendientes"] == 1 and totales["minutos_laborados"] == 445
