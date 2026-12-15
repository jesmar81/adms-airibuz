"""
Motor de cálculo diario de asistencia.

Todo el tiempo se maneja en MINUTOS ENTEROS (sin horas decimales ni redondeos):
  - retardo: dentro de la tolerancia no hay descuento; fuera de ella se descuenta el retraso completo,
    comparando a minuto de reloj (app.core.labor_law.late_minutes).
  - salida anticipada: minutos completos antes de la hora de salida.
  - laborado: lapso entrada→salida menos comida/descanso descontables.
La clasificación de horas extra (dobles/triples) NO se hace aquí: es semanal y vive en
summary_calculator.recalculate_week_overtime().
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional
import logging
import zoneinfo

from app.core import labor_law
from app.models.attendance import AttendanceLog
from app.models.break_override import BreakScheduleOverride
from app.models.holiday import Holiday
from app.models.incident import EmployeeIncident
from app.models.summary import SummaryStatus
from app.models.time_replacement import TimeReplacementPermit

logger = logging.getLogger(__name__)
mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")


def sanitize_consecutive_punches(punches: List[AttendanceLog], debounce_seconds: int = 60) -> List[AttendanceLog]:
    """AUD-001: checadas consecutivas dentro del umbral (default 60 s) son rebotes; se conserva la primera."""
    if not punches:
        return []
    sorted_logs = sorted(punches, key=lambda p: p.punch_time)
    sanitized: List[AttendanceLog] = [sorted_logs[0]]
    for log in sorted_logs[1:]:
        delta_sec = abs((log.punch_time - sanitized[-1].punch_time).total_seconds())
        if delta_sec < debounce_seconds:
            logger.info(f"AUD-001: rebote descartado pin={log.pin} {log.punch_time} ({delta_sec:.1f}s)")
            continue
        sanitized.append(log)
    return sanitized


@dataclass
class CalculationResult:
    status: SummaryStatus
    entrada: Optional[datetime] = None
    salida: Optional[datetime] = None
    minutos_programados: int = 0
    minutos_laborados: int = 0
    minutos_comida: int = 0
    retardo_minutos: int = 0
    minutos_salida_anticipada: int = 0
    minutos_no_laborados: int = 0
    notes: Optional[str] = None
    tipo_incidencia: Optional[str] = None
    numero_incapacidad_imss: Optional[str] = None
    con_goce_sueldo: Optional[bool] = None
    salida_automatica_aplicada: bool = False


def _add(notes: Optional[str], text: str) -> str:
    return f"{notes} | {text}" if notes else text


def _worked_minutes(entrada: datetime, salida: datetime, deduccion_min: int) -> int:
    """Lapso a minuto de reloj (08:00:10 cuenta como 08:00, igual que en el retardo) menos deducciones."""
    e = labor_law.truncate_to_minute(entrada)
    s = labor_law.truncate_to_minute(salida)
    return max(0, int((s - e).total_seconds()) // 60 - deduccion_min)


class AttendanceCalculationEngine:

    @classmethod
    def calculate_day(cls, *args, **kwargs) -> CalculationResult:
        res = cls._calculate_day(*args, **kwargs)
        if res.minutos_laborados == 0:
            res.minutos_comida = 0  # la comida solo se registra si hubo jornada
        return res

    @classmethod
    def _calculate_day(
        cls,
        target_date: date,
        employee_pin: str,
        shift,  # ShiftDayView (horario ya resuelto para el día) o None
        raw_punches: List[AttendanceLog],
        incident: Optional[EmployeeIncident] = None,
        holiday: Optional[Holiday] = None,
        overrides: Optional[List[BreakScheduleOverride]] = None,
        debounce_seconds: int = 60,
        replacement_permits: Optional[List[TimeReplacementPermit]] = None,
    ) -> CalculationResult:
        overrides = overrides or []
        replacement_permits = replacement_permits or []
        punches = sanitize_consecutive_punches(raw_punches, debounce_seconds=debounce_seconds)
        entrada_punch = punches[0] if punches else None
        salida_punch = punches[-1] if len(punches) > 1 else None
        weekday = target_date.isoweekday()
        notes: Optional[str] = None

        # Comida y descanso descontables del día (con excepciones autorizadas para la fecha)
        comida_min = 0
        descanso_min = 0
        if shift is not None:
            ov_comida = next((o for o in overrides if o.tipo == "comida"), None)
            ov_desc = next((o for o in overrides if o.tipo in ("descanso", "picnic")), None)
            if ov_comida:
                notes = _add(notes, f"Comida autorizada {ov_comida.hora_inicio_autorizada:%H:%M}-{ov_comida.hora_fin_autorizada:%H:%M} por {ov_comida.autorizado_por}")
            if ov_desc:
                notes = _add(notes, f"Descanso autorizado {ov_desc.hora_inicio_autorizada:%H:%M}-{ov_desc.hora_fin_autorizada:%H:%M} por {ov_desc.autorizado_por}")
            if shift.comida_descontable:
                comida_min = int((ov_comida.minutos_autorizados if ov_comida and ov_comida.minutos_autorizados else shift.minutos_comida) or 0)
            if shift.descanso_descontable:
                descanso_min = int((ov_desc.minutos_autorizados if ov_desc and ov_desc.minutos_autorizados else shift.minutos_descanso) or 0)
        deduccion_min = comida_min + descanso_min

        es_dia_laboral = bool(shift) and weekday in (shift.dias_laborales or [])
        cruza_medianoche = bool(shift and shift.hora_salida <= shift.hora_entrada)
        if shift is not None:
            prog_entrada = datetime.combine(target_date, shift.hora_entrada).replace(tzinfo=mx_tz)
            fecha_salida = target_date + timedelta(days=1) if cruza_medianoche else target_date
            prog_salida = datetime.combine(fecha_salida, shift.hora_salida).replace(tzinfo=mx_tz)
            duracion_min = max(0, int((prog_salida - prog_entrada).total_seconds()) // 60)
        else:
            prog_entrada = prog_salida = None
            duracion_min = 0
        programados = max(0, duracion_min - deduccion_min) if es_dia_laboral and not holiday else 0

        def worked() -> int:
            if entrada_punch and salida_punch:
                return _worked_minutes(entrada_punch.punch_time, salida_punch.punch_time, comida_min)
            return 0

        base = dict(minutos_programados=programados, minutos_comida=comida_min)

        # CASO 1: incidencia oficial (vacaciones, incapacidad, permisos, faltas registradas)
        if incident:
            tipo = incident.tipo_incidencia
            if tipo == "vacaciones" and not es_dia_laboral:
                return CalculationResult(SummaryStatus.DIA_LIBRE, tipo_incidencia="descanso_semanal",
                                         notes=f"Descanso semanal durante periodo vacacional ({incident.motivo})", **base)
            if tipo == "vacaciones" and holiday:
                return CalculationResult(SummaryStatus.FESTIVO, tipo_incidencia="dia_festivo",
                                         notes=f"Día Festivo durante vacaciones: {holiday.nombre}", **base)
            if tipo == "vacaciones":
                return CalculationResult(SummaryStatus.JUSTIFICADO, tipo_incidencia="vacaciones", con_goce_sueldo=True,
                                         notes=f"Vacaciones: {incident.motivo}", **base)
            if not tipo.startswith("incapacidad") and not es_dia_laboral:
                return CalculationResult(SummaryStatus.DIA_LIBRE, tipo_incidencia="descanso_semanal",
                                         notes=f"Descanso semanal durante {tipo.replace('_', ' ')}", **base)
            if tipo == "falta_injustificada":
                return CalculationResult(SummaryStatus.FALTA, tipo_incidencia=tipo, con_goce_sueldo=False,
                                         minutos_no_laborados=programados, notes=f"Falta Injustificada: {incident.motivo}", **base)
            if tipo.startswith("incapacidad"):
                return CalculationResult(SummaryStatus.JUSTIFICADO, tipo_incidencia=tipo, con_goce_sueldo=incident.con_goce_sueldo,
                                         numero_incapacidad_imss=incident.numero_incapacidad_imss,
                                         notes=f"Incapacidad IMSS Folio: {incident.numero_incapacidad_imss or 'Sin Folio'} ({incident.motivo})", **base)
            return CalculationResult(SummaryStatus.JUSTIFICADO, tipo_incidencia=tipo, con_goce_sueldo=incident.con_goce_sueldo,
                                     numero_incapacidad_imss=incident.numero_incapacidad_imss,
                                     notes=f"Incidencia Justificada: {tipo.replace('_', ' ').title()} - {incident.motivo}", **base)

        # CASO 2: día festivo
        if holiday:
            if not punches:
                if not holiday.requiere_checada:
                    return CalculationResult(SummaryStatus.FESTIVO, tipo_incidencia="dia_festivo",
                                             con_goce_sueldo=holiday.con_goce_sueldo, notes=f"Día Festivo: {holiday.nombre}", **base)
                return CalculationResult(SummaryStatus.FALTA, tipo_incidencia="falta_injustificada", con_goce_sueldo=False,
                                         notes=f"Falta Injustificada en día festivo con checada obligatoria: {holiday.nombre}", **base)
            return CalculationResult(SummaryStatus.FESTIVO_LABORADO, tipo_incidencia="festivo_laborado", con_goce_sueldo=True,
                                     entrada=entrada_punch.punch_time, salida=salida_punch.punch_time if salida_punch else None,
                                     minutos_laborados=worked(), notes=f"{holiday.nombre} - Festivo Laborado", **base)

        # CASO 3: sin turno
        if shift is None:
            if punches:
                return CalculationResult(SummaryStatus.NORMAL if salida_punch else SummaryStatus.INCIDENCIA, con_goce_sueldo=True,
                                         entrada=entrada_punch.punch_time, salida=salida_punch.punch_time if salida_punch else None,
                                         minutos_laborados=worked(), notes="Checadas registradas sin turno asignado", **base)
            return CalculationResult(SummaryStatus.DIA_LIBRE, tipo_incidencia="dia_libre", **base)

        # CASO 4: día de descanso semanal
        if not es_dia_laboral:
            return CalculationResult(SummaryStatus.DIA_LIBRE, tipo_incidencia="descanso_semanal",
                                     entrada=entrada_punch.punch_time if entrada_punch else None,
                                     salida=salida_punch.punch_time if salida_punch else None,
                                     minutos_laborados=worked(), notes="Asistencia en día de descanso" if punches else None, **base)

        # CASO 5: día laboral sin checadas → falta (se pierde la jornada efectiva programada)
        if not punches:
            return CalculationResult(SummaryStatus.FALTA, tipo_incidencia="falta_injustificada", con_goce_sueldo=False,
                                     minutos_no_laborados=programados,
                                     notes="Falta Injustificada por omisión de checadas en día laboral", **base)

        entrada_dt = entrada_punch.punch_time.astimezone(mx_tz)
        _, retardo = labor_law.late_minutes(prog_entrada, entrada_dt, shift.tolerancia_minutos)
        salida_auto = False

        if salida_punch is None:
            if not shift.salida_automatica:
                # Jornada incompleta: debe resolverse con un ajuste antes del cierre.
                return CalculationResult(SummaryStatus.PENDIENTE_REVISION, tipo_incidencia="jornada_incompleta",
                                         entrada=entrada_punch.punch_time, retardo_minutos=retardo,
                                         minutos_no_laborados=programados,
                                         notes="Jornada incompleta: omisión de checada de salida (pendiente de revisión)", **base)
            salida_dt = prog_salida
            salida_auto = True
            notes = _add(notes, "Salida automática según horario del turno")
        else:
            salida_dt = salida_punch.punch_time.astimezone(mx_tz)

        # Retardo (regla de la empresa) y salida anticipada, en minutos de reloj
        if retardo == 0:
            status = SummaryStatus.NORMAL
        elif retardo > shift.retardo_mayor_minutos:
            status = SummaryStatus.INCIDENCIA
            notes = _add(notes, f"Retardo mayor ({retardo} mins)")
        else:
            status = SummaryStatus.RETARDO
            notes = _add(notes, f"Retardo menor ({retardo} mins)")
        salida_ant = labor_law.early_leave_minutes(prog_salida, salida_dt)
        if salida_ant:
            notes = _add(notes, f"Salida anticipada ({salida_ant} mins)")

        repuestos = sum(int(p.minutos_autorizados) for p in replacement_permits if getattr(p, "status", None) == "aprobado")

        return CalculationResult(
            status=status,
            entrada=entrada_punch.punch_time,
            salida=salida_dt,
            minutos_laborados=_worked_minutes(entrada_dt, salida_dt, deduccion_min),
            retardo_minutos=retardo,
            minutos_salida_anticipada=salida_ant,
            minutos_no_laborados=max(0, retardo + salida_ant - repuestos),
            notes=notes,
            con_goce_sueldo=True,
            salida_automatica_aplicada=salida_auto,
            **base,
        )
