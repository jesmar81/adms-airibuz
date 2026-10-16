import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class FingerprintResponse(BaseModel):
    id: uuid.UUID
    biometric_user_id: uuid.UUID
    fid: int
    size: int
    valid: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
