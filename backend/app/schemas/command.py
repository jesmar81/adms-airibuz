import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict
from app.models.command import CommandState


class DeviceCommandResponse(BaseModel):
    id: uuid.UUID
    cmd_id: int
    device_id: uuid.UUID
    cmd_text: str
    state: CommandState
    return_code: Optional[int] = None
    response_payload: Optional[str] = None
    sent_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
