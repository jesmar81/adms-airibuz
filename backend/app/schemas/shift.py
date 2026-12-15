import uuid
from datetime import time, date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.labor import DayScheduleIn, DayScheduleOut


class ShiftRules(BaseModel):
    """Reglas del turno. El horario (entrada, salida, comida, descanso) se captura por día."""
    nombre: str = Field(..., min_length=2, max_length=100)
    tolerancia_minutos: int = Field(10, ge=0, le=120)
    retardo_mayor_minutos: int = Field(30, ge=0, le=600)
    salida_automatica: bool = False
    is_active: bool = True


class ShiftCreate(ShiftRules):
    dias: List[DayScheduleIn] = Field(..., min_length=1, description="Horario de cada día laboral")
    forzar: bool = False

    @model_validator(mode="after")
    def _unique_days(self):
        d = [x.dia_semana for x in self.dias]
        if len(d) != len(set(d)):
            raise ValueError("Cada día de la semana solo puede capturarse una vez.")
        return self


class ShiftUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=2, max_length=100)
    tolerancia_minutos: Optional[int] = Field(None, ge=0, le=120)
    retardo_mayor_minutos: Optional[int] = Field(None, ge=0, le=600)
    salida_automatica: Optional[bool] = None
    is_active: Optional[bool] = None


class ShiftResponse(ShiftRules):
    id: uuid.UUID
    # Resumen sincronizado del horario por día (solo lectura)
    hora_entrada: time
    hora_salida: time
    dias_laborales: List[int] = []
    dias: List[DayScheduleOut] = []
    efectivo_semanal_minutos: int = 0
    assigned_employees_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserShiftAssign(BaseModel):
    user_id: uuid.UUID
    shift_id: uuid.UUID
    start_date: date
    end_date: Optional[date] = None
