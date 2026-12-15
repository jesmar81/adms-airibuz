import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict
from app.models.device import DeviceStatus


class DeviceBase(BaseModel):
    alias: Optional[str] = None
    timezone: str = "America/Mexico_City"


class DeviceCreate(DeviceBase):
    sn: str
    ip_address: Optional[str] = None


class DeviceUpdate(BaseModel):
    alias: Optional[str] = None
    timezone: Optional[str] = None


class DeviceCommandCreate(BaseModel):
    command_type: str  # REBOOT, CHECK, CLEAR LOG, INFO, etc.
    custom_cmd: Optional[str] = None
    custom_params: Optional[str] = None


class DeviceBlockRequest(BaseModel):
    reason: Optional[str] = "Rechazado por el administrador"


class DeviceResponse(DeviceBase):
    id: uuid.UUID
    sn: str
    ip_address: Optional[str] = None
    firmware: Optional[str] = None
    pushver: Optional[str] = None
    device_name: Optional[str] = None
    mac: Optional[str] = None
    user_count: int
    fp_count: int
    txn_count: int
    last_seen: Optional[datetime] = None
    status: DeviceStatus
    authorization_status: str = "authorized"
    blocked_reason: Optional[str] = None
    authorized_at: Optional[datetime] = None
    blocked_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
