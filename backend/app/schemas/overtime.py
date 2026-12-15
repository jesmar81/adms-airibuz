import uuid
from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class OvertimeCreate(BaseModel):
    biometric_user_id: uuid.UUID
    fecha: date
    minutos: int = Field(..., gt=0, le=720, description="Minutos de tiempo extra")
    tipo: Literal["doble", "triple"] = "doble"  # 'triple' fuerza la clasificación; 'doble' = según topes legales
    status: Literal["pendiente", "aprobado"] = "aprobado"
    motivo: Optional[str] = None


class OvertimeApproval(BaseModel):
    action: Literal["aprobar", "rechazar"] = "aprobar"
    minutos_autorizados: Optional[int] = Field(None, gt=0, le=720)
    tipo: Literal["doble", "triple"] = "doble"
    motivo: Optional[str] = None


class OvertimeResponse(BaseModel):
    id: uuid.UUID
    biometric_user_id: uuid.UUID
    employee_pin: Optional[str] = None
    employee_name: Optional[str] = None
    fecha: date
    minutos_detectados: int
    minutos_autorizados: int
    tipo: str
    status: str
    motivo: Optional[str] = None
    aprobado_por: Optional[str] = None
    aprobado_at: Optional[datetime] = None
    created_at: datetime
    lft_warning: Optional[str] = None
    semana_minutos_acumulados: int = 0
    semana_dias_acumulados: int = 0

    model_config = ConfigDict(from_attributes=True)
