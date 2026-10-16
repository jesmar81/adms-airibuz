import uuid
from datetime import time, date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class ShiftBreakRule(BaseModel):
    id: Optional[str] = None
    nombre: str
    tipo: str = "pausa"  # 'pausa_activa', 'descanso', 'cafe', 'lactancia', 'picnic', 'personalizada'
    hora_inicio: Optional[str] = None  # HH:MM format
    hora_fin: Optional[str] = None    # HH:MM format
    minutos: int = 10
    tolerancia_minutos: int = 0
    es_descontable: bool = False
    es_obligatoria: bool = True
    requiere_checada: bool = False
    dias_aplicables: List[int] = [1, 2, 3, 4, 5]


class ShiftBase(BaseModel):
    nombre: str
    hora_entrada: time
    hora_salida: time
    tolerancia_minutos: int = 10
    retardo_mayor_minutos: int = 30
    dias_laborales: List[int] = [1, 2, 3, 4, 5]
    is_active: bool = True
    hora_inicio_comida: Optional[time] = None
    hora_fin_comida: Optional[time] = None
    minutos_comida: Optional[int] = 60
    comida_descontable: Optional[bool] = True
    salida_automatica: Optional[bool] = False
    hora_inicio_picnic: Optional[time] = None
    hora_fin_picnic: Optional[time] = None
    minutos_picnic: Optional[int] = 10
    picnic_descontable: Optional[bool] = False
    pausas_adicionales: List[ShiftBreakRule] = []


class ShiftCreate(ShiftBase):
    pass


class ShiftUpdate(BaseModel):
    nombre: Optional[str] = None
    hora_entrada: Optional[time] = None
    hora_salida: Optional[time] = None
    tolerancia_minutos: Optional[int] = None
    retardo_mayor_minutos: Optional[int] = None
    dias_laborales: Optional[List[int]] = None
    is_active: Optional[bool] = None
    hora_inicio_comida: Optional[time] = None
    hora_fin_comida: Optional[time] = None
    minutos_comida: Optional[int] = None
    comida_descontable: Optional[bool] = None
    salida_automatica: Optional[bool] = None
    hora_inicio_picnic: Optional[time] = None
    hora_fin_picnic: Optional[time] = None
    minutos_picnic: Optional[int] = None
    picnic_descontable: Optional[bool] = None
    pausas_adicionales: Optional[List[ShiftBreakRule]] = None


class ShiftResponse(ShiftBase):
    id: uuid.UUID
    assigned_employees_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserShiftAssign(BaseModel):
    user_id: uuid.UUID
    shift_id: uuid.UUID
    start_date: date
    end_date: Optional[date] = None
