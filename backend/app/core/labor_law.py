"""
Reglas de jornada de la Ley Federal del Trabajo (LFT) con la reforma publicada en el
DOF el 1 de mayo de 2026 ("reducción de la jornada laboral").

Este módulo es puro (sin base de datos) y TODA la aritmética se hace en MINUTOS ENTEROS
para evitar errores de redondeo con horas decimales. Las fechas se manejan con
`datetime.date` y `timedelta`, nunca con aritmética manual de días.

Texto legal aplicado (DOF 01-05-2026):
- Art. 59: jornada ordinaria máxima semanal, gradual (Transitorio Segundo):
      2026: 48 h · 2027: 46 h · 2028: 44 h · 2029: 42 h · 2030: 40 h  (desde el 1 de enero de cada año)
- Art. 61: jornada diaria: 8 h diurna, 7 h nocturna, 7.5 h mixta.
- Art. 66: extraordinario (pago doble) hasta 12 h/semana, máx. 4 h diarias, en máx. 4 días por semana.
      Tope semanal gradual (Transitorio Cuarto): 2026: 9 · 2027: 9 · 2028: 10 · 2029: 11 · 2030: 12.
- Art. 68: lo que supere el art. 66 no puede ser mayor de 4 h a la semana y se paga triple
      (200% adicional). Ordinaria + extraordinaria nunca > 12 h diarias.
- Art. 69: por cada seis días de trabajo, al menos un día de descanso.
- Art. 71: prima dominical de al menos 25%.
- Art. 132 fr. XXXIV: registro electrónico de jornada (disposiciones STPS vigentes desde 2027-01-01).

Antes del 1 de mayo de 2026 rige el texto anterior del art. 66/68 (3 h diarias, 3 veces por
semana, sin tope semanal explícito de triples ni tope diario de 12 h); se conserva para que el
recálculo de semanas históricas no cambie retroactivamente.

POLÍTICA DE SEMANAS QUE CRUZAN EL 1 DE ENERO
La ley fija los topes "a partir del 1 de enero" pero mide la jornada "semanal". Cuando una
semana de nómina contiene días de dos años con topes distintos, se aplica a TODA la semana el
tope MÁS ESTRICTO de cualquiera de sus días. Es la interpretación conservadora: nunca permite
programar o pagar como ordinario algo que podría exceder el tope nuevo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

REFORM_EFFECTIVE_DATE = date(2026, 5, 1)
ELECTRONIC_REGISTRY_EFFECTIVE_DATE = date(2027, 1, 1)

# (vigente desde, minutos)  — ordenados ascendentemente
_WEEKLY_ORDINARY_MINUTES: Tuple[Tuple[date, int], ...] = (
    (date.min, 48 * 60),
    (date(2027, 1, 1), 46 * 60),
    (date(2028, 1, 1), 44 * 60),
    (date(2029, 1, 1), 42 * 60),
    (date(2030, 1, 1), 40 * 60),
)

_WEEKLY_OVERTIME_DOUBLE_MINUTES: Tuple[Tuple[date, int], ...] = (
    (date.min, 9 * 60),
    (date(2028, 1, 1), 10 * 60),
    (date(2029, 1, 1), 11 * 60),
    (date(2030, 1, 1), 12 * 60),
)

DAILY_ORDINARY_MINUTES: Dict[str, int] = {
    "diurna": 8 * 60,
    "nocturna": 7 * 60,
    "mixta": 7 * 60 + 30,
}

DAILY_TOTAL_MAX_MINUTES = 12 * 60          # Art. 68 (reformado)
TRIPLE_MAX_WEEKLY_MINUTES = 4 * 60         # Art. 68 (reformado)
MIN_CONTINUOUS_BREAK_MINUTES = 30          # Art. 63
MAX_CONSECUTIVE_WORK_DAYS = 6              # Art. 69
SUNDAY_PREMIUM_PERCENT = 25                # Art. 71

# Límites de jornada por tipo (Art. 60): diurna 06:00-20:00; nocturna 20:00-06:00;
# mixta: abarca ambos periodos siempre que el nocturno sea < 3.5 h; si es >= 3.5 h, es nocturna.
_DIURNA_START_MIN = 6 * 60
_DIURNA_END_MIN = 20 * 60
_MIXTA_MAX_NIGHT_MINUTES = 3 * 60 + 30


def _lookup(table: Sequence[Tuple[date, int]], d: date) -> int:
    value = table[0][1]
    for since, minutes in table:
        if d >= since:
            value = minutes
        else:
            break
    return value


def weekly_ordinary_limit_minutes(d: date) -> int:
    """Jornada ordinaria semanal máxima vigente en la fecha `d` (Art. 59 + Transitorio Segundo)."""
    return _lookup(_WEEKLY_ORDINARY_MINUTES, d)


def weekly_overtime_double_limit_minutes(d: date) -> int:
    """Tope semanal de horas extra dobles vigente en `d` (Art. 66 + Transitorio Cuarto)."""
    return _lookup(_WEEKLY_OVERTIME_DOUBLE_MINUTES, d)


def overtime_daily_limit_minutes(d: date) -> int:
    """Máximo de horas extra (dobles) por día: 4 h desde la reforma, 3 h antes."""
    return 4 * 60 if d >= REFORM_EFFECTIVE_DATE else 3 * 60


def overtime_max_days_per_week(d: date) -> int:
    """Máximo de días por semana con horas extra dobles: 4 desde la reforma, 3 antes."""
    return 4 if d >= REFORM_EFFECTIVE_DATE else 3


def triple_weekly_limit_minutes(d: date) -> Optional[int]:
    """Tope semanal de horas triples (Art. 68 reformado). None = sin tope explícito (texto anterior)."""
    return TRIPLE_MAX_WEEKLY_MINUTES if d >= REFORM_EFFECTIVE_DATE else None


def daily_total_limit_minutes(d: date) -> Optional[int]:
    """Ordinaria + extraordinaria por día (Art. 68 reformado). None antes de la reforma."""
    return DAILY_TOTAL_MAX_MINUTES if d >= REFORM_EFFECTIVE_DATE else None


# ---------------------------------------------------------------------------
# Semanas
# ---------------------------------------------------------------------------

def week_start_for(d: date, week_start_isoweekday: int = 1) -> date:
    """Primer día de la semana (según el día de inicio configurado, 1=lunes..7=domingo) que contiene `d`."""
    if not 1 <= week_start_isoweekday <= 7:
        raise ValueError("week_start_isoweekday debe estar entre 1 (lunes) y 7 (domingo)")
    offset = (d.isoweekday() - week_start_isoweekday) % 7
    return d - timedelta(days=offset)


def week_days(week_start: date) -> List[date]:
    return [week_start + timedelta(days=i) for i in range(7)]


@dataclass(frozen=True)
class WeekLimits:
    week_start: date
    week_end: date
    ordinary_minutes: int
    overtime_double_minutes: int
    overtime_daily_minutes: int
    overtime_max_days: int
    triple_weekly_minutes: Optional[int]
    daily_total_minutes: Optional[int]
    crosses_limit_change: bool

    def as_dict(self) -> dict:
        return {
            "semana_inicio": self.week_start.isoformat(),
            "semana_fin": self.week_end.isoformat(),
            "jornada_ordinaria_max_minutos": self.ordinary_minutes,
            "jornada_ordinaria_max_horas": minutes_to_hours(self.ordinary_minutes),
            "extra_dobles_max_minutos": self.overtime_double_minutes,
            "extra_dobles_max_horas": minutes_to_hours(self.overtime_double_minutes),
            "extra_diaria_max_minutos": self.overtime_daily_minutes,
            "extra_dias_max": self.overtime_max_days,
            "triples_max_minutos": self.triple_weekly_minutes,
            "jornada_total_diaria_max_minutos": self.daily_total_minutes,
            "cruza_cambio_de_tope": self.crosses_limit_change,
        }


def _strictest(values: Iterable[Optional[int]]) -> Optional[int]:
    vals = [v for v in values if v is not None]
    return min(vals) if vals else None


def limits_for_week(week_start: date) -> WeekLimits:
    """
    Topes aplicables a la semana que inicia en `week_start` (7 días naturales).
    Si los días de la semana tienen topes distintos (cruce del 1 de enero o de la fecha de la
    reforma) se aplica el más estricto a toda la semana.
    """
    days = week_days(week_start)
    ordinary = [weekly_ordinary_limit_minutes(d) for d in days]
    ot_double = [weekly_overtime_double_limit_minutes(d) for d in days]
    ot_daily = [overtime_daily_limit_minutes(d) for d in days]
    ot_days = [overtime_max_days_per_week(d) for d in days]
    triples = [triple_weekly_limit_minutes(d) for d in days]
    totals = [daily_total_limit_minutes(d) for d in days]
    crosses = len(set(ordinary)) > 1 or len(set(ot_double)) > 1 or len(set(ot_daily)) > 1
    return WeekLimits(
        week_start=week_start,
        week_end=days[-1],
        ordinary_minutes=min(ordinary),
        overtime_double_minutes=min(ot_double),
        overtime_daily_minutes=min(ot_daily),
        overtime_max_days=min(ot_days),
        triple_weekly_minutes=_strictest(triples),
        daily_total_minutes=_strictest(totals),
        crosses_limit_change=crosses,
    )


# ---------------------------------------------------------------------------
# Conversión
# ---------------------------------------------------------------------------

def minutes_to_hours(minutes: int) -> Decimal:
    """Minutos enteros -> horas con 2 decimales (solo para presentación)."""
    return (Decimal(int(minutes)) / Decimal(60)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def hours_to_minutes(hours) -> int:
    """Horas (Decimal/str/float) -> minutos enteros, redondeo half-up."""
    if hours is None:
        return 0
    return int((Decimal(str(hours)) * Decimal(60)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def time_to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


# ---------------------------------------------------------------------------
# Clasificación de jornada (Art. 60)
# ---------------------------------------------------------------------------

def _interval_minutes(start_min: int, end_min: int) -> List[Tuple[int, int]]:
    """Representa el intervalo [start, end) en una línea de 0..2880 (dos días) si cruza medianoche."""
    if end_min <= start_min:
        end_min += 24 * 60
    return [(start_min, end_min)]


def _overlap(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def night_minutes(start: time, end: time) -> int:
    """Minutos del intervalo [start, end) que caen en periodo nocturno (20:00-06:00)."""
    (s, e), = _interval_minutes(time_to_minutes(start), time_to_minutes(end))
    nights = [
        (0, _DIURNA_START_MIN),                                 # 00:00-06:00 día 1
        (_DIURNA_END_MIN, 24 * 60 + _DIURNA_START_MIN),         # 20:00-06:00 (día 1 -> día 2)
        (24 * 60 + _DIURNA_END_MIN, 48 * 60),                   # 20:00-24:00 día 2
    ]
    return sum(_overlap((s, e), n) for n in nights)


def classify_jornada(start: time, end: time) -> str:
    total = span_minutes(start, end)
    nocturnos = night_minutes(start, end)
    if nocturnos == 0:
        return "diurna"
    if nocturnos >= total or nocturnos >= _MIXTA_MAX_NIGHT_MINUTES:
        return "nocturna"
    return "mixta"


def span_minutes(start: time, end: time) -> int:
    """Duración bruta de entrada a salida en minutos (si salida <= entrada, cruza medianoche)."""
    s, e = time_to_minutes(start), time_to_minutes(end)
    if e <= s:
        e += 24 * 60
    return e - s


# ---------------------------------------------------------------------------
# Validación de horarios programados
# ---------------------------------------------------------------------------

@dataclass
class BreakSpec:
    nombre: str
    minutos: int
    # True = el trabajador puede salir/disponer de su tiempo -> NO cuenta como jornada (Art. 64)
    descontable: bool


@dataclass
class DaySchedule:
    dia_semana: int  # 1=lunes .. 7=domingo
    hora_entrada: time
    hora_salida: time
    descansos: List[BreakSpec] = field(default_factory=list)

    @property
    def bruto_minutos(self) -> int:
        return span_minutes(self.hora_entrada, self.hora_salida)

    @property
    def descontable_minutos(self) -> int:
        return sum(b.minutos for b in self.descansos if b.descontable)

    @property
    def efectivo_minutos(self) -> int:
        return max(0, self.bruto_minutos - self.descontable_minutos)

    @property
    def tipo_jornada(self) -> str:
        return classify_jornada(self.hora_entrada, self.hora_salida)


@dataclass
class ComplianceIssue:
    nivel: str           # 'error' (viola la ley) | 'advertencia'
    codigo: str
    mensaje: str
    dia_semana: Optional[int] = None

    def as_dict(self) -> dict:
        return {"nivel": self.nivel, "codigo": self.codigo, "mensaje": self.mensaje, "dia_semana": self.dia_semana}


DIAS_NOMBRE = {1: "lunes", 2: "martes", 3: "miércoles", 4: "jueves", 5: "viernes", 6: "sábado", 7: "domingo"}


def _fmt_minutes(m: int) -> str:
    h, mm = divmod(int(m), 60)
    return f"{h}:{mm:02d} h"


def validate_daily_schedule(day: DaySchedule) -> List[ComplianceIssue]:
    issues: List[ComplianceIssue] = []
    nombre = DIAS_NOMBRE.get(day.dia_semana, str(day.dia_semana))
    tipo = day.tipo_jornada
    limite = DAILY_ORDINARY_MINUTES[tipo]
    if day.bruto_minutos == 0:
        issues.append(ComplianceIssue("error", "DIA_SIN_DURACION", f"El {nombre} tiene la misma hora de entrada y salida.", day.dia_semana))
        return issues
    if day.descontable_minutos >= day.bruto_minutos:
        issues.append(ComplianceIssue("error", "DESCANSOS_EXCEDEN_JORNADA", f"Los descansos del {nombre} suman igual o más que la jornada.", day.dia_semana))
    if day.efectivo_minutos > limite:
        # Art. 58 (2º párrafo, reformado): la jornada "podrá ser distribuida de común acuerdo".
        # Por eso exceder el diario es ADVERTENCIA (requiere convenio documentado), no violación,
        # mientras no se rebase el tope semanal ni las 12 h diarias.
        issues.append(ComplianceIssue(
            "advertencia", "EXCEDE_JORNADA_DIARIA",
            f"El {nombre} programa {_fmt_minutes(day.efectivo_minutos)} efectivas en jornada {tipo}; "
            f"la jornada diaria legal (Art. 61) es {_fmt_minutes(limite)}. Solo es válido si la distribución "
            f"semanal está pactada por escrito con el trabajador (Art. 58) y no se rebasa el tope semanal.",
            day.dia_semana,
        ))
    if day.efectivo_minutos > DAILY_TOTAL_MAX_MINUTES:
        issues.append(ComplianceIssue("error", "EXCEDE_12H_DIARIAS", f"El {nombre} programa más de 12 h (Art. 68).", day.dia_semana))
    if day.efectivo_minutos > 6 * 60 and not any(b.minutos >= MIN_CONTINUOUS_BREAK_MINUTES for b in day.descansos):
        issues.append(ComplianceIssue(
            "advertencia", "SIN_DESCANSO_30_MIN",
            f"El {nombre} no tiene un descanso de al menos 30 minutos (Art. 63, jornada continua).",
            day.dia_semana,
        ))
    return issues


def schedule_effective_minutes(days: Sequence[DaySchedule]) -> int:
    return sum(d.efectivo_minutos for d in days)


def validate_weekly_schedule(days: Sequence[DaySchedule], week_start: date) -> dict:
    """
    Valida un horario semanal programado contra los topes de la semana que inicia en `week_start`.
    Devuelve un dict con totales en minutos y la lista de hallazgos.
    """
    limits = limits_for_week(week_start)
    issues: List[ComplianceIssue] = []
    dias = sorted(days, key=lambda d: d.dia_semana)
    seen = set()
    for d in dias:
        if d.dia_semana in seen:
            issues.append(ComplianceIssue("error", "DIA_DUPLICADO", f"El {DIAS_NOMBRE.get(d.dia_semana)} está capturado dos veces.", d.dia_semana))
        seen.add(d.dia_semana)
        issues.extend(validate_daily_schedule(d))

    total = schedule_effective_minutes(dias)
    if total > limits.ordinary_minutes:
        issues.append(ComplianceIssue(
            "error", "EXCEDE_JORNADA_SEMANAL",
            f"El horario suma {_fmt_minutes(total)} efectivas por semana; el máximo legal para la semana "
            f"{limits.week_start.isoformat()} a {limits.week_end.isoformat()} es {_fmt_minutes(limits.ordinary_minutes)} "
            f"(excede por {_fmt_minutes(total - limits.ordinary_minutes)}).",
        ))
    if len(seen) > MAX_CONSECUTIVE_WORK_DAYS:
        issues.append(ComplianceIssue("error", "SIN_DIA_DESCANSO", "El horario no deja ningún día de descanso semanal (Art. 69)."))
    if limits.crosses_limit_change:
        issues.append(ComplianceIssue(
            "advertencia", "SEMANA_CRUZA_CAMBIO_DE_TOPE",
            f"La semana {limits.week_start.isoformat()} a {limits.week_end.isoformat()} cruza un cambio de tope legal; "
            f"se aplica el tope más estricto ({_fmt_minutes(limits.ordinary_minutes)}) a toda la semana.",
        ))
    return {
        "limites": limits.as_dict(),
        "efectivo_semanal_minutos": total,
        "efectivo_semanal_horas": minutes_to_hours(total),
        "holgura_minutos": limits.ordinary_minutes - total,
        "cumple": not any(i.nivel == "error" for i in issues),
        "hallazgos": [i.as_dict() for i in issues],
    }


def first_week_start_of_year(year: int, week_start_isoweekday: int = 1) -> date:
    """Inicio de la primera semana (completa o parcial) que contiene el 1 de enero de `year`."""
    return week_start_for(date(year, 1, 1), week_start_isoweekday)


def compliance_projection(
    days: Sequence[DaySchedule],
    years: Sequence[int] = (2026, 2027, 2028, 2029, 2030),
    week_start_isoweekday: int = 1,
) -> List[dict]:
    """
    Proyección de cumplimiento por año. Para cada año evalúa:
      - la semana que contiene el 1 de enero (puede cruzar de año -> tope más estricto), y
      - una semana "normal" a mitad de año.
    Así se ve con anticipación a partir de qué fecha un horario deja de cumplir.
    """
    out = []
    for y in years:
        frontera = first_week_start_of_year(y, week_start_isoweekday)
        normal = week_start_for(date(y, 7, 1), week_start_isoweekday)
        res_normal = validate_weekly_schedule(days, normal)
        res_frontera = validate_weekly_schedule(days, frontera)
        out.append({
            "anio": y,
            "tope_semanal_horas": minutes_to_hours(weekly_ordinary_limit_minutes(date(y, 7, 1))),
            "tope_extra_dobles_horas": minutes_to_hours(weekly_overtime_double_limit_minutes(date(y, 7, 1))),
            "cumple": res_normal["cumple"] and res_frontera["cumple"],
            "semana_normal": res_normal,
            "semana_de_cambio_de_anio": res_frontera,
        })
    return out


# ---------------------------------------------------------------------------
# Clasificación semanal de tiempo extra (Art. 66 / 68)
# ---------------------------------------------------------------------------

@dataclass
class OvertimeDayInput:
    fecha: date
    minutos_autorizados: int
    forzar_triple: bool = False
    minutos_ordinarios_laborados: int = 0  # para validar el tope de 12 h diarias


@dataclass
class OvertimeDayResult:
    fecha: date
    minutos_dobles: int
    minutos_triples: int
    alertas: List[str] = field(default_factory=list)


@dataclass
class OvertimeWeekResult:
    limites: WeekLimits
    dias: Dict[date, OvertimeDayResult]
    total_dobles: int
    total_triples: int
    alertas: List[str]


def split_weekly_overtime(days: Sequence[OvertimeDayInput], week_start: date) -> OvertimeWeekResult:
    """
    Clasifica el tiempo extra AUTORIZADO de una semana completa en dobles y triples.

    Reglas (en orden cronológico):
      - Dobles por día: hasta el tope diario (4 h desde la reforma).
      - Solo hasta N días por semana con dobles (4 desde la reforma).
      - Dobles acumuladas no pueden pasar del tope semanal del año (9 h en 2026-2027 ...).
      - Todo lo que exceda cualquiera de esos límites es triple (Art. 68).
      - Alertas (no se recortan horas, se pagan pero se señalan): triples > 4 h/semana,
        ordinaria + extra > 12 h en el día.
    """
    limits = limits_for_week(week_start)
    week_end = limits.week_end
    ordered = sorted((d for d in days if week_start <= d.fecha <= week_end), key=lambda d: d.fecha)

    remaining = limits.overtime_double_minutes
    days_used = 0
    total_d = 0
    total_t = 0
    results: Dict[date, OvertimeDayResult] = {}
    alerts: List[str] = []

    for d in ordered:
        m = max(0, int(d.minutos_autorizados))
        dobles = 0
        if m > 0 and not d.forzar_triple and days_used < limits.overtime_max_days and remaining > 0:
            dobles = min(m, limits.overtime_daily_minutes, remaining)
        triples = m - dobles
        if dobles > 0:
            days_used += 1
            remaining -= dobles
        day_alerts: List[str] = []
        if limits.daily_total_minutes is not None and d.minutos_ordinarios_laborados + m > limits.daily_total_minutes:
            day_alerts.append(
                f"{d.fecha.isoformat()}: jornada ordinaria + extra = {_fmt_minutes(d.minutos_ordinarios_laborados + m)} "
                f"(máximo legal 12 h, Art. 68)"
            )
        results[d.fecha] = OvertimeDayResult(d.fecha, dobles, triples, day_alerts)
        alerts.extend(day_alerts)
        total_d += dobles
        total_t += triples

    if limits.triple_weekly_minutes is not None and total_t > limits.triple_weekly_minutes:
        alerts.append(
            f"Semana {week_start.isoformat()}: {_fmt_minutes(total_t)} de horas triples; el máximo legal es "
            f"{_fmt_minutes(limits.triple_weekly_minutes)} (Art. 68)."
        )
    return OvertimeWeekResult(limits, results, total_d, total_t, alerts)


# ---------------------------------------------------------------------------
# Retardos y tiempo no laborado
# ---------------------------------------------------------------------------

def truncate_to_minute(dt: datetime) -> datetime:
    return dt.replace(second=0, microsecond=0)


def late_minutes(programada: datetime, real: datetime, tolerancia_minutos: int) -> Tuple[int, int]:
    """
    Regla de la empresa:
      - Se compara a nivel de MINUTO de reloj (lo que ve el trabajador; los segundos se ignoran).
      - Si el retraso es <= tolerancia: NO hay descuento.
      - Si excede la tolerancia: se descuenta TODO el retraso desde la hora programada
        (ej. entrada 11:00, tolerancia 10, llega 11:20 -> se descuentan 20, no 10).
    Devuelve (minutos_de_retraso_reales, minutos_a_descontar).
    """
    retraso = int((truncate_to_minute(real) - truncate_to_minute(programada)).total_seconds() // 60)
    retraso = max(0, retraso)
    if retraso <= max(0, int(tolerancia_minutos)):
        return retraso, 0
    return retraso, retraso


def early_leave_minutes(programada: datetime, real: datetime) -> int:
    """Minutos de salida anticipada a nivel de minuto de reloj (salir 16:59:30 en turno a 17:00 = 1 min)."""
    diff = int((truncate_to_minute(programada) - truncate_to_minute(real)).total_seconds() // 60)
    return max(0, diff)
