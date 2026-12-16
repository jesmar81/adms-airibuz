import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict

STATUS_LABELS = {
    0: "Entrada",
    1: "Salida",
    2: "Salida a comer",
    3: "Regreso de comer",
    4: "Entrada Tiempo Extra",
    5: "Salida Tiempo Extra",
    6: "Salida a descanso",
    7: "Regreso de descanso",
}

VERIFY_LABELS = {
    1: "Huella",
    2: "Contraseña",
    3: "Tarjeta RFID",
    15: "Reconocimiento Facial",
}


class AttendanceLogResponse(BaseModel):
    id: uuid.UUID
    pin: str
    employee_name: Optional[str] = None
    punch_time: datetime
    status: int
    status_label: str
    verify_mode: int
    verify_label: str
    device_alias: Optional[str] = None
    processed: bool
    is_manual: bool = False
    manual_reason: Optional[str] = None
    operator: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AttendanceManualCreate(BaseModel):
    pin: str
    punch_time: datetime
    status: int = 0
    manual_reason: str


class AttendanceManualUpdate(BaseModel):
    punch_time: Optional[datetime] = None
    status: Optional[int] = None
    manual_reason: str


class AttendancePunchEvent(BaseModel):
    id: uuid.UUID
    pin: str
    employee_name: Optional[str] = None
    punch_time: datetime
    status: int
    status_label: str
    verify_mode: int
    device_alias: Optional[str] = None
