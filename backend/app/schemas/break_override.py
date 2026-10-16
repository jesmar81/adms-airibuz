import uuid
from datetime import date, datetime, time
from typing import Optional
from pydantic import BaseModel, ConfigDict


class BreakScheduleOverrideBase(BaseModel):
    biometric_user_id: Optional[uuid.UUID] = None
    shift_id: Optional[uuid.UUID] = None
    fecha: date
    tipo: str = "picnic"  # 'picnic', 'comida', 'pausa_activa', o nombre de pausa personalizada
    pausa_id: Optional[str] = None
    hora_inicio_autorizada: time
    hora_fin_autorizada: time
    minutos_autorizados: Optional[int] = None
    motivo: str
    status: str = "aprobado"  # 'aprobado', 'pendiente', 'rechazado'


class BreakScheduleOverrideCreate(BreakScheduleOverrideBase):
    pass


class BreakScheduleOverrideStatusUpdate(BaseModel):
    status: str  # 'aprobado', 'rechazado'


class BreakScheduleOverrideResponse(BreakScheduleOverrideBase):
    id: uuid.UUID
    autorizado_por: str
    rol_autorizador: str
    aprobado_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    employee_name: Optional[str] = None
    employee_pin: Optional[str] = None
    shift_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
