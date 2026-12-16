"""
Resolución del horario de un turno para un día concreto.

El horario (entrada, salida, comida, descanso) vive SOLO en shift_day_schedules. El turno aporta
las reglas (tolerancia, retardo mayor, salida automática) y un resumen sincronizado
(hora_entrada/hora_salida/dias_laborales) que solo se usa si un turno no tuviera días capturados.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Any, List, Optional, Sequence

from app.core.labor_law import BreakSpec, DaySchedule


@dataclass
class ShiftDayView:
    id: Any
    nombre: str
    hora_entrada: time
    hora_salida: time
    tolerancia_minutos: int
    retardo_mayor_minutos: int
    dias_laborales: List[int]
    salida_automatica: bool
    minutos_comida: int = 0
    comida_descontable: bool = True
    minutos_descanso: int = 0
    descanso_descontable: bool = False
    comida_inicio: Optional[time] = None   # ventana programada (si se capturó)
    comida_fin: Optional[time] = None
    descanso_inicio: Optional[time] = None
    descanso_fin: Optional[time] = None


def resolve_shift_for_day(shift, day_schedules: Sequence[Any], isoweekday: int) -> Optional[ShiftDayView]:
    """Vista del turno para `isoweekday` (1=lunes..7=domingo). Días laborales = días capturados."""
    if shift is None:
        return None
    view = ShiftDayView(
        id=shift.id,
        nombre=shift.nombre,
        hora_entrada=shift.hora_entrada,
        hora_salida=shift.hora_salida,
        tolerancia_minutos=int(shift.tolerancia_minutos or 0),
        retardo_mayor_minutos=int(shift.retardo_mayor_minutos or 0),
        dias_laborales=list(shift.dias_laborales or []),
        salida_automatica=bool(shift.salida_automatica),
    )
    if not day_schedules:
        return view
    view.dias_laborales = sorted({int(d.dia_semana) for d in day_schedules})
    ds = next((d for d in day_schedules if int(d.dia_semana) == int(isoweekday)), None)
    if ds is None:
        # Día de descanso: se conservan las horas del primer día solo como referencia.
        ds = sorted(day_schedules, key=lambda d: d.dia_semana)[0]
    view.hora_entrada = ds.hora_entrada
    view.hora_salida = ds.hora_salida
    view.minutos_comida = int(ds.minutos_comida or 0)
    view.comida_descontable = bool(ds.comida_descontable)
    view.minutos_descanso = int(ds.minutos_descanso or 0)
    view.descanso_descontable = bool(ds.descanso_descontable)
    view.comida_inicio = getattr(ds, "hora_inicio_comida", None)
    view.comida_fin = getattr(ds, "hora_fin_comida", None)
    view.descanso_inicio = getattr(ds, "hora_inicio_descanso", None)
    view.descanso_fin = getattr(ds, "hora_fin_descanso", None)
    return view


def _breaks_for_view(view: ShiftDayView) -> List[BreakSpec]:
    breaks: List[BreakSpec] = []
    if view.minutos_comida:
        breaks.append(BreakSpec("Comida", view.minutos_comida, view.comida_descontable))
    if view.minutos_descanso:
        breaks.append(BreakSpec("Descanso", view.minutos_descanso, view.descanso_descontable))
    return breaks


def shift_to_day_schedules(shift, day_schedules: Sequence[Any]) -> List[DaySchedule]:
    """Convierte un turno a la lista de `DaySchedule` de sus días laborales (para validación legal)."""
    base = resolve_shift_for_day(shift, day_schedules, 1)
    if base is None:
        return []
    out: List[DaySchedule] = []
    for dia in base.dias_laborales:
        view = resolve_shift_for_day(shift, day_schedules, dia)
        out.append(DaySchedule(dia, view.hora_entrada, view.hora_salida, _breaks_for_view(view)))
    return out


def sync_shift_summary(shift, day_schedules: Sequence[Any]) -> None:
    """Mantiene el resumen del turno (entrada/salida del primer día y días laborales) igual al horario por día."""
    if not day_schedules:
        return
    first = sorted(day_schedules, key=lambda d: d.dia_semana)[0]
    shift.hora_entrada = first.hora_entrada
    shift.hora_salida = first.hora_salida
    shift.dias_laborales = sorted(int(d.dia_semana) for d in day_schedules)
