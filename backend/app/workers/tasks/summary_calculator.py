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
from app.services.attendance_calculation import AttendanceCalculationEngine, sanitize_consecutive_punches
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
            raw_punches = res_logs.scalars().all()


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

            # Autorización de horas extras aprobadas y desglose mixto (AUD-004)
            stmt_ot_app = select(OvertimeAuthorization).where(
                OvertimeAuthorization.biometric_user_id == user.id,
                OvertimeAuthorization.fecha == target_date,
                OvertimeAuthorization.status == "aprobado",
            )
            res_ot_app = await db.execute(stmt_ot_app)
            approved_ot = res_ot_app.scalar_one_or_none()
            if approved_ot and approved_ot.horas_autorizadas and approved_ot.horas_autorizadas > Decimal("0.00"):
                horas_extra = approved_ot.horas_autorizadas

                # Acumulado previo de horas dobles en la semana
                monday = target_date - timedelta(days=target_date.weekday())
                stmt_prev_sum = select(AttendanceSummary).where(
                    AttendanceSummary.biometric_user_id == user.id,
                    AttendanceSummary.fecha >= monday,
                    AttendanceSummary.fecha < target_date,
                )
                res_prev_sum = await db.execute(stmt_prev_sum)
                prev_sums = res_prev_sum.scalars().all() if hasattr(res_prev_sum, "scalars") else []
                accum_doubles = sum((s.horas_extra_dobles or Decimal("0.00")) for s in prev_sums)

                if accum_doubles == Decimal("0.00"):
                    stmt_prev_ot = select(OvertimeAuthorization).where(
                        OvertimeAuthorization.biometric_user_id == user.id,
                        OvertimeAuthorization.fecha >= monday,
                        OvertimeAuthorization.fecha < target_date,
                        OvertimeAuthorization.status == "aprobado",
                    )
                    res_prev_ot = await db.execute(stmt_prev_ot)
                    prev_ots = res_prev_ot.scalars().all() if hasattr(res_prev_ot, "scalars") else []
                    daily_cap_ref = getattr(settings, "OVERTIME_MAX_DAILY_DOUBLES", Decimal("3.00"))
                    accum_doubles = sum(min(Decimal(str(o.horas_autorizadas)), daily_cap_ref) for o in prev_ots if o.tipo != "triple")

                daily_cap = getattr(settings, "OVERTIME_MAX_DAILY_DOUBLES", Decimal("3.00"))
                weekly_cap = getattr(settings, "OVERTIME_MAX_WEEKLY_DOUBLES", Decimal("9.00"))

                horas_extra_dobles, horas_extra_triples = AttendanceCalculationEngine.calculate_overtime_split(
                    horas_autorizadas=horas_extra,
                    tipo=approved_ot.tipo,
                    accumulated_weekly_doubles=accum_doubles,
                    max_daily_doubles=daily_cap,
                    max_weekly_doubles=weekly_cap,
                )

                ot_note = f"Tiempo extra autorizado: {horas_extra}h (dobles: {horas_extra_dobles}h, triples: {horas_extra_triples}h)"
                notes = f"{notes} | {ot_note}" if notes else ot_note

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
                    minutos_no_laborados=calc_res.minutos_no_laborados,
                    dias_pagaderos=calc_res.dias_pagaderos,
                    status=calc_res.status,
                    incident_id=active_incident.id if active_incident else None,
                    tipo_incidencia=calc_res.tipo_incidencia,
                    numero_incapacidad_imss=calc_res.numero_incapacidad_imss,
                    con_goce_sueldo=calc_res.con_goce_sueldo,
                    notes=notes,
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
                        "minutos_no_laborados": calc_res.minutos_no_laborados,
                        "dias_pagaderos": calc_res.dias_pagaderos,
                        "status": calc_res.status,
                        "incident_id": active_incident.id if active_incident else None,
                        "tipo_incidencia": calc_res.tipo_incidencia,
                        "numero_incapacidad_imss": calc_res.numero_incapacidad_imss,
                        "con_goce_sueldo": calc_res.con_goce_sueldo,
                        "notes": notes,
                        "calculated_at": datetime.now(timezone.utc),
                    },
                )
            )
            await db.execute(stmt_upsert)

        await db.commit()
        logger.info(f"Resúmenes consolidados para fecha={target_date}.")


@celery_app.task(name="calculate_daily_summary_task")
def calculate_daily_summary_task(fecha_iso: Optional[str] = None) -> str:
    """Tarea Celery periódica ejecutada para cerrar la jornada."""
    target = date.fromisoformat(fecha_iso) if fecha_iso else date.today()
    asyncio.run(calculate_daily_summary_async(target))
    return f"Calculated summary for {target}"
