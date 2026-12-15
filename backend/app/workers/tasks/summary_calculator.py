import asyncio
import logging
import uuid
import zoneinfo
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.database import AsyncWorkerSessionLocal
from app.models.attendance import AttendanceLog
from app.models.break_override import BreakScheduleOverride
from app.models.holiday import Holiday
from app.models.incident import EmployeeIncident
from app.models.overtime import OvertimeAuthorization
from app.models.shift import Shift, UserShift
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.models.time_replacement import TimeReplacementPermit
from app.models.payroll_period import PayrollPeriod
from app.models.adjustment import AttendanceAdjustment
from app.services.attendance_calculation import AttendanceCalculationEngine, sanitize_consecutive_punches
from app.models.shift_day_schedule import ShiftDaySchedule
from app.services.schedule_resolver import resolve_shift_for_day, scheduled_effective_minutes
from app.services.period_lock import locked_period_for
from app.services.app_settings import get_week_start
from app.core import labor_law
from app.core.config import settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def calculate_daily_summary_async(target_date: date, employee_pin: Optional[str] = None) -> None:
    """
    Calcula de forma determinista y consolida la asistencia del día aplicando:
    1. Catálogo de días festivos oficiales y días no laborables de la empresa.
    2. Tolerancias de turno, horario de comida y deducción de descansos configurados.
    3. Salida automática según turno cuando el trabajador omite checar la salida.
    4. Detección automática de tiempo extraordinario posterior a la salida para evaluación de RRHH.
    5. Incorporación de horas extras autorizadas (dobles y triples).
    """
    async with AsyncWorkerSessionLocal() as db:
        mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")

        # 0. Candado de periodo: fechas de periodos cerrados no se recalculan (el snapshot ya se envió).
        locked = await locked_period_for(db, target_date)
        if locked is not None:
            logger.info(
                f"Recalculo omitido para {target_date}: pertenece al periodo '{locked.nombre}' ({locked.status})."
            )
            return
        week_start_dow = await get_week_start(db)

        # 1. Verificar si target_date es día festivo o día inhábil registrado
        stmt_holiday = select(Holiday).where(Holiday.fecha == target_date)
        res_holiday = await db.execute(stmt_holiday)
        holiday = res_holiday.scalar_one_or_none()

        # 2. Obtener colaboradores activos
        stmt_users = select(BiometricUser).where(BiometricUser.is_active.is_(True))
        if employee_pin:
            stmt_users = stmt_users.where(BiometricUser.pin == employee_pin)

        res_users = await db.execute(stmt_users)
        users = res_users.scalars().all()

        for user in users:
            # Buscar turno asignado vigente para target_date
            stmt_shift = (
                select(Shift)
                .join(UserShift, UserShift.shift_id == Shift.id)
                .where(
                    UserShift.biometric_user_id == user.id,
                    UserShift.start_date <= target_date,
                    (UserShift.end_date.is_(None) | (UserShift.end_date >= target_date)),
                )
                .limit(1)
            )
            res_shift = await db.execute(stmt_shift)
            shift = res_shift.scalar_one_or_none()

            # Si el usuario no tiene turno asignado individualmente, usar el turno activo de la empresa
            if not shift:
                stmt_def_shift = (
                    select(Shift)
                    .where(Shift.is_active.is_(True))
                    .order_by(Shift.created_at.asc())
                    .limit(1)
                )
                res_def = await db.execute(stmt_def_shift)
                shift = res_def.scalar_one_or_none()

            # Resolver el horario específico del día (horarios por día de la semana)
            day_rows = []
            if shift is not None:
                res_days = await db.execute(select(ShiftDaySchedule).where(ShiftDaySchedule.shift_id == shift.id))
                day_rows = res_days.scalars().all()
            shift_model = shift
            shift = resolve_shift_for_day(shift_model, day_rows, target_date.isoweekday())

            # Obtener checadas del día (en zona horaria de México)
            # Para turnos regulares: [00:00:00, 23:59:59] de target_date
            # Para turnos nocturnos con cruce de medianoche (AUD-002):
            # Se asigna toda la jornada al Día 1 y se busca la salida al día siguiente
            if shift and shift.hora_salida <= shift.hora_entrada:
                shift_in_dt = datetime.combine(target_date, shift.hora_entrada).replace(tzinfo=mx_tz)
                start_dt = shift_in_dt - timedelta(hours=4)
                shift_out_dt = datetime.combine(target_date + timedelta(days=1), shift.hora_salida).replace(tzinfo=mx_tz)
                end_dt = shift_out_dt + timedelta(hours=4)
            else:
                start_dt = datetime.combine(target_date, datetime.min.time()).replace(tzinfo=mx_tz)
                end_dt = datetime.combine(target_date, datetime.max.time()).replace(tzinfo=mx_tz)

            stmt_logs = (
                select(AttendanceLog)
                .where(
                    AttendanceLog.pin == user.pin,
                    AttendanceLog.punch_time >= start_dt,
                    AttendanceLog.punch_time <= end_dt,
                )
                .order_by(AttendanceLog.punch_time.asc())
            )
            res_logs = await db.execute(stmt_logs)
            raw_punches = list(res_logs.scalars().all())

            # Ajustes aprobados: la checada original NUNCA se modifica; la corrección se aplica aquí.
            raw_punches = await apply_approved_adjustments(db, user.pin, raw_punches, start_dt, end_dt)


            # Buscar si existe incidencia oficial registrada y aprobada que cubra target_date
            stmt_incident = (
                select(EmployeeIncident)
                .where(
                    EmployeeIncident.biometric_user_id == user.id,
                    EmployeeIncident.fecha_inicio <= target_date,
                    EmployeeIncident.fecha_fin >= target_date,
                    EmployeeIncident.status == "aprobado",
                )
                .order_by(EmployeeIncident.created_at.desc())
                .limit(1)
            )
            res_incident = await db.execute(stmt_incident)
            active_incident = res_incident.scalar_one_or_none()

            # Buscar excepciones de horario autorizadas (comida o picnic) para este colaborador o su turno
            stmt_overrides = select(BreakScheduleOverride).where(
                BreakScheduleOverride.fecha == target_date,
                BreakScheduleOverride.status == "aprobado",
                or_(
                    BreakScheduleOverride.biometric_user_id == user.id,
                    and_(
                        BreakScheduleOverride.biometric_user_id.is_(None),
                        BreakScheduleOverride.shift_id == (shift.id if shift else None),
                    ),
                ),
            )
            res_overrides = await db.execute(stmt_overrides)
            overrides = res_overrides.scalars().all()

            # Buscar permisos de reposición de tiempo autorizados
            stmt_permits = select(TimeReplacementPermit).where(
                TimeReplacementPermit.biometric_user_id == user.id,
                TimeReplacementPermit.fecha_incidencia == target_date,
                TimeReplacementPermit.status == "aprobado",
            )
            res_permits = await db.execute(stmt_permits)
            permits = res_permits.scalars().all() if hasattr(res_permits, "scalars") else []

            # Umbral de debounce configurable (AUD-001)
            debounce_sec = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)

            # Invocar el motor de cálculo determinista unificado (AUD-001, AUD-003, AUD-008)
            calc_res = AttendanceCalculationEngine.calculate_day(
                target_date=target_date,
                employee_pin=user.pin,
                shift=shift,
                raw_punches=raw_punches,
                incident=active_incident,
                holiday=holiday,
                overrides=overrides,
                debounce_seconds=debounce_sec,
                replacement_permits=permits,
            )

            horas_extra = calc_res.horas_extra
            horas_extra_dobles = calc_res.horas_extra_dobles
            horas_extra_triples = calc_res.horas_extra_triples
            notes = calc_res.notes

            # Detección de posible tiempo extra: checada manual posterior a fin de turno + tolerancia
            if shift and calc_res.salida:
                cruza_medianoche = bool(shift.hora_salida <= shift.hora_entrada)
                fecha_salida_prog = target_date + timedelta(days=1) if cruza_medianoche else target_date
                shift_salida_dt = datetime.combine(fecha_salida_prog, shift.hora_salida).replace(tzinfo=mx_tz)
                salida_dt = calc_res.salida.astimezone(mx_tz) if calc_res.salida.tzinfo else calc_res.salida.replace(tzinfo=mx_tz)
                if salida_dt > shift_salida_dt + timedelta(minutes=shift.tolerancia_minutos):
                    extra_sec = (salida_dt - shift_salida_dt).total_seconds()
                    extra_hours = round(extra_sec / 3600.0, 2)
                    if extra_hours >= 0.25:  # Mínimo 15 minutos de prolongación
                        stmt_ot = select(OvertimeAuthorization).where(
                            OvertimeAuthorization.biometric_user_id == user.id,
                            OvertimeAuthorization.fecha == target_date,
                        )
                        res_ot = await db.execute(stmt_ot)
                        existing_ot = res_ot.scalar_one_or_none()
                        if not existing_ot:
                            new_ot = OvertimeAuthorization(
                                id=uuid.uuid4(),
                                biometric_user_id=user.id,
                                fecha=target_date,
                                horas_detectadas=Decimal(str(extra_hours)),
                                horas_autorizadas=Decimal("0.00"),
                                tipo="doble",
                                status="pendiente",
                                motivo="Tiempo extra detectado automáticamente por checada de salida",
                            )
                            db.add(new_ot)
                            await db.flush()
                        elif existing_ot.status == "pendiente":
                            existing_ot.horas_detectadas = Decimal(str(extra_hours))

            # Tiempo extra AUTORIZADO del día. La clasificación dobles/triples se hace para la
            # semana completa en recalculate_week_overtime() (Art. 66/68 reformados).
            stmt_ot_app = select(OvertimeAuthorization).where(
                OvertimeAuthorization.biometric_user_id == user.id,
                OvertimeAuthorization.fecha == target_date,
                OvertimeAuthorization.status == "aprobado",
            )
            res_ot_app = await db.execute(stmt_ot_app)
            approved_ot = res_ot_app.scalar_one_or_none()
            minutos_extra_aut = 0
            if approved_ot and approved_ot.horas_autorizadas and approved_ot.horas_autorizadas > Decimal("0.00"):
                horas_extra = approved_ot.horas_autorizadas
                minutos_extra_aut = labor_law.hours_to_minutes(approved_ot.horas_autorizadas)
            minutos_programados = scheduled_effective_minutes(shift, target_date.isoweekday()) if not holiday else 0
            # En una falta se pierde la jornada efectiva programada (sin comida descontable), no el lapso entrada-salida.
            minutos_no_lab = (minutos_programados if calc_res.status == SummaryStatus.FALTA and minutos_programados
                              else calc_res.minutos_no_laborados)

            # Upsert en attendance_summaries con snapshots exactos y días pagaderos
            stmt_upsert = (
                insert(AttendanceSummary)
                .values(
                    id=uuid.uuid4(),
                    fecha=target_date,
                    employee_pin=user.pin,
                    biometric_user_id=user.id,
                    shift_id=shift.id if shift else None,
                    entrada=calc_res.entrada,
                    salida=calc_res.salida,
                    horas_trabajadas=calc_res.horas_trabajadas,
                    horas_comida=calc_res.horas_comida,
                    horas_extra=horas_extra,
                    horas_extra_dobles=horas_extra_dobles,
                    horas_extra_triples=horas_extra_triples,
                    es_festivo=holiday is not None,
                    salida_automatica_aplicada=calc_res.salida_automatica_aplicada,
                    retardo_minutos=calc_res.retardo_minutos,
                    retardo_segundos=calc_res.retardo_segundos,
                    salida_anticipada_segundos=calc_res.salida_anticipada_segundos,
                    laborado_segundos=calc_res.laborado_segundos,
                    comida_segundos=calc_res.comida_segundos,
                    duracion_turno_segundos=calc_res.duracion_turno_segundos,
                    minutos_no_laborados=minutos_no_lab,
                    dias_pagaderos=calc_res.dias_pagaderos,
                    status=calc_res.status,
                    incident_id=active_incident.id if active_incident else None,
                    tipo_incidencia=calc_res.tipo_incidencia,
                    numero_incapacidad_imss=calc_res.numero_incapacidad_imss,
                    con_goce_sueldo=calc_res.con_goce_sueldo,
                    notes=notes,
                    minutos_retardo_descontados=calc_res.minutos_retardo_descontados,
                    minutos_salida_anticipada=calc_res.minutos_salida_anticipada,
                    minutos_extra_autorizados=minutos_extra_aut,
                    minutos_programados=minutos_programados,
                    calculated_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_update(
                    index_elements=["fecha", "employee_pin"],
                    set_={
                        "shift_id": shift.id if shift else None,
                        "entrada": calc_res.entrada,
                        "salida": calc_res.salida,
                        "horas_trabajadas": calc_res.horas_trabajadas,
                        "horas_comida": calc_res.horas_comida,
                        "horas_extra": horas_extra,
                        "horas_extra_dobles": horas_extra_dobles,
                        "horas_extra_triples": horas_extra_triples,
                        "es_festivo": holiday is not None,
                        "salida_automatica_aplicada": calc_res.salida_automatica_aplicada,
                        "retardo_minutos": calc_res.retardo_minutos,
                        "retardo_segundos": calc_res.retardo_segundos,
                        "salida_anticipada_segundos": calc_res.salida_anticipada_segundos,
                        "laborado_segundos": calc_res.laborado_segundos,
                        "comida_segundos": calc_res.comida_segundos,
                        "duracion_turno_segundos": calc_res.duracion_turno_segundos,
                        "minutos_no_laborados": minutos_no_lab,
                        "dias_pagaderos": calc_res.dias_pagaderos,
                        "status": calc_res.status,
                        "incident_id": active_incident.id if active_incident else None,
                        "tipo_incidencia": calc_res.tipo_incidencia,
                        "numero_incapacidad_imss": calc_res.numero_incapacidad_imss,
                        "con_goce_sueldo": calc_res.con_goce_sueldo,
                        "notes": notes,
                        "minutos_retardo_descontados": calc_res.minutos_retardo_descontados,
                        "minutos_salida_anticipada": calc_res.minutos_salida_anticipada,
                        "minutos_extra_autorizados": minutos_extra_aut,
                        "minutos_programados": minutos_programados,
                        "calculated_at": datetime.now(timezone.utc),
                    },
                )
            )
            await db.execute(stmt_upsert)
            await recalculate_week_overtime(db, user, target_date, week_start_dow)

        await db.commit()
        logger.info(f"Resúmenes consolidados para fecha={target_date}.")


async def apply_approved_adjustments(db, pin: str, punches: list, start_dt: datetime, end_dt: datetime) -> list:
    """
    Aplica ajustes APROBADOS de tipo 'editar' y 'desactivar' sobre las checadas del día:
      - desactivar: la checada original se excluye del cálculo (sigue existiendo en el registro).
      - editar: la original se excluye y se usa una checada virtual con la hora/sentido aprobados.
    Los ajustes 'agregar' ya generan una checada manual encadenada al aprobarse.
    """
    ids = [p.id for p in punches if getattr(p, "id", None) is not None]
    conds = [and_(AttendanceAdjustment.fecha_hora_ajuste >= start_dt, AttendanceAdjustment.fecha_hora_ajuste <= end_dt)]
    if ids:
        conds.append(AttendanceAdjustment.attendance_log_id.in_(ids))
    res = await db.execute(
        select(AttendanceAdjustment).where(
            AttendanceAdjustment.pin == pin,
            AttendanceAdjustment.status == "aprobado",
            AttendanceAdjustment.tipo_ajuste.in_(("editar", "desactivar")),
            or_(*conds),
        )
    )
    adjustments = list(res.scalars().all())
    if not adjustments:
        return punches

    excluded = {a.attendance_log_id for a in adjustments if a.attendance_log_id is not None}
    result = [p for p in punches if getattr(p, "id", None) not in excluded]
    for a in adjustments:
        if a.tipo_ajuste != "editar":
            continue
        t = a.fecha_hora_ajuste
        t_cmp = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        if start_dt <= t_cmp <= end_dt:
            result.append(AttendanceLog(
                id=None, pin=pin, punch_time=t_cmp, status=a.sentido, verify_mode=0,
                raw_line=f"AJUSTE\t{a.id}", is_manual=True, manual_reason=a.motivo,
            ))
    result.sort(key=lambda p: p.punch_time)
    return result


async def recalculate_week_overtime(db, user: BiometricUser, any_date: date, week_start_dow: int) -> None:
    """
    Reclasifica en dobles/triples TODO el tiempo extra autorizado de la semana del trabajador que
    contiene `any_date`, con las reglas del Art. 66/68 vigentes para esa semana. Actualiza los
    resúmenes de la semana (excepto fechas de periodos cerrados) y registra alertas legales.
    """
    wk_start = labor_law.week_start_for(any_date, week_start_dow)
    wk_end = wk_start + timedelta(days=6)

    res_sums = await db.execute(
        select(AttendanceSummary).where(
            AttendanceSummary.employee_pin == user.pin,
            AttendanceSummary.fecha >= wk_start,
            AttendanceSummary.fecha <= wk_end,
        ).execution_options(populate_existing=True)
    )
    sums = {s.fecha: s for s in res_sums.scalars().all()}

    res_locked = await db.execute(
        select(PayrollPeriod).where(
            PayrollPeriod.fecha_inicio <= wk_end,
            PayrollPeriod.fecha_fin >= wk_start,
            PayrollPeriod.status != "abierto",
        )
    )
    locked_ranges = [(p.fecha_inicio, p.fecha_fin) for p in res_locked.scalars().all()]

    res_ots = await db.execute(
        select(OvertimeAuthorization).where(
            OvertimeAuthorization.biometric_user_id == user.id,
            OvertimeAuthorization.fecha >= wk_start,
            OvertimeAuthorization.fecha <= wk_end,
            OvertimeAuthorization.status == "aprobado",
        )
    )
    ots = res_ots.scalars().all()

    inputs = []
    for ot in ots:
        s = sums.get(ot.fecha)
        laborado_min = int((s.laborado_segundos or 0) // 60) if s else 0
        autorizados = labor_law.hours_to_minutes(ot.horas_autorizadas)
        inputs.append(labor_law.OvertimeDayInput(
            fecha=ot.fecha,
            minutos_autorizados=autorizados,
            forzar_triple=(ot.tipo == "triple"),
            # El tiempo laborado ya incluye el extra: la parte ordinaria es lo laborado menos lo autorizado.
            minutos_ordinarios_laborados=max(0, laborado_min - autorizados),
        ))
    split = labor_law.split_weekly_overtime(inputs, wk_start)

    for fecha, s in sums.items():
        if any(a <= fecha <= b for a, b in locked_ranges):
            continue
        r = split.dias.get(fecha)
        dob = r.minutos_dobles if r else 0
        tri = r.minutos_triples if r else 0
        alertas = list(r.alertas) if r else []
        # Las alertas semanales se anotan en el último día de la semana que tenga resumen
        if fecha == max(sums):
            alertas.extend(a for a in split.alertas if a not in alertas)
        s.minutos_extra_dobles = dob
        s.minutos_extra_triples = tri
        s.horas_extra_dobles = labor_law.minutes_to_hours(dob)
        s.horas_extra_triples = labor_law.minutes_to_hours(tri)
        s.alertas_legales = alertas
    await db.flush()


@celery_app.task(name="calculate_daily_summary_task")
def calculate_daily_summary_task(fecha_iso: Optional[str] = None) -> str:
    """Tarea Celery periódica ejecutada para cerrar la jornada."""
    target = date.fromisoformat(fecha_iso) if fecha_iso else date.today()
    asyncio.run(calculate_daily_summary_async(target))
    return f"Calculated summary for {target}"
