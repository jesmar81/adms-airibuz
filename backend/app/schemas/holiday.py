import uuid
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class HolidayBase(BaseModel):
    fecha: date
    nombre: str
    tipo: str = "oficial_lft"  # 'oficial_lft', 'empresa', 'otro'
    con_goce_sueldo: bool = True
    requiere_checada: bool = False
    descripcion: Optional[str] = None


class HolidayCreate(HolidayBase):
    pass


class HolidayUpdate(BaseModel):
    fecha: Optional[date] = None
    nombre: Optional[str] = None
    tipo: Optional[str] = None
    con_goce_sueldo: Optional[bool] = None
    requiere_checada: Optional[bool] = None
    descripcion: Optional[str] = None


class HolidayResponse(HolidayBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
