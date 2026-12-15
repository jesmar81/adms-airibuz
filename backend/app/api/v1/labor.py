"""
Cumplimiento de jornada (LFT reforma DOF 01-05-2026): horarios por día, validación de turnos,
proyección 2026-2030, alertas de asignaciones y reporte semanal real.
"""
import uuid
from datetime import date, timedelta
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.core import labor_law as ll
from app.models.shift import Shift, UserShift
from app.models.shift_day_schedule import ShiftDaySchedule
from app.models.summary import AttendanceSummary
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.labor import (
    CompliancePreviewIn,
    DayScheduleIn,
    DayScheduleOut,
    DaySchedulesPayload,
    WeekStartIn,
)
from app.services.app_settings import get_week_start, set_setting
from app.services.schedule_resolver import shift_to_day_schedules

router = APIRouter(tags=["Cumplimiento de Jornada (LFT 2026)"])

YEARS = (2026, 2027, 2028, 2029, 2030)


def _to_day_schedules(dias: List[DayScheduleIn]) -> List[ll.DaySchedule]:
    out = []
    for d in dias:
        breaks = []
        if d.minutos_comida:
            breaks.append(ll.BreakSpec("Comida", d.minutos_comida, d.comida_descontable))
        if d.minutos_descanso:
            breaks.append(ll.BreakSpec("Descanso", d.minutos_descanso, d.descanso_descontable))
        out.append(ll.DaySchedule(d.dia_semana, d.hora_entrada, d.hora_salida, breaks))
    return out


def _day_breakdown(days: List[ll.DaySchedule]) -> List[dict]:
    return [
        {
            "dia_semana": d.dia_semana,
            "dia": ll.DIAS_NOMBRE[d.dia_semana],
            "tipo_jornada": d.tipo_jornada,
            "bruto_minutos": d.bruto_minutos,
            "descansos_descontables_minutos": d.descontable_minutos,
            "efectivo_minutos": d.efectivo_minutos,
            "efectivo_horas": ll.minutes_to_hours(d.efectivo_minutos),
            "jornada_diaria_legal_minutos": ll.DAILY_ORDINARY_MINUTES[d.tipo_jornada],
        }
        for d in sorted(days, key=lambda x: x.dia_semana)
    ]


def _compliance_report(days: List[ll.DaySchedule], week_start_dow: int, today: Optional[date] = None) -> dict:
    today = today or date.today()
    current = ll.validate_weekly_schedule(days, ll.week_start_for(today, week_start_dow))
    return {
        "dia_inicio_semana": week_start_dow,
        "efectivo_semanal_minutos": ll.schedule_effective_minutes(days),
        "efectivo_semanal_horas": ll.minutes_to_hours(ll.schedule_effective_minutes(days)),
        "dias": _day_breakdown(days),
        "semana_actual": current,
        "proyeccion": ll.compliance_projection(days, YEARS, week_start_dow),
        "primera_semana_que_no_cumple": _first_failing_week(days, today, None, week_start_dow),
    }


def _first_failing_week(days: List[ll.DaySchedule], desde: date, hasta: Optional[date], week_start_dow: int) -> Optional[dict]:
    """
    Primera semana (a partir de `desde`) en que el horario rebasa el tope semanal. Como los topes solo
    cambian el 1 de enero, basta revisar la semana de `desde` y las semanas que contienen cada 1 de enero.
    """
    total = ll.schedule_effective_minutes(days)
    candidates = [ll.week_start_for(desde, week_start_dow)]
    for y in range(desde.year + 1, 2031):
        candidates.append(ll.first_week_start_of_year(y, week_start_dow))
    for ws in sorted(set(candidates)):
        if hasta is not None and ws > hasta:
            break
        lim = ll.limits_for_week(ws)
        if total > lim.ordinary_minutes:
            return {
                "semana_inicio": ws.isoformat(),
                "semana_fin": lim.week_end.isoformat(),
                "tope_minutos": lim.ordinary_minutes,
                "programado_minutos": total,
                "excede_minutos": total - lim.ordinary_minutes,
            }
    return None


async def _load_shift(db: AsyncSession, shift_id: uuid.UUID) -> Shift:
    shift = (await db.execute(select(Shift).where(Shift.id == shift_id))).scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Turno no encontrado")
    return shift


async def _day_rows(db: AsyncSession, shift_id: uuid.UUID) -> List[ShiftDaySchedule]:
    res = await db.execute(
        select(ShiftDaySchedule).where(ShiftDaySchedule.shift_id == shift_id).order_by(ShiftDaySchedule.dia_semana)
    )
    return list(res.scalars().all())


# ------------------------------------------------------------------ horarios por día
@router.get("/shifts/{shift_id}/days", response_model=List[DayScheduleOut])
async def get_shift_days(
    shift_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("schedules", "read")),
):
    await _load_shift(db, shift_id)
    return await _day_rows(db, shift_id)


@router.put("/shifts/{shift_id}/days")
async def put_shift_days(
    shift_id: uuid.UUID,
    payload: DaySchedulesPayload,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("schedules", "update")),
):
    """
    Reemplaza el horario por día del turno. Lista vacía = el turno vuelve a usar su horario general.
    Se rechaza (422) si el horario NO cumple la ley en la semana actual, salvo `forzar` por un admin.
    Los incumplimientos futuros (2027-2030) se devuelven como advertencia para planear con tiempo.
    """
    shift = await _load_shift(db, shift_id)
    week_start_dow = await get_week_start(db)

    if payload.dias:
        days = _to_day_schedules(payload.dias)
        report = _compliance_report(days, week_start_dow)
        if not report["semana_actual"]["cumple"]:
            if not (payload.forzar and current_user.role in ("admin", "superadmin")):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"mensaje": "El horario no cumple la LFT para la semana actual.", "cumplimiento": report},
                )

    await db.execute(delete(ShiftDaySchedule).where(ShiftDaySchedule.shift_id == shift_id))
    for d in payload.dias:
        db.add(ShiftDaySchedule(id=uuid.uuid4(), shift_id=shift_id, **d.model_dump()))
    if payload.dias:
        shift.dias_laborales = sorted(d.dia_semana for d in payload.dias)
    await db.commit()

    rows = await _day_rows(db, shift_id)
    days = shift_to_day_schedules(shift, rows)
    return {
        "dias": [DayScheduleOut.model_validate(r).model_dump() for r in rows],
        "cumplimiento": _compliance_report(days, week_start_dow),
    }


@router.get("/shifts/{shift_id}/compliance")
async def shift_compliance(
    shift_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("schedules", "read")),
):
    shift = await _load_shift(db, shift_id)
    days = shift_to_day_schedules(shift, await _day_rows(db, shift_id))
    return _compliance_report(days, await get_week_start(db))


@router.post("/shifts/compliance/preview")
async def preview_compliance(
    payload: CompliancePreviewIn,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("schedules", "read")),
):
    """Valida un horario mientras se captura (sin guardar)."""
    days = _to_day_schedules(payload.dias)
    return _compliance_report(days, await get_week_start(db))


# ------------------------------------------------------------------ alertas de asignaciones
@router.get("/labor/assignments-compliance")
async def assignments_compliance(
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("schedules", "read")),
):
    """
    Para cada asignación de turno vigente o futura de un trabajador activo, indica si (y desde qué
    semana) su horario rebasará el tope legal. Sirve para cambiar horarios ANTES de cada 1 de enero.
    """
    today = date.today()
    week_start_dow = await get_week_start(db)
    res = await db.execute(
        select(UserShift, Shift, BiometricUser)
        .join(Shift, Shift.id == UserShift.shift_id)
        .join(BiometricUser, BiometricUser.id == UserShift.biometric_user_id)
        .where(BiometricUser.is_active.is_(True), (UserShift.end_date.is_(None) | (UserShift.end_date >= today)))
    )
    rows = res.all()
    cache: Dict[uuid.UUID, List[ll.DaySchedule]] = {}
    out = []
    for us, shift, user in rows:
        if shift.id not in cache:
            cache[shift.id] = shift_to_day_schedules(shift, await _day_rows(db, shift.id))
        days = cache[shift.id]
        desde = max(us.start_date, today)
        fail = _first_failing_week(days, desde, us.end_date, week_start_dow)
        out.append({
            "pin": user.pin,
            "numero_trabajador": user.numero_trabajador,
            "nombre": user.nombres and f"{user.nombres} {user.apellido_paterno or ''}".strip() or user.name,
            "turno_id": str(shift.id),
            "turno": shift.nombre,
            "asignado_desde": us.start_date.isoformat(),
            "asignado_hasta": us.end_date.isoformat() if us.end_date else None,
            "efectivo_semanal_minutos": ll.schedule_effective_minutes(days),
            "incumple_desde": fail,
        })
    out.sort(key=lambda r: (r["incumple_desde"] is None, (r["incumple_desde"] or {}).get("semana_inicio", ""), r["pin"]))
    return {"dia_inicio_semana": week_start_dow, "asignaciones": out,
            "con_incumplimiento": sum(1 for r in out if r["incumple_desde"])}


# ------------------------------------------------------------------ topes y parámetros
@router.get("/labor/limits")
async def labor_limits(
    fecha: Optional[date] = Query(None),
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("schedules", "read")),
):
    week_start_dow = await get_week_start(db)
    f = fecha or date.today()
    return {
        "dia_inicio_semana": week_start_dow,
        "semana": ll.limits_for_week(ll.week_start_for(f, week_start_dow)).as_dict(),
        "calendario": [
            {
                "anio": y,
                "jornada_ordinaria_max_horas": ll.minutes_to_hours(ll.weekly_ordinary_limit_minutes(date(y, 7, 1))),
                "extra_dobles_max_horas": ll.minutes_to_hours(ll.weekly_overtime_double_limit_minutes(date(y, 7, 1))),
                "semana_del_1_de_enero": ll.limits_for_week(ll.first_week_start_of_year(y, week_start_dow)).as_dict(),
            }
            for y in YEARS
        ],
        "fundamento": "LFT arts. 59, 61, 66, 68, 69, 71 y 132 fr. XXXIV; Decreto DOF 01-05-2026, transitorios 2º y 4º.",
    }


@router.get("/settings/payroll-week-start")
async def get_payroll_week_start(
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    return {"dia_inicio_semana": await get_week_start(db)}


@router.put("/settings/payroll-week-start")
async def put_payroll_week_start(
    payload: WeekStartIn,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "update")),
):
    await set_setting(db, "payroll_week_start", payload.dia_inicio_semana, current_user.full_name or current_user.username)
    await db.commit()
    return {"dia_inicio_semana": payload.dia_inicio_semana}


# ------------------------------------------------------------------ reporte semanal real
@router.get("/labor/weekly-report")
async def weekly_report(
    fecha: date = Query(..., description="Cualquier fecha de la semana a consultar"),
    pin: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    """
    Jornada REAL de la semana por trabajador contra los topes legales: minutos programados,
    laborados, extra autorizada (dobles/triples), tiempo excedente NO autorizado y alertas.
    """
    week_start_dow = await get_week_start(db)
    ws = ll.week_start_for(fecha, week_start_dow)
    lim = ll.limits_for_week(ws)
    stmt = select(AttendanceSummary).where(AttendanceSummary.fecha >= ws, AttendanceSummary.fecha <= lim.week_end)
    if pin:
        stmt = stmt.where(AttendanceSummary.employee_pin == pin)
    sums = (await db.execute(stmt.order_by(AttendanceSummary.employee_pin, AttendanceSummary.fecha))).scalars().all()

    by_pin: Dict[str, List[AttendanceSummary]] = {}
    for s in sums:
        by_pin.setdefault(s.employee_pin, []).append(s)

    empleados = []
    for p, rows in by_pin.items():
        programado = sum(r.minutos_programados or 0 for r in rows)
        laborado = sum((r.laborado_segundos or 0) // 60 for r in rows)
        dobles = sum(r.minutos_extra_dobles or 0 for r in rows)
        triples = sum(r.minutos_extra_triples or 0 for r in rows)
        autorizado = sum(r.minutos_extra_autorizados or 0 for r in rows)
        excedente = sum(
            max(0, (r.laborado_segundos or 0) // 60 - (r.minutos_programados or 0) - (r.minutos_extra_autorizados or 0))
            for r in rows if (r.minutos_programados or 0) > 0
        )
        alertas = [a for r in rows for a in (r.alertas_legales or [])]
        if programado > lim.ordinary_minutes:
            alertas.append(f"Jornada programada de {programado} min supera el tope semanal de {lim.ordinary_minutes} min.")
        empleados.append({
            "pin": p,
            "programado_minutos": programado,
            "laborado_minutos": laborado,
            "extra_autorizada_minutos": autorizado,
            "extra_dobles_minutos": dobles,
            "extra_triples_minutos": triples,
            "excedente_no_autorizado_minutos": excedente,
            "alertas": alertas,
        })
    return {"limites": lim.as_dict(), "empleados": empleados}
