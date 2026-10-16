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
from app.core.config import settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def sanitize_consecutive_punches(
    punches: list[AttendanceLog],
    debounce_seconds: int = 60,
) -> list[AttendanceLog]:
    """
    AUD-001: Trata checadas consecutivas dentro de un umbral configurable (default 60s)
    como duplicadas/rebotes accidentales, conservando la primera checada.
    """
    if not punches:
        return []

    sorted_logs = sorted(punches, key=lambda p: p.punch_time)
    sanitized: list[AttendanceLog] = [sorted_logs[0]]

    for log in sorted_logs[1:]:
        prev_log = sanitized[-1]
        delta_sec = abs((log.punch_time - prev_log.punch_time).total_seconds())
        if delta_sec < debounce_seconds:
            logger.info(
                f"AUD-001: Rebote biométrico descartado para pin={log.pin} a las {log.punch_time} "
                f"({delta_sec:.1f}s tras checada previa a las {prev_log.punch_time})"
            )
            continue
        sanitized.append(log)

    return sanitized


async def calculate_daily_summary_async(target_date: date, employee_pin: Optional[str] = None) -> None:
    """
    Calcula de forma determinista y consolida la asistencia del día aplicando:
    1. Catálogo de días festivos oficiales LFT (Art. 74/75) y días no laborables de la empresa.
    2. Tolerancias de turno, horario de comida y deducción de descanso (Art. 63 LFT).
    3. Salida automática según turno cuando el trabajador omite checar la salida.
    4. Detección automática de tiempo extraordinario posterior a la salida para evaluación de RRHH.
    5. Incorporación de horas extras autorizadas (dobles y triples conforme al Art. 66, 67 y 68 LFT).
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

            # Obtener checadas del día (desde 00:00 hasta 23:59:59 en zona horaria de México)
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

            # AUD-001: Filtrar rebotes biométricos / checadas duplicadas dentro de umbral configurable
            debounce_sec = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)
            punches = sanitize_consecutive_punches(raw_punches, debounce_seconds=debounce_sec)

            entrada_punch = punches[0].punch_time if punches else None
            salida_punch = punches[-1].punch_time if len(punches) > 1 else None

            # Variables de cálculo
            status = SummaryStatus.NORMAL
            retardo_mins = 0
            horas_trabajadas = Decimal("0.00")
            horas_comida = Decimal("0.00")
            horas_extra = Decimal("0.00")
            horas_extra_dobles = Decimal("0.00")
            horas_extra_triples = Decimal("0.00")
            es_festivo = holiday is not None
            salida_automatica_aplicada = False
            notes = None
            incident_id = None
            tipo_incidencia = None
            numero_incapacidad_imss = None
            con_goce_sueldo = None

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

            override_comida = next((o for o in overrides if o.tipo == "comida"), None)
            override_picnic = next((o for o in overrides if o.tipo == "picnic"), None)

            weekday = target_date.isoweekday()  # 1=Lunes .. 7=Domingo

            # Minutos y horas de comida según turno o excepción extraordinaria autorizada
            if override_comida:
                minutos_c = override_comida.minutos_autorizados or 60
                horas_comida = Decimal(str(round(minutos_c / 60.0, 2)))
                c_str = f"Comida autorizada {override_comida.hora_inicio_autorizada.strftime('%H:%M')}-{override_comida.hora_fin_autorizada.strftime('%H:%M')} por {override_comida.autorizado_por}"
                notes = f"{notes} | {c_str}" if notes else c_str
            elif shift and shift.minutos_comida:
                horas_comida = Decimal(str(round(shift.minutos_comida / 60.0, 2)))

            # Minutos de descanso / picnic (informativo y descontable si el turno lo estipula)
            horas_picnic = Decimal("0.00")
            if override_picnic:
                p_str = f"Picnic autorizado {override_picnic.hora_inicio_autorizada.strftime('%H:%M')}-{override_picnic.hora_fin_autorizada.strftime('%H:%M')} por {override_picnic.autorizado_por}"
                notes = f"{notes} | {p_str}" if notes else p_str
                if shift and shift.picnic_descontable:
                    minutos_p = override_picnic.minutos_autorizados or (shift.minutos_picnic or 10)
                    horas_picnic = Decimal(str(round(minutos_p / 60.0, 2)))
            elif shift and shift.picnic_descontable and shift.minutos_picnic:
                horas_picnic = Decimal(str(round(shift.minutos_picnic / 60.0, 2)))

            # Procesamiento dinámico de pausas adicionales configuradas en el turno
            horas_pausas_adicionales = Decimal("0.00")
            if shift and getattr(shift, "pausas_adicionales", None):
                pausas = shift.pausas_adicionales or []
                for p in pausas:
                    if not isinstance(p, dict):
                        continue
                    p_dias = p.get("dias_aplicables") or [1, 2, 3, 4, 5, 6, 7]
                    if weekday not in p_dias:
                        continue

                    p_nombre = p.get("nombre", "Pausa")
                    p_tipo = p.get("tipo", "pausa")
                    p_id = p.get("id")
                    p_descontable = p.get("es_descontable", False)
                    p_minutos = p.get("minutos", 10)

                    # Buscar override para esta pausa específica por id, tipo o nombre
                    override_pausa = next(
                        (o for o in overrides if (p_id and getattr(o, "pausa_id", None) == p_id) or o.tipo in [p_tipo, p_nombre, p_id]),
                        None
                    )

                    if override_pausa:
                        h_ini = override_pausa.hora_inicio_autorizada.strftime('%H:%M')
                        h_fin = override_pausa.hora_fin_autorizada.strftime('%H:%M')
                        p_override_str = f"{p_nombre} autorizada {h_ini}-{h_fin} por {override_pausa.autorizado_por}"
                        notes = f"{notes} | {p_override_str}" if notes else p_override_str
                        if p_descontable:
                            minutos_aplicados = override_pausa.minutos_autorizados or p_minutos
                            horas_pausas_adicionales += Decimal(str(round(minutos_aplicados / 60.0, 2)))
                    elif p_descontable and p_minutos:
                        horas_pausas_adicionales += Decimal(str(round(p_minutos / 60.0, 2)))

            total_deduccion_horas = float(horas_comida) + float(horas_picnic) + float(horas_pausas_adicionales)

            # CASO 0: Incidencia oficial autorizada (Incapacidad IMSS, Vacaciones, Faltas justificadas/injustificadas, Permisos)
            if active_incident:
                incident_id = active_incident.id
                tipo_incidencia = active_incident.tipo_incidencia
                numero_incapacidad_imss = active_incident.numero_incapacidad_imss
                con_goce_sueldo = active_incident.con_goce_sueldo

                if active_incident.tipo_incidencia == "falta_injustificada":
                    status = SummaryStatus.FALTA
                    horas_trabajadas = Decimal("0.00")
                    notes = f"Falta Injustificada: {active_incident.motivo}"
                elif active_incident.tipo_incidencia.startswith("incapacidad"):
                    status = SummaryStatus.JUSTIFICADO
                    horas_trabajadas = Decimal("0.00")
                    folio_str = active_incident.numero_incapacidad_imss or "Sin Folio"
                    notes = f"Incapacidad IMSS Folio: {folio_str} ({active_incident.motivo})"
                elif active_incident.tipo_incidencia == "vacaciones":
                    status = SummaryStatus.JUSTIFICADO
                    horas_trabajadas = Decimal("8.00")
                    notes = f"Vacaciones LFT Art. 76: {active_incident.motivo}"
                else:
                    status = SummaryStatus.JUSTIFICADO
                    horas_trabajadas = Decimal("8.00") if active_incident.con_goce_sueldo else Decimal("0.00")
                    notes = f"Incidencia Justificada: {active_incident.tipo_incidencia.replace('_', ' ').title()} - {active_incident.motivo}"

            # CASO A: Día festivo oficial o de empresa
            elif holiday:
                if not punches:
                    if not holiday.requiere_checada:
                        status = SummaryStatus.FESTIVO
                        tipo_incidencia = "dia_festivo"
                        con_goce_sueldo = holiday.con_goce_sueldo
                        notes = f"Día Festivo: {holiday.nombre} ({'Oficial LFT Art. 74' if holiday.tipo == 'oficial_lft' else 'Día Empresa'})"
                        horas_trabajadas = Decimal("8.00") if holiday.con_goce_sueldo else Decimal("0.00")
                    else:
                        status = SummaryStatus.FALTA
                        tipo_incidencia = "falta_injustificada"
                        con_goce_sueldo = False
                        notes = f"Falta Injustificada en día con checada requerida: {holiday.nombre}"
                else:
                    status = SummaryStatus.FESTIVO_LABORADO
                    tipo_incidencia = "festivo_laborado"
                    con_goce_sueldo = True
                    notes = f"{holiday.nombre} - Festivo Laborado (Art. 75 LFT pago triple: salario + doble ordinario)"
                    if entrada_punch and salida_punch:
                        duration_sec = (salida_punch - entrada_punch).total_seconds()
                        horas_trabajadas = Decimal(str(round(max(0.0, duration_sec / 3600.0), 2)))

            # CASO B: Sin turno configurado
            elif not shift:
                if punches:
                    status = SummaryStatus.INCIDENCIA if not salida_punch else SummaryStatus.NORMAL
                    notes = "Checadas registradas sin turno asignado"
                    con_goce_sueldo = True
                    if entrada_punch and salida_punch:
                        duration_sec = (salida_punch - entrada_punch).total_seconds()
                        horas_trabajadas = Decimal(str(round(max(0.0, duration_sec / 3600.0), 2)))
                else:
                    status = SummaryStatus.DIA_LIBRE
                    tipo_incidencia = "dia_libre"
                    con_goce_sueldo = None

            # CASO C: Jornada regular con turno
            else:
                dias_lab = shift.dias_laborales or [1, 2, 3, 4, 5]
                es_dia_laboral = weekday in dias_lab

                if not es_dia_laboral:
                    status = SummaryStatus.DIA_LIBRE
                    tipo_incidencia = "descanso_semanal"
                    con_goce_sueldo = None
                    if punches:
                        notes = "Tiempo extra / Asistencia voluntaria en día de descanso"
                        if entrada_punch and salida_punch:
                            duration_sec = (salida_punch - entrada_punch).total_seconds()
                            horas_trabajadas = Decimal(str(round(max(0.0, duration_sec / 3600.0), 2)))
                elif not punches:
                    # Falta injustificada por omisión de checadas en día laboral (Default automático)
                    status = SummaryStatus.FALTA
                    tipo_incidencia = "falta_injustificada"
                    con_goce_sueldo = False
                    notes = "Falta Injustificada por omisión de checadas en día laboral"
                elif entrada_punch and not salida_punch:
                    con_goce_sueldo = True
                    # Si el turno tiene habilitada la salida automática
                    if shift.salida_automatica:
                        salida_punch = datetime.combine(target_date, shift.hora_salida).replace(tzinfo=mx_tz)
                        salida_automatica_aplicada = True
                        notes = "Salida automática según horario del turno"

                        # Evaluar retardo en entrada
                        shift_entrada_dt = datetime.combine(target_date, shift.hora_entrada).replace(tzinfo=mx_tz)
                        tolerancia_dt = shift_entrada_dt + timedelta(minutes=shift.tolerancia_minutos)
                        if entrada_punch > tolerancia_dt:
                            diff_seconds = (entrada_punch - shift_entrada_dt).total_seconds()
                            retardo_mins = max(0, int(diff_seconds // 60))
                            status = SummaryStatus.RETARDO if retardo_mins <= shift.retardo_mayor_minutos else SummaryStatus.INCIDENCIA
                        else:
                            status = SummaryStatus.NORMAL

                        # Horas trabajadas efectivas descontando comida y descansos descontables
                        duration_sec = (salida_punch - entrada_punch).total_seconds()
                        gross_h = max(0.0, duration_sec / 3600.0)
                        net_h = max(0.0, gross_h - total_deduccion_horas) if gross_h > total_deduccion_horas else gross_h
                        horas_trabajadas = Decimal(str(round(net_h, 2)))
                    else:
                        status = SummaryStatus.INCIDENCIA
                        notes = "Omisión de checada de salida"
                        shift_entrada_dt = datetime.combine(target_date, shift.hora_entrada).replace(tzinfo=mx_tz)
                        tolerancia_dt = shift_entrada_dt + timedelta(minutes=shift.tolerancia_minutos)
                        if entrada_punch > tolerancia_dt:
                            diff_seconds = (entrada_punch - shift_entrada_dt).total_seconds()
                            retardo_mins = max(0, int(diff_seconds // 60))
                else:
                    # Entrada y salida manuales presentes
                    con_goce_sueldo = True
                    shift_entrada_dt = datetime.combine(target_date, shift.hora_entrada).replace(tzinfo=mx_tz)
                    tolerancia_dt = shift_entrada_dt + timedelta(minutes=shift.tolerancia_minutos)

                    if entrada_punch > tolerancia_dt:
                        diff_seconds = (entrada_punch - shift_entrada_dt).total_seconds()
                        retardo_mins = max(0, int(diff_seconds // 60))
                        if retardo_mins > shift.retardo_mayor_minutos:
                            status = SummaryStatus.INCIDENCIA
                            notes = f"Retardo mayor ({retardo_mins} mins)"
                        else:
                            status = SummaryStatus.RETARDO
                    else:
                        status = SummaryStatus.NORMAL

                    # Horas trabajadas efectivas descontando horario de comida y descansos descontables
                    duration_sec = (salida_punch - entrada_punch).total_seconds()
                    gross_h = max(0.0, duration_sec / 3600.0)
                    net_h = max(0.0, gross_h - total_deduccion_horas) if gross_h > total_deduccion_horas else gross_h
                    horas_trabajadas = Decimal(str(round(net_h, 2)))

                    # Detección de posible tiempo extra: checada manual posterior a fin de turno + tolerancia
                    shift_salida_dt = datetime.combine(target_date, shift.hora_salida).replace(tzinfo=mx_tz)
                    if salida_punch > shift_salida_dt + timedelta(minutes=shift.tolerancia_minutos):
                        extra_sec = (salida_punch - shift_salida_dt).total_seconds()
                        extra_hours = round(extra_sec / 3600.0, 2)
                        if extra_hours >= 0.25:  # Mínimo 15 minutos de prolongación
                            # Registrar o actualizar en overtime_authorizations si no existe o sigue pendiente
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
                                    motivo="Salida posterior a fin de turno registrada por reloj checador",
                                )
                                db.add(new_ot)
                                await db.flush()

            # Revisar si RRHH ya aprobó tiempo extraordinario para este colaborador y fecha
            stmt_ot_app = select(OvertimeAuthorization).where(
                OvertimeAuthorization.biometric_user_id == user.id,
                OvertimeAuthorization.fecha == target_date,
                OvertimeAuthorization.status == "aprobado",
            )
            res_ot_app = await db.execute(stmt_ot_app)
            approved_ot = res_ot_app.scalar_one_or_none()
            if approved_ot:
                horas_extra = approved_ot.horas_autorizadas
                if approved_ot.tipo == "doble":
                    horas_extra_dobles = approved_ot.horas_autorizadas
                    horas_extra_triples = Decimal("0.00")
                else:
                    horas_extra_dobles = Decimal("0.00")
                    horas_extra_triples = approved_ot.horas_autorizadas

                ot_note = f"Tiempo extra autorizado: {horas_extra}h ({approved_ot.tipo})"
                notes = f"{notes} | {ot_note}" if notes else ot_note

            # Upsert en attendance_summaries
            stmt_upsert = (
                insert(AttendanceSummary)
                .values(
                    id=uuid.uuid4(),
                    fecha=target_date,
                    employee_pin=user.pin,
                    biometric_user_id=user.id,
                    shift_id=shift.id if shift else None,
                    entrada=entrada_punch,
                    salida=salida_punch,
                    horas_trabajadas=horas_trabajadas,
                    horas_comida=horas_comida,
                    horas_extra=horas_extra,
                    horas_extra_dobles=horas_extra_dobles,
                    horas_extra_triples=horas_extra_triples,
                    es_festivo=es_festivo,
                    salida_automatica_aplicada=salida_automatica_aplicada,
                    retardo_minutos=retardo_mins,
                    status=status,
                    incident_id=incident_id,
                    tipo_incidencia=tipo_incidencia,
                    numero_incapacidad_imss=numero_incapacidad_imss,
                    con_goce_sueldo=con_goce_sueldo,
                    notes=notes,
                    calculated_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_update(
                    index_elements=["fecha", "employee_pin"],
                    set_={
                        "shift_id": shift.id if shift else None,
                        "entrada": entrada_punch,
                        "salida": salida_punch,
                        "horas_trabajadas": horas_trabajadas,
                        "horas_comida": horas_comida,
                        "horas_extra": horas_extra,
                        "horas_extra_dobles": horas_extra_dobles,
                        "horas_extra_triples": horas_extra_triples,
                        "es_festivo": es_festivo,
                        "salida_automatica_aplicada": salida_automatica_aplicada,
                        "retardo_minutos": retardo_mins,
                        "status": status,
                        "incident_id": incident_id,
                        "tipo_incidencia": tipo_incidencia,
                        "numero_incapacidad_imss": numero_incapacidad_imss,
                        "con_goce_sueldo": con_goce_sueldo,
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
