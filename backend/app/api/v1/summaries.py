from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.device import Device, DeviceStatus
from app.models.attendance import AttendanceLog
from app.models.shift import Shift
from app.models.summary import AttendanceSummary
from app.models.user import BiometricUser
from app.models.fingerprint import Fingerprint
from app.schemas.auth import UserProfile
from app.schemas.summary import AttendanceSummaryResponse, SummaryRecalculateRequest

router = APIRouter(prefix="/reports", tags=["Reportes y Consolidaciones"])


@router.get("/summaries", response_model=dict)
async def list_summaries(
    fecha_inicio: Optional[date] = Query(None),
    fecha_fin: Optional[date] = Query(None),
    pin: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Consulta consolidada de retardos, faltas, incidencias y minutos trabajados por empleado y fecha."""
    offset = (page - 1) * limit
    stmt = (
        select(AttendanceSummary, BiometricUser, Shift.nombre)
        .outerjoin(BiometricUser, BiometricUser.id == AttendanceSummary.biometric_user_id)
        .outerjoin(Shift, Shift.id == AttendanceSummary.shift_id)
        .order_by(AttendanceSummary.fecha.desc(), AttendanceSummary.employee_pin.asc())
        .offset(offset)
        .limit(limit)
    )
    count_stmt = select(func.count(AttendanceSummary.id))

    if fecha_inicio:
        stmt = stmt.where(AttendanceSummary.fecha >= fecha_inicio)
        count_stmt = count_stmt.where(AttendanceSummary.fecha >= fecha_inicio)
    if fecha_fin:
        stmt = stmt.where(AttendanceSummary.fecha <= fecha_fin)
        count_stmt = count_stmt.where(AttendanceSummary.fecha <= fecha_fin)
    if pin:
        stmt = stmt.where(AttendanceSummary.employee_pin == pin)
        count_stmt = count_stmt.where(AttendanceSummary.employee_pin == pin)
    if status_filter:
        stmt = stmt.where(AttendanceSummary.status == status_filter)
        count_stmt = count_stmt.where(AttendanceSummary.status == status_filter)

    total_res = await db.execute(count_stmt)
    total = total_res.scalar() or 0

    rows_res = await db.execute(stmt)
    rows = rows_res.all()

    items = []
    for summary, user, shift_name in rows:
        emp_name = None
        if user:
            emp_name = user.nombre_completo
        emp_name = emp_name or f"PIN {summary.employee_pin}"

        items.append(
            {
                "id": str(summary.id),
                "fecha": summary.fecha.isoformat() if summary.fecha else None,
                "employee_pin": summary.employee_pin,
                "employee_name": emp_name,
                "shift_name": shift_name or "Turno General",
                "entrada": summary.entrada.isoformat() if summary.entrada else None,
                "salida": summary.salida.isoformat() if summary.salida else None,
                "minutos_programados": int(summary.minutos_programados or 0),
                "minutos_laborados": int(summary.minutos_laborados or 0),
                "minutos_comida": int(summary.minutos_comida or 0),
                "minutos_salida_anticipada": int(summary.minutos_salida_anticipada or 0),
                "minutos_no_laborados": int(summary.minutos_no_laborados or 0),
                "minutos_extra_autorizados": int(summary.minutos_extra_autorizados or 0),
                "minutos_extra_dobles": int(summary.minutos_extra_dobles or 0),
                "minutos_extra_triples": int(summary.minutos_extra_triples or 0),
                "es_festivo": bool(summary.es_festivo),
                "salida_automatica_aplicada": bool(summary.salida_automatica_aplicada),
                "retardo_minutos": int(summary.retardo_minutos or 0),
                "status": summary.status,
                "incident_id": str(summary.incident_id) if summary.incident_id else None,
                "tipo_incidencia": summary.tipo_incidencia,
                "numero_incapacidad_imss": summary.numero_incapacidad_imss,
                "con_goce_sueldo": summary.con_goce_sueldo,
                "notes": summary.notes,
                "calculated_at": summary.calculated_at.isoformat() if summary.calculated_at else None,
            }
        )

    return {"total": total, "page": page, "limit": limit, "items": items}


@router.get("/metrics", response_model=dict)
async def get_dashboard_metrics(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Retorna métricas ejecutivas en vivo calculadas directamente de la base de datos."""
    total_devices = (await db.scalar(select(func.count(Device.id)))) or 0
    active_devices = (
        await db.scalar(select(func.count(Device.id)).where(Device.status == DeviceStatus.ONLINE))
    ) or 0

    # Empleados registrados
    users_count = (await db.scalar(select(func.count(BiometricUser.id)))) or 0
    if users_count == 0:
        users_count = (await db.scalar(select(func.sum(Device.user_count)))) or 0

    from zoneinfo import ZoneInfo
    from app.core.config import settings

    try:
        local_tz = ZoneInfo(settings.ADMS_DEFAULT_TIMEZONE)
    except Exception:
        local_tz = ZoneInfo("America/Mexico_City")

    now_local = datetime.now(local_tz)
    today_local = now_local.date()
    today_start_utc = datetime.combine(today_local, datetime.min.time(), tzinfo=local_tz).astimezone(timezone.utc)
    today_end_utc = datetime.combine(today_local, datetime.max.time(), tzinfo=local_tz).astimezone(timezone.utc)

    # Checadas del día de hoy en tiempo real
    punches_stmt = (
        select(AttendanceLog.punch_time)
        .where(
            AttendanceLog.punch_time >= today_start_utc,
            AttendanceLog.punch_time <= today_end_utc,
        )
    )
    punch_times = (await db.execute(punches_stmt)).scalars().all()
    total_punches_today = len(punch_times)

    # Distribución horaria real (06:00 a 20:00)
    hourly_map = {h: 0 for h in range(6, 21)}
    for pt in punch_times:
        pt_local = pt.astimezone(local_tz)
        h = pt_local.hour
        if h in hourly_map:
            hourly_map[h] += 1

    peak_h = max(hourly_map.items(), key=lambda x: x[1]) if hourly_map else (8, 0)
    peak_hour_str = f"{peak_h[0]:02d}:00" if peak_h[1] > 0 else "08:00"

    hourly_punches = [
        {"hour": f"{h:02d}:00", "count": hourly_map[h], "onTime": hourly_map[h], "late": 0}
        for h in range(6, 21)
    ]

    # Resúmenes del día de hoy
    summaries_today = await db.execute(
        select(AttendanceSummary).where(AttendanceSummary.fecha == today_local)
    )
    all_summaries = summaries_today.scalars().all()
    on_time_today = sum(1 for s in all_summaries if getattr(s.status, "value", s.status) == "normal")
    # Todo día con retardo fuera de tolerancia (el retardo mayor queda con estado "incidencia").
    late_today = sum(1 for s in all_summaries if int(s.retardo_minutos or 0) > 0)
    absences_today = sum(1 for s in all_summaries if getattr(s.status, "value", s.status) == "falta")
    incidents_today = sum(1 for s in all_summaries if getattr(s.status, "value", s.status) == "incidencia")
    total_evaluated = len(all_summaries)

    punctuality_rate = (
        round(((total_evaluated - late_today - absences_today) / total_evaluated) * 100, 1)
        if total_evaluated > 0
        else 100.0
    )

    total_minutes_worked = sum(int(s.minutos_laborados or 0) for s in all_summaries)
    total_overtime_minutes = sum(int(s.minutos_extra_autorizados or 0) for s in all_summaries)
    total_late_minutes = sum(int(s.retardo_minutos or 0) for s in all_summaries)

    # Tendencia semanal de los últimos 7 días
    weekly_trend = []
    days_map = {0: "Lun", 1: "Mar", 2: "Mié", 3: "Jue", 4: "Vie", 5: "Sáb", 6: "Dom"}
    seven_days_ago = today_local - timedelta(days=6)

    stmt_week = (
        select(AttendanceSummary)
        .where(AttendanceSummary.fecha >= seven_days_ago, AttendanceSummary.fecha <= today_local)
    )
    week_summaries = (await db.execute(stmt_week)).scalars().all()

    seven_days_start_utc = datetime.combine(seven_days_ago, datetime.min.time(), tzinfo=local_tz).astimezone(timezone.utc)
    stmt_week_punches = (
        select(AttendanceLog.punch_time)
        .where(AttendanceLog.punch_time >= seven_days_start_utc, AttendanceLog.punch_time <= today_end_utc)
    )
    week_punch_times = (await db.execute(stmt_week_punches)).scalars().all()

    for i in range(7):
        target_date = seven_days_ago + timedelta(days=i)
        day_label = f"{days_map[target_date.weekday()]} {target_date.day}"
        d_start = datetime.combine(target_date, datetime.min.time(), tzinfo=local_tz).astimezone(timezone.utc)
        d_end = datetime.combine(target_date, datetime.max.time(), tzinfo=local_tz).astimezone(timezone.utc)
        day_p_cnt = sum(1 for pt in week_punch_times if d_start <= pt <= d_end)

        day_sums = [s for s in week_summaries if s.fecha == target_date]
        d_eval = len(day_sums)
        d_late = sum(1 for s in day_sums if getattr(s.status, "value", s.status) == "retardo")
        d_abs = sum(1 for s in day_sums if getattr(s.status, "value", s.status) == "falta")
        d_norm = sum(1 for s in day_sums if getattr(s.status, "value", s.status) == "normal")
        d_inc = sum(1 for s in day_sums if getattr(s.status, "value", s.status) == "incidencia")
        d_rate = round(((d_eval - d_late - d_abs) / d_eval) * 100, 1) if d_eval > 0 else 100.0

        weekly_trend.append({
            "date": target_date.strftime("%Y-%m-%d"),
            "day": day_label,
            "punches": day_p_cnt,
            "punctualityRate": d_rate,
            "onTime": d_norm,
            "late": d_late,
            "absences": d_abs,
            "incidents": d_inc,
            "evaluated": d_eval,
        })

    # Salud Biométrica SilkID
    total_fps = (await db.scalar(select(func.count(Fingerprint.id)))) or 0
    users_with_fps = (await db.scalar(select(func.count(func.distinct(Fingerprint.biometric_user_id))))) or 0
    users_without_fps = max(0, users_count - users_with_fps)
    biometric_coverage = round((users_with_fps / users_count) * 100, 1) if users_count > 0 else 0.0

    # Desglose de Asistencia para Gráfica de Dona / Segmentos
    total_status = on_time_today + late_today + absences_today + incidents_today
    if total_status == 0:
        attendance_breakdown = [
            {"name": "A Tiempo", "count": total_punches_today, "color": "#10b981", "percentage": 100.0 if total_punches_today > 0 else 0.0},
            {"name": "Con Retardo", "count": late_today, "color": "#f59e0b", "percentage": 0.0},
            {"name": "Ausencias", "count": absences_today, "color": "#ef4444", "percentage": 0.0},
            {"name": "Incidencias", "count": incidents_today, "color": "#6366f1", "percentage": 0.0},
        ]
    else:
        attendance_breakdown = [
            {"name": "A Tiempo", "count": on_time_today, "color": "#10b981", "percentage": round((on_time_today / total_status) * 100, 1)},
            {"name": "Con Retardo", "count": late_today, "color": "#f59e0b", "percentage": round((late_today / total_status) * 100, 1)},
            {"name": "Ausencias", "count": absences_today, "color": "#ef4444", "percentage": round((absences_today / total_status) * 100, 1)},
            {"name": "Incidencias", "count": incidents_today, "color": "#6366f1", "percentage": round((incidents_today / total_status) * 100, 1)},
        ]

    return {
        "totalPunchesToday": total_punches_today,
        "punctualityRate": punctuality_rate,
        "latePunchesToday": late_today,
        "absencesToday": absences_today,
        "onTimeToday": on_time_today,
        "incidentsToday": incidents_today,
        "totalMinutesWorkedToday": total_minutes_worked,
        "totalOvertimeMinutesToday": total_overtime_minutes,
        "totalLateMinutesToday": total_late_minutes,
        "activeDevicesCount": active_devices,
        "totalDevicesCount": total_devices,
        "activeEmployeesCount": users_count,
        "peakHour": peak_hour_str,
        "hourlyPunches": hourly_punches,
        "weeklyTrend": weekly_trend,
        "attendanceBreakdown": attendance_breakdown,
        "biometricHealth": {
            "totalUsers": users_count,
            "usersWithFp": users_with_fps,
            "usersWithoutFp": users_without_fps,
            "totalFingerprints": total_fps,
            "coverageRate": biometric_coverage,
        },
    }


@router.post("/recalculate", status_code=status.HTTP_200_OK)
async def trigger_recalculation(
    payload: SummaryRecalculateRequest,
    current_user: UserProfile = Depends(get_current_user),
):
    """Calcula resúmenes de asistencia para todo el rango de fechas seleccionado."""
    from datetime import timedelta
    from app.workers.tasks.summary_calculator import calculate_daily_summary_async

    curr = payload.fecha_inicio
    count_days = 0
    pin = payload.employee_pins[0] if (payload.employee_pins and len(payload.employee_pins) > 0) else None

    # Procesar cada día en el rango solicitado (máximo 90 días por petición)
    while curr <= payload.fecha_fin and count_days < 90:
        await calculate_daily_summary_async(target_date=curr, employee_pin=pin)
        curr += timedelta(days=1)
        count_days += 1

    return {
        "success": True,
        "message": f"Se recalcularon exitosamente las asistencias del {payload.fecha_inicio} al {payload.fecha_fin} ({count_days} días evaluados).",
        "days_calculated": count_days,
        "range": f"{payload.fecha_inicio} al {payload.fecha_fin}",
    }
