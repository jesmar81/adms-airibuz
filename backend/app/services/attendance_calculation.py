from dataclasses import dataclass
from datetime import datetime, date, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple, Dict, Any, Union
import zoneinfo

from app.models.summary import SummaryStatus
from app.models.shift import Shift
from app.models.attendance import AttendanceLog
from app.models.incident import EmployeeIncident
from app.models.holiday import Holiday
from app.models.break_override import BreakScheduleOverride
from app.models.time_replacement import TimeReplacementPermit
from app.core import labor_law
import logging

logger = logging.getLogger(__name__)
mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")


def sanitize_consecutive_punches(
    punches: List[AttendanceLog],
    debounce_seconds: int = 60,
) -> List[AttendanceLog]:
    """
    AUD-001: Trata checadas consecutivas dentro de un umbral configurable (default 60s)
    como duplicadas/rebotes accidentales, conservando la primera checada.
    """
    if not punches:
        return []

    sorted_logs = sorted(punches, key=lambda p: p.punch_time)
    sanitized: List[AttendanceLog] = [sorted_logs[0]]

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


@dataclass
class CalculationResult:
    status: SummaryStatus
    horas_trabajadas: Decimal
    horas_comida: Decimal
    horas_extra: Decimal
    horas_extra_dobles: Decimal
    horas_extra_triples: Decimal
    dias_pagaderos: Decimal
    retardo_minutos: int
    retardo_segundos: int
    salida_anticipada_segundos: int
    laborado_segundos: int
    comida_segundos: int
    duracion_turno_segundos: int
    minutos_no_laborados: int
    entrada: Optional[datetime]
    salida: Optional[datetime]
    notes: Optional[str]
    tipo_incidencia: Optional[str]
    numero_incapacidad_imss: Optional[str]
    con_goce_sueldo: Optional[bool]
    salida_automatica_aplicada: bool
    # Minutos exactos para pre-nómina
    minutos_retardo_descontados: int = 0
    minutos_salida_anticipada: int = 0
    minutos_programados: int = 0


class AttendanceCalculationEngine:
    """
    Motor unificado de cálculo de asistencia, retardos, horas trabajadas y días pagaderos (AUD-003, AUD-008).
    Garantiza el uso exclusivo de Decimal, redondeo ROUND_HALF_UP a 4 decimales para días pagaderos,
    clasificación mixta de tiempo extraordinario (AUD-004), y snapshots exactos en segundos enteros.
    """

    @classmethod
    def calculate_overtime_split(
        cls,
        horas_autorizadas: Union[Decimal, float, int],
        tipo: str = "doble",
        accumulated_weekly_doubles: Union[Decimal, float, int] = Decimal("0.00"),
        max_daily_doubles: Optional[Union[Decimal, float, int]] = None,
        max_weekly_doubles: Optional[Union[Decimal, float, int]] = None,
    ) -> Tuple[Decimal, Decimal]:
        """
        Clasifica las horas extras en dobles y triples según criterios mixtos (AUD-004):
        - Límite diario: máximo de horas dobles por día (default 3.0h).
        - Límite semanal: tope acumulado de horas dobles en la semana (default 9.0h, configurable a 12.0h).
        - Todo excedente diario (> límite diario) o semanal (> tope semanal) se clasifica como horas triples.
        """
        if horas_autorizadas is None:
            return Decimal("0.00"), Decimal("0.00")

        h_aut = Decimal(str(horas_autorizadas)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if h_aut <= Decimal("0.00"):
            return Decimal("0.00"), Decimal("0.00")

        if tipo == "triple":
            return Decimal("0.00"), h_aut

        accum_doubles = Decimal(str(accumulated_weekly_doubles or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        daily_cap = Decimal(str(max_daily_doubles if max_daily_doubles is not None else "3.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        weekly_cap = Decimal(str(max_weekly_doubles if max_weekly_doubles is not None else "9.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # 1. Candidato a dobles por límite diario
        candidato_diario = min(h_aut, daily_cap)

        # 2. Capacidad restante semanal para horas dobles
        capacidad_semanal_restante = max(Decimal("0.00"), weekly_cap - accum_doubles)

        # 3. Dobles efectivas: no exceden ni el límite diario ni la capacidad semanal
        dobles = min(candidato_diario, capacidad_semanal_restante)
        dobles = max(Decimal("0.00"), dobles).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        triples = (h_aut - dobles).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return dobles, triples

    @classmethod
    def calculate_day(
        cls,
        target_date: date,
        employee_pin: str,
        shift: Optional[Shift],
        raw_punches: List[AttendanceLog],
        incident: Optional[EmployeeIncident] = None,
        holiday: Optional[Holiday] = None,
        overrides: Optional[List[BreakScheduleOverride]] = None,
        debounce_seconds: int = 60,
        replacement_permits: Optional[List[TimeReplacementPermit]] = None,
        approved_overtime_hours: Optional[Union[Decimal, float, int]] = None,
        approved_overtime_type: str = "doble",
        accumulated_weekly_doubles: Union[Decimal, float, int] = Decimal("0.00"),
        max_daily_doubles: Optional[Union[Decimal, float, int]] = None,
        max_weekly_doubles: Optional[Union[Decimal, float, int]] = None,
    ) -> CalculationResult:
        overrides = overrides or []
        replacement_permits = replacement_permits or []

        # 1. Sanitizar checadas eliminando rebotes consecutivos (AUD-001)
        punches = sanitize_consecutive_punches(raw_punches, debounce_seconds=debounce_seconds)

        entrada_punch = punches[0] if punches else None
        salida_punch = punches[-1] if len(punches) > 1 else None

        # Variables de cálculo iniciales
        status = SummaryStatus.NORMAL
        retardo_mins = 0
        retardo_sec = 0
        salida_anticipada_sec = 0
        laborado_sec = 0
        comida_sec = 0
        duracion_turno_sec = 0
        minutos_no_laborados = 0
        horas_trabajadas = Decimal("0.00")
        horas_comida = Decimal("0.00")
        horas_extra = Decimal("0.00")
        horas_extra_dobles = Decimal("0.00")
        horas_extra_triples = Decimal("0.00")
        dias_pagaderos = Decimal("1.0000")
        salida_automatica_aplicada = False
        notes: Optional[str] = None
        tipo_incidencia: Optional[str] = None
        numero_incapacidad_imss: Optional[str] = None
        con_goce_sueldo: Optional[bool] = None

        weekday = target_date.isoweekday()  # 1=Lunes .. 7=Domingo

        # Overrides de horario de comida y descansos
        comida_desc = getattr(shift, "comida_descontable", True) if shift else True
        if comida_desc is None:
            comida_desc = True

        override_comida = next((o for o in overrides if o.tipo == "comida"), None)
        if override_comida:
            minutos_c = override_comida.minutos_autorizados or 60
            comida_sec = minutos_c * 60
            horas_comida = (Decimal(comida_sec) / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            c_str = f"Comida autorizada {override_comida.hora_inicio_autorizada.strftime('%H:%M')}-{override_comida.hora_fin_autorizada.strftime('%H:%M')} por {override_comida.autorizado_por}"
            notes = f"{notes} | {c_str}" if notes else c_str
        elif shift and comida_desc and shift.minutos_comida:
            comida_sec = shift.minutos_comida * 60
            horas_comida = (Decimal(comida_sec) / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Minutos de descanso / picnic (informativo y descontable si el turno lo estipula)
        horas_picnic = Decimal("0.00")
        picnic_min = 0
        override_picnic = next((o for o in overrides if o.tipo == "picnic"), None)
        if override_picnic:
            p_str = f"Picnic autorizado {override_picnic.hora_inicio_autorizada.strftime('%H:%M')}-{override_picnic.hora_fin_autorizada.strftime('%H:%M')} por {override_picnic.autorizado_por}"
            notes = f"{notes} | {p_str}" if notes else p_str
            if shift and shift.picnic_descontable:
                minutos_p = override_picnic.minutos_autorizados or (shift.minutos_picnic or 10)
                picnic_min = int(minutos_p)
        elif shift and shift.picnic_descontable and shift.minutos_picnic:
            picnic_min = int(shift.minutos_picnic)
        horas_picnic = labor_law.minutes_to_hours(picnic_min)

        # Procesamiento dinámico de pausas adicionales configuradas en el turno
        horas_pausas_adicionales = Decimal("0.00")
        pausas_min = 0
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
                        pausas_min += int(minutos_aplicados)
                elif p_descontable and p_minutos:
                    pausas_min += int(p_minutos)
        horas_pausas_adicionales = labor_law.minutes_to_hours(pausas_min)

        # Deducciones exactas en segundos enteros (sin pasar por horas decimales)
        total_deduccion_segundos = comida_sec + (picnic_min + pausas_min) * 60

        # CASO 1: Incidencia oficial autorizada (Incapacidad, Vacaciones, Permisos, Faltas justificadas)
        if incident:
            dias_lab = shift.dias_laborales if shift and shift.dias_laborales else [1, 2, 3, 4, 5]
            es_dia_laboral = weekday in dias_lab

            # Las vacaciones y ausencias laborales SOLO computan en días laborales del trabajador:
            # Los días de descanso semanal y días festivos NO se computan ni consumen vacaciones
            if incident.tipo_incidencia == "vacaciones":
                if not es_dia_laboral:
                    status = SummaryStatus.DIA_LIBRE
                    tipo_incidencia = "descanso_semanal"
                    horas_trabajadas = Decimal("0.00")
                    dias_pagaderos = Decimal("1.0000")
                    notes = f"Descanso semanal durante periodo vacacional ({incident.motivo})"
                elif holiday:
                    status = SummaryStatus.FESTIVO
                    tipo_incidencia = "dia_festivo"
                    horas_trabajadas = Decimal("0.00")
                    dias_pagaderos = Decimal("1.0000")
                    notes = f"Día Festivo durante vacaciones: {holiday.nombre}"
                else:
                    status = SummaryStatus.JUSTIFICADO
                    tipo_incidencia = "vacaciones"
                    horas_trabajadas = Decimal("8.00")
                    dias_pagaderos = Decimal("1.0000")
                    notes = f"Vacaciones: {incident.motivo}"
            elif not incident.tipo_incidencia.startswith("incapacidad") and not es_dia_laboral:
                status = SummaryStatus.DIA_LIBRE
                tipo_incidencia = "descanso_semanal"
                horas_trabajadas = Decimal("0.00")
                dias_pagaderos = Decimal("1.0000")
                notes = f"Descanso semanal durante {incident.tipo_incidencia.replace('_', ' ')}"
            else:
                status = SummaryStatus.JUSTIFICADO
                tipo_incidencia = incident.tipo_incidencia
                numero_incapacidad_imss = incident.numero_incapacidad_imss
                con_goce_sueldo = incident.con_goce_sueldo

                if incident.tipo_incidencia == "falta_injustificada":
                    status = SummaryStatus.FALTA
                    horas_trabajadas = Decimal("0.00")
                    dias_pagaderos = Decimal("0.0000")
                    notes = f"Falta Injustificada: {incident.motivo}"
                elif incident.tipo_incidencia.startswith("incapacidad"):
                    horas_trabajadas = Decimal("0.00")
                    dias_pagaderos = Decimal("0.0000")
                    folio = incident.numero_incapacidad_imss or "Sin Folio"
                    notes = f"Incapacidad IMSS Folio: {folio} ({incident.motivo})"
                else:
                    horas_trabajadas = Decimal("8.00") if incident.con_goce_sueldo else Decimal("0.00")
                    dias_pagaderos = Decimal("1.0000") if incident.con_goce_sueldo else Decimal("0.0000")
                    notes = f"Incidencia Justificada: {incident.tipo_incidencia.replace('_', ' ').title()} - {incident.motivo}"

            return CalculationResult(
                status=status,
                horas_trabajadas=horas_trabajadas,
                horas_comida=horas_comida,
                horas_extra=horas_extra,
                horas_extra_dobles=horas_extra_dobles,
                horas_extra_triples=horas_extra_triples,
                dias_pagaderos=dias_pagaderos,
                retardo_minutos=0,
                retardo_segundos=0,
                salida_anticipada_segundos=0,
                laborado_segundos=0,
                comida_segundos=comida_sec,
                duracion_turno_segundos=0,
                minutos_no_laborados=0,
                entrada=None,
                salida=None,
                notes=notes,
                tipo_incidencia=tipo_incidencia,
                numero_incapacidad_imss=numero_incapacidad_imss,
                con_goce_sueldo=con_goce_sueldo,
                salida_automatica_aplicada=False,
            )

        # CASO 2: Día Festivo
        if holiday:
            if not punches:
                if not holiday.requiere_checada:
                    status = SummaryStatus.FESTIVO
                    tipo_incidencia = "dia_festivo"
                    con_goce_sueldo = holiday.con_goce_sueldo
                    horas_trabajadas = Decimal("8.00") if holiday.con_goce_sueldo else Decimal("0.00")
                    dias_pagaderos = Decimal("1.0000") if holiday.con_goce_sueldo else Decimal("0.0000")
                    notes = f"Día Festivo: {holiday.nombre}"
                else:
                    status = SummaryStatus.FALTA
                    tipo_incidencia = "falta_injustificada"
                    con_goce_sueldo = False
                    horas_trabajadas = Decimal("0.00")
                    dias_pagaderos = Decimal("0.0000")
                    notes = f"Falta Injustificada en día festivo con checada obligatoria: {holiday.nombre}"
                return CalculationResult(
                    status=status,
                    horas_trabajadas=horas_trabajadas,
                    horas_comida=horas_comida,
                    horas_extra=horas_extra,
                    horas_extra_dobles=horas_extra_dobles,
                    horas_extra_triples=horas_extra_triples,
                    dias_pagaderos=dias_pagaderos,
                    retardo_minutos=0,
                    retardo_segundos=0,
                    salida_anticipada_segundos=0,
                    laborado_segundos=0,
                    comida_segundos=comida_sec,
                    duracion_turno_segundos=0,
                    minutos_no_laborados=0,
                    entrada=None,
                    salida=None,
                    notes=notes,
                    tipo_incidencia=tipo_incidencia,
                    numero_incapacidad_imss=numero_incapacidad_imss,
                    con_goce_sueldo=con_goce_sueldo,
                    salida_automatica_aplicada=False,
                )
            else:
                status = SummaryStatus.FESTIVO_LABORADO
                tipo_incidencia = "festivo_laborado"
                con_goce_sueldo = True
                notes = f"{holiday.nombre} - Festivo Laborado"
                if entrada_punch and salida_punch:
                    diff_sec = int((salida_punch.punch_time - entrada_punch.punch_time).total_seconds())
                    laborado_sec = max(0, diff_sec - comida_sec)
                    horas_trabajadas = (Decimal(laborado_sec) / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                dias_pagaderos = Decimal("1.0000")
                return CalculationResult(
                    status=status,
                    horas_trabajadas=horas_trabajadas,
                    horas_comida=horas_comida,
                    horas_extra=horas_extra,
                    horas_extra_dobles=horas_extra_dobles,
                    horas_extra_triples=horas_extra_triples,
                    dias_pagaderos=dias_pagaderos,
                    retardo_minutos=0,
                    retardo_segundos=0,
                    salida_anticipada_segundos=0,
                    laborado_segundos=laborado_sec,
                    comida_segundos=comida_sec,
                    duracion_turno_segundos=0,
                    minutos_no_laborados=0,
                    entrada=entrada_punch.punch_time if entrada_punch else None,
                    salida=salida_punch.punch_time if salida_punch else None,
                    notes=notes,
                    tipo_incidencia=tipo_incidencia,
                    numero_incapacidad_imss=numero_incapacidad_imss,
                    con_goce_sueldo=con_goce_sueldo,
                    salida_automatica_aplicada=False,
                )

        # CASO 3: Sin turno configurado
        if not shift:
            if punches:
                status = SummaryStatus.INCIDENCIA if not salida_punch else SummaryStatus.NORMAL
                notes = "Checadas registradas sin turno asignado"
                con_goce_sueldo = True
                if entrada_punch and salida_punch:
                    diff_sec = int((salida_punch.punch_time - entrada_punch.punch_time).total_seconds())
                    laborado_sec = max(0, diff_sec - comida_sec)
                    horas_trabajadas = (Decimal(laborado_sec) / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                dias_pagaderos = Decimal("1.0000") if status == SummaryStatus.NORMAL else Decimal("0.0000")
            else:
                status = SummaryStatus.DIA_LIBRE
                tipo_incidencia = "dia_libre"
                dias_pagaderos = Decimal("1.0000")

            return CalculationResult(
                status=status,
                horas_trabajadas=horas_trabajadas,
                horas_comida=horas_comida,
                horas_extra=horas_extra,
                horas_extra_dobles=horas_extra_dobles,
                horas_extra_triples=horas_extra_triples,
                dias_pagaderos=dias_pagaderos,
                retardo_minutos=0,
                retardo_segundos=0,
                salida_anticipada_segundos=0,
                laborado_segundos=laborado_sec,
                comida_segundos=comida_sec,
                duracion_turno_segundos=0,
                minutos_no_laborados=0,
                entrada=entrada_punch.punch_time if entrada_punch else None,
                salida=salida_punch.punch_time if salida_punch else None,
                notes=notes,
                tipo_incidencia=tipo_incidencia,
                numero_incapacidad_imss=numero_incapacidad_imss,
                con_goce_sueldo=con_goce_sueldo,
                salida_automatica_aplicada=False,
            )

        # CASO 4: Jornada con Turno Asignado
        dias_lab = shift.dias_laborales or [1, 2, 3, 4, 5]
        es_dia_laboral = weekday in dias_lab

        # Duración programada del turno (soporte cruce de medianoche AUD-002)
        cruza_medianoche = bool(shift and shift.hora_salida <= shift.hora_entrada)
        shift_entrada_dt = datetime.combine(target_date, shift.hora_entrada).replace(tzinfo=mx_tz)
        fecha_salida_programada = target_date + timedelta(days=1) if cruza_medianoche else target_date
        shift_salida_dt = datetime.combine(fecha_salida_programada, shift.hora_salida).replace(tzinfo=mx_tz)
        duracion_turno_sec = max(0, int((shift_salida_dt - shift_entrada_dt).total_seconds()))
        duracion_turno_min = duracion_turno_sec // 60

        # Día de descanso semanal
        if not es_dia_laboral:
            status = SummaryStatus.DIA_LIBRE
            tipo_incidencia = "descanso_semanal"
            dias_pagaderos = Decimal("1.0000")
            if punches:
                notes = "Asistencia en día de descanso"
                if entrada_punch and salida_punch:
                    diff_sec = int((salida_punch.punch_time - entrada_punch.punch_time).total_seconds())
                    laborado_sec = max(0, diff_sec - comida_sec)
                    horas_trabajadas = (Decimal(laborado_sec) / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return CalculationResult(
                status=status,
                horas_trabajadas=horas_trabajadas,
                horas_comida=horas_comida,
                horas_extra=horas_extra,
                horas_extra_dobles=horas_extra_dobles,
                horas_extra_triples=horas_extra_triples,
                dias_pagaderos=dias_pagaderos,
                retardo_minutos=0,
                retardo_segundos=0,
                salida_anticipada_segundos=0,
                laborado_segundos=laborado_sec,
                comida_segundos=comida_sec,
                duracion_turno_segundos=duracion_turno_sec,
                minutos_no_laborados=0,
                entrada=entrada_punch.punch_time if entrada_punch else None,
                salida=salida_punch.punch_time if salida_punch else None,
                notes=notes,
                tipo_incidencia=tipo_incidencia,
                numero_incapacidad_imss=numero_incapacidad_imss,
                con_goce_sueldo=con_goce_sueldo,
                salida_automatica_aplicada=False,
            )

        # Día laboral sin ninguna checada: Falta Injustificada
        if not punches:
            status = SummaryStatus.FALTA
            tipo_incidencia = "falta_injustificada"
            con_goce_sueldo = False
            horas_trabajadas = Decimal("0.00")
            dias_pagaderos = Decimal("0.0000")
            minutos_no_laborados = duracion_turno_min
            notes = "Falta Injustificada por omisión de checadas en día laboral"
            return CalculationResult(
                status=status,
                horas_trabajadas=horas_trabajadas,
                horas_comida=horas_comida,
                horas_extra=horas_extra,
                horas_extra_dobles=horas_extra_dobles,
                horas_extra_triples=horas_extra_triples,
                dias_pagaderos=dias_pagaderos,
                retardo_minutos=0,
                retardo_segundos=0,
                salida_anticipada_segundos=0,
                laborado_segundos=0,
                comida_segundos=comida_sec,
                duracion_turno_segundos=duracion_turno_sec,
                minutos_no_laborados=minutos_no_laborados,
                entrada=None,
                salida=None,
                notes=notes,
                tipo_incidencia=tipo_incidencia,
                numero_incapacidad_imss=numero_incapacidad_imss,
                con_goce_sueldo=con_goce_sueldo,
                salida_automatica_aplicada=False,
            )

        # Checada de entrada presente pero salida ausente
        if entrada_punch and not salida_punch:
            if shift.salida_automatica:
                # Salida automática permitida en el turno
                # Normalizar siempre en timezone de Mexico City
                salida_punch_dt = datetime.combine(fecha_salida_programada, shift.hora_salida).replace(tzinfo=mx_tz)
                salida_automatica_aplicada = True
                notes = "Salida automática según horario del turno"
                entrada_dt = entrada_punch.punch_time.astimezone(mx_tz)
                salida_dt = salida_punch_dt
            else:
                # Sin salida automática: Jornada incompleta -> PENDIENTE_REVISION (AUD-001, AUD-003)
                status = SummaryStatus.PENDIENTE_REVISION
                horas_trabajadas = Decimal("0.00")
                dias_pagaderos = Decimal("0.0000")
                minutos_no_laborados = duracion_turno_min
                notes = "Jornada incompleta: omisión de checada de salida (pendiente de revisión)"

                # Registrar retardo informativo de la entrada si aplica (regla de minuto de reloj)
                entrada_dt = entrada_punch.punch_time.astimezone(mx_tz)
                _, desc_min = labor_law.late_minutes(shift_entrada_dt, entrada_dt, shift.tolerancia_minutos)
                retardo_mins = desc_min
                retardo_sec = desc_min * 60

                return CalculationResult(
                    status=status,
                    horas_trabajadas=horas_trabajadas,
                    horas_comida=horas_comida,
                    horas_extra=horas_extra,
                    horas_extra_dobles=horas_extra_dobles,
                    horas_extra_triples=horas_extra_triples,
                    dias_pagaderos=dias_pagaderos,
                    retardo_minutos=retardo_mins,
                    retardo_segundos=retardo_sec,
                    salida_anticipada_segundos=0,
                    laborado_segundos=0,
                    comida_segundos=comida_sec,
                    duracion_turno_segundos=duracion_turno_sec,
                    minutos_no_laborados=minutos_no_laborados,
                    entrada=entrada_punch.punch_time,
                    salida=None,
                    notes=notes,
                    tipo_incidencia="jornada_incompleta",
                    numero_incapacidad_imss=None,
                    con_goce_sueldo=None,
                    salida_automatica_aplicada=False,
                )
        else:
            entrada_dt = entrada_punch.punch_time.astimezone(mx_tz)
            salida_dt = salida_punch.punch_time.astimezone(mx_tz)

        # Entrada y Salida presentes (o salida automática aplicada)
        con_goce_sueldo = True

        # 1. Evaluar Retardo en Entrada (regla de la empresa, a nivel de minuto de reloj):
        #    dentro de tolerancia -> sin descuento; fuera de tolerancia -> se descuenta TODO el retraso.
        _, minutos_retardo_desc = labor_law.late_minutes(shift_entrada_dt, entrada_dt, shift.tolerancia_minutos)
        if minutos_retardo_desc == 0:
            retardo_sec = 0
            retardo_mins = 0
            status = SummaryStatus.NORMAL
        else:
            retardo_mins = minutos_retardo_desc
            retardo_sec = minutos_retardo_desc * 60
            if retardo_mins > shift.retardo_mayor_minutos:
                status = SummaryStatus.INCIDENCIA
                notes = f"Retardo mayor ({retardo_mins} mins)"
            else:
                status = SummaryStatus.RETARDO
                notes = f"Retardo menor ({retardo_mins} mins)"

        # 2. Evaluar Salida Anticipada (minuto de reloj)
        minutos_salida_ant = labor_law.early_leave_minutes(shift_salida_dt, salida_dt)
        if minutos_salida_ant > 0:
            salida_anticipada_sec = minutos_salida_ant * 60
            if status == SummaryStatus.NORMAL:
                notes = f"Salida anticipada ({salida_anticipada_sec // 60} mins)"
            else:
                notes = f"{notes} | Salida anticipada ({salida_anticipada_sec // 60} mins)"
        else:
            salida_anticipada_sec = 0

        # 3. Considerar reposición de tiempo autorizada (TimeReplacementPermit)
        minutos_repuestos_autorizados = sum(
            p.minutos_autorizados for p in replacement_permits if getattr(p, "status", None) == "aprobado"
        )
        minutos_no_laborados = max(0, (retardo_mins + minutos_salida_ant) - int(minutos_repuestos_autorizados))

        # 4. Cálculo de Horas Trabajadas Efectivas (Decimal)
        gross_duration_sec = max(0, int((salida_dt - entrada_dt).total_seconds()))
        laborado_sec = max(0, gross_duration_sec - total_deduccion_segundos)
        horas_trabajadas = (Decimal(laborado_sec) / Decimal("3600")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # 5. Cálculo exacto de Días Pagaderos: max(0, 1 - minutos_no_laborados / duracion_turno_min)
        if duracion_turno_min > 0:
            fraccion_descuento = Decimal(minutos_no_laborados) / Decimal(duracion_turno_min)
            dias_pag_raw = max(Decimal("0.0000"), Decimal("1.0000") - fraccion_descuento)
            dias_pagaderos = dias_pag_raw.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        else:
            dias_pagaderos = Decimal("1.0000")

        # 6. Cálculo y Desglose Mixto de Horas Extra (AUD-004)
        if approved_overtime_hours is not None and Decimal(str(approved_overtime_hours)) > Decimal("0.00"):
            h_extra = Decimal(str(approved_overtime_hours)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            h_dobles, h_triples = cls.calculate_overtime_split(
                horas_autorizadas=h_extra,
                tipo=approved_overtime_type,
                accumulated_weekly_doubles=accumulated_weekly_doubles,
                max_daily_doubles=max_daily_doubles,
                max_weekly_doubles=max_weekly_doubles,
            )
            horas_extra = h_extra
            horas_extra_dobles = h_dobles
            horas_extra_triples = h_triples
            ot_note = f"Tiempo extra autorizado: {horas_extra}h (dobles: {horas_extra_dobles}h, triples: {horas_extra_triples}h)"
            notes = f"{notes} | {ot_note}" if notes else ot_note

        return CalculationResult(
            status=status,
            horas_trabajadas=horas_trabajadas,
            horas_comida=horas_comida,
            horas_extra=horas_extra,
            horas_extra_dobles=horas_extra_dobles,
            horas_extra_triples=horas_extra_triples,
            dias_pagaderos=dias_pagaderos,
            retardo_minutos=retardo_mins,
            retardo_segundos=retardo_sec,
            salida_anticipada_segundos=salida_anticipada_sec,
            laborado_segundos=laborado_sec,
            comida_segundos=comida_sec,
            duracion_turno_segundos=duracion_turno_sec,
            minutos_no_laborados=minutos_no_laborados,
            entrada=entrada_punch.punch_time if entrada_punch else None,
            salida=salida_dt if salida_punch or salida_automatica_aplicada else None,
            notes=notes,
            tipo_incidencia=tipo_incidencia,
            numero_incapacidad_imss=numero_incapacidad_imss,
            con_goce_sueldo=con_goce_sueldo,
            salida_automatica_aplicada=salida_automatica_aplicada,
            minutos_retardo_descontados=retardo_mins,
            minutos_salida_anticipada=minutos_salida_ant,
            minutos_programados=max(0, duracion_turno_min - total_deduccion_segundos // 60),
        )
