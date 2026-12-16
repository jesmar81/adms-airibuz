"""Utilidades compartidas: turnos con horario por día y sesión simulada del calculador diario."""
import uuid
from datetime import time
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

from app.models.shift import Shift
from app.models.shift_day_schedule import ShiftDaySchedule
from app.services.schedule_resolver import resolve_shift_for_day, sync_shift_summary


def make_shift(entrada=time(8, 0), salida=time(17, 0), dias=(1, 2, 3, 4, 5), tolerancia=10, retardo_mayor=30,
               comida=60, comida_descontable=True, descanso=0, descanso_descontable=False,
               salida_automatica=False, nombre="Turno Prueba", comida_ventana=None):
    """Devuelve (Shift, filas de horario por día) con el mismo horario en todos los `dias`."""
    shift = Shift(id=uuid.uuid4(), nombre=nombre, hora_entrada=entrada, hora_salida=salida,
                  tolerancia_minutos=tolerancia, retardo_mayor_minutos=retardo_mayor,
                  salida_automatica=salida_automatica, dias_laborales=list(dias), is_active=True)
    rows = [
        ShiftDaySchedule(id=uuid.uuid4(), shift_id=shift.id, dia_semana=d, hora_entrada=entrada, hora_salida=salida,
                         minutos_comida=comida, comida_descontable=comida_descontable,
                         hora_inicio_comida=comida_ventana[0] if comida_ventana else None,
                         hora_fin_comida=comida_ventana[1] if comida_ventana else None,
                         minutos_descanso=descanso, descanso_descontable=descanso_descontable)
        for d in dias
    ]
    sync_shift_summary(shift, rows)
    return shift, rows


def view(shift, rows, fecha):
    return resolve_shift_for_day(shift, rows, fecha.isoweekday())


class WorkerSession:
    """
    Sesión simulada para calculate_daily_summary_async. Responde según la tabla consultada y
    guarda en `self.upserted` los parámetros del INSERT ... ON CONFLICT de attendance_summaries.
    """

    def __init__(self, user, shift=None, rows: Optional[List[Any]] = None, punches=None, ot=None,
                 week_ots=None, week_sums=None, holiday=None, incident=None, overrides=None, punch_filter=False):
        self.user, self.shift, self.rows = user, shift, rows or []
        self.punches, self.ot, self.week_ots = punches or [], ot, week_ots
        self.week_sums, self.holiday, self.incident = week_sums or [], holiday, incident
        self.overrides, self.punch_filter = overrides or [], punch_filter
        self.upserted: Dict[str, Any] = {}
        self.added: List[Any] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        pass

    async def flush(self):
        pass

    async def execute(self, stmt):
        s = str(stmt)
        m = MagicMock()
        m.scalar_one_or_none.return_value = None
        m.scalars.return_value.all.return_value = []
        if "INSERT INTO attendance_summaries" in s:
            self.upserted = stmt.compile().params
        elif "FROM shift_day_schedules" in s:
            m.scalars.return_value.all.return_value = self.rows
        elif "FROM attendance_summaries" in s:
            m.scalars.return_value.all.return_value = self.week_sums
        elif "FROM holidays" in s:
            m.scalar_one_or_none.return_value = self.holiday
        elif "FROM biometric_users" in s:
            m.scalars.return_value.all.return_value = [self.user]
        elif "FROM employee_incidents" in s:
            m.scalar_one_or_none.return_value = self.incident
        elif "FROM shifts" in s:
            m.scalar_one_or_none.return_value = self.shift
        elif "FROM attendance_logs" in s:
            logs = self.punches
            if self.punch_filter:
                params = stmt.compile().params
                lo, hi = params.get("punch_time_1"), params.get("punch_time_2")
                logs = [p for p in logs if (lo is None or p.punch_time >= lo) and (hi is None or p.punch_time <= hi)]
            m.scalars.return_value.all.return_value = logs
        elif "FROM break_schedule_overrides" in s:
            m.scalars.return_value.all.return_value = self.overrides
        elif "FROM overtime_authorizations" in s:
            m.scalar_one_or_none.return_value = self.ot
            m.scalars.return_value.all.return_value = self.week_ots if self.week_ots is not None else ([self.ot] if self.ot else [])
        return m
