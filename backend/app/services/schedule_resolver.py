"""
Resolución del horario efectivo de un turno para un día concreto y conversión a las
estructuras de validación legal (`app.core.labor_law`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from typing import Any, List, Optional, Sequence

from app.core.labor_law import BreakSpec, DaySchedule, span_minutes


@dataclass
class ShiftDayView:
    """Vista de un turno con el horario del día ya resuelto. Expone los mismos atributos que `Shift`
    que usa el motor de cálculo, para no acoplarlo a la tabla de horarios por día."""
    id: Any
    nombre: str
    hora_entrada: time
    hora_salida: time
    tolerancia_minutos: int
    retardo_mayor_minutos: int
    dias_laborales: List[int]
    salida_automatica: bool
    hora_inicio_comida: Optional[time]
    hora_fin_comida: Optional[time]
    minutos_comida: int
    comida_descontable: bool
    hora_inicio_picnic: Optional[time]
    hora_fin_picnic: Optional[time]
    minutos_picnic: int
    picnic_descontable: bool
    pausas_adicionales: list = field(default_factory=list)
    horario_por_dia: bool = False


def _base_view(shift) -> ShiftDayView:
    return ShiftDayView(
        id=shift.id,
        nombre=shift.nombre,
        hora_entrada=shift.hora_entrada,
        hora_salida=shift.hora_salida,
        tolerancia_minutos=int(shift.tolerancia_minutos or 0),
        retardo_mayor_minutos=int(shift.retardo_mayor_minutos or 0),
        dias_laborales=list(shift.dias_laborales or [1, 2, 3, 4, 5]),
        salida_automatica=bool(shift.salida_automatica),
        hora_inicio_comida=shift.hora_inicio_comida,
        hora_fin_comida=shift.hora_fin_comida,
        minutos_comida=int(shift.minutos_comida or 0),
        comida_descontable=True if shift.comida_descontable is None else bool(shift.comida_descontable),
        hora_inicio_picnic=shift.hora_inicio_picnic,
        hora_fin_picnic=shift.hora_fin_picnic,
        minutos_picnic=int(shift.minutos_picnic or 0),
        picnic_descontable=bool(shift.picnic_descontable),
        pausas_adicionales=list(shift.pausas_adicionales or []),
    )


def resolve_shift_for_day(shift, day_schedules: Sequence[Any], isoweekday: int) -> Optional[ShiftDayView]:
    """
    Devuelve la vista del turno para el día de la semana `isoweekday` (1=lunes..7=domingo).
    - Sin horarios por día: el turno general tal cual.
    - Con horarios por día: los días laborales son exactamente los capturados; si `isoweekday`
      está capturado se usan sus horas, comida y descanso.
    """
    if shift is None:
        return None
    view = _base_view(shift)
    if not day_schedules:
        return view

    view.horario_por_dia = True
    view.dias_laborales = sorted({int(d.dia_semana) for d in day_schedules})
    ds = next((d for d in day_schedules if int(d.dia_semana) == int(isoweekday)), None)
    if ds is None:
        # Día de descanso: se conservan las horas del primer día solo como referencia.
        ds = sorted(day_schedules, key=lambda d: d.dia_semana)[0]
    view.hora_entrada = ds.hora_entrada
    view.hora_salida = ds.hora_salida
    view.hora_inicio_comida = ds.hora_inicio_comida
    view.hora_fin_comida = ds.hora_fin_comida
    view.minutos_comida = int(ds.minutos_comida or 0)
    view.comida_descontable = bool(ds.comida_descontable)
    view.hora_inicio_picnic = ds.hora_inicio_descanso
    view.hora_fin_picnic = ds.hora_fin_descanso
    view.minutos_picnic = int(ds.minutos_descanso or 0)
    view.picnic_descontable = bool(ds.descanso_descontable)
    return view


def _breaks_for_view(view: ShiftDayView, isoweekday: int) -> List[BreakSpec]:
    breaks: List[BreakSpec] = []
    if view.minutos_comida:
        breaks.append(BreakSpec("Comida", int(view.minutos_comida), bool(view.comida_descontable)))
    if view.minutos_picnic:
        breaks.append(BreakSpec("Descanso", int(view.minutos_picnic), bool(view.picnic_descontable)))
    for p in view.pausas_adicionales or []:
        if not isinstance(p, dict):
            continue
        dias = p.get("dias_aplicables") or [1, 2, 3, 4, 5, 6, 7]
        if isoweekday in dias and p.get("minutos"):
            breaks.append(BreakSpec(p.get("nombre", "Pausa"), int(p.get("minutos") or 0), bool(p.get("es_descontable", False))))
    return breaks


def shift_to_day_schedules(shift, day_schedules: Sequence[Any]) -> List[DaySchedule]:
    """Convierte un turno (general o por día) a la lista de `DaySchedule` de los días laborales."""
    base = resolve_shift_for_day(shift, day_schedules, 1)
    if base is None:
        return []
    out: List[DaySchedule] = []
    for dia in base.dias_laborales:
        view = resolve_shift_for_day(shift, day_schedules, dia)
        out.append(DaySchedule(dia, view.hora_entrada, view.hora_salida, _breaks_for_view(view, dia)))
    return out


def scheduled_effective_minutes(view: Optional[ShiftDayView], isoweekday: int) -> int:
    """Minutos efectivos programados para ese día (0 si es descanso o no hay turno)."""
    if view is None or isoweekday not in view.dias_laborales:
        return 0
    bruto = span_minutes(view.hora_entrada, view.hora_salida)
    desc = sum(b.minutos for b in _breaks_for_view(view, isoweekday) if b.descontable)
    return max(0, bruto - desc)
