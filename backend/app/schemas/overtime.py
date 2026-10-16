import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict


class OvertimeCreate(BaseModel):
    biometric_user_id: uuid.UUID
    fecha: date
    horas: Optional[Decimal] = None
    horas_detectadas: Optional[Decimal] = None
    horas_autorizadas: Optional[Decimal] = None
    tipo: Optional[str] = "auto"  # 'auto', 'doble', 'triple'
    status: Optional[str] = "aprobado"  # 'pendiente', 'aprobado'
    motivo: Optional[str] = None


class OvertimeApproval(BaseModel):
    horas_autorizadas: Decimal
    tipo: str = "doble"  # 'doble', 'triple'
    motivo: Optional[str] = None
    action: str = "aprobar"  # 'aprobar', 'rechazar'


class OvertimeResponse(BaseModel):
    id: uuid.UUID
    biometric_user_id: uuid.UUID
    employee_pin: Optional[str] = None
    employee_name: Optional[str] = None
    fecha: date
    horas_detectadas: float
    horas_autorizadas: float
    tipo: str
    status: str
    motivo: Optional[str] = None
    aprobado_por: Optional[str] = None
    aprobado_at: Optional[datetime] = None
    created_at: datetime

    # Advertencias / Cumplimiento LFT México
    lft_warning: Optional[str] = None
    semana_horas_acumuladas: Optional[float] = 0.0
    semana_dias_acumulados: Optional[int] = 0

    model_config = ConfigDict(from_attributes=True)
