import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdjustmentCreate(BaseModel):
    tipo_ajuste: str = Field(..., description="Tipo de ajuste: agregar, editar, desactivar")
    attendance_log_id: Optional[uuid.UUID] = Field(None, description="Obligatorio para editar/desactivar, nulo para agregar")
    pin: str = Field(..., description="PIN del empleado")
    fecha_hora_ajuste: datetime = Field(..., description="Fecha y hora de la checada solicitada")
    sentido: int = Field(0, description="0: entrada, 1: salida, 2: salida comida, 3: regreso comida")
    motivo: str = Field(..., min_length=10, description="Motivo detallado de la correccion (minimo 10 caracteres)")
    con_goce_sueldo: bool = Field(False, description="Terminar jornada con permiso con goce: el resto del horario no se descuenta")

    @field_validator("tipo_ajuste")
    @classmethod
    def validate_tipo(cls, v: str) -> str:
        if v not in ("agregar", "editar", "desactivar"):
            raise ValueError("tipo_ajuste debe ser 'agregar', 'editar' o 'desactivar'")
        return v

    @field_validator("attendance_log_id")
    @classmethod
    def validate_log_id_per_tipo(cls, v: Optional[uuid.UUID], info) -> Optional[uuid.UUID]:
        tipo = info.data.get("tipo_ajuste")
        if tipo == "agregar" and v is not None:
            raise ValueError("attendance_log_id debe ser nulo para el tipo 'agregar'")
        if tipo in ("editar", "desactivar") and v is None:
            raise ValueError(f"attendance_log_id es obligatorio para el tipo '{tipo}'")
        return v


class AdjustmentReject(BaseModel):
    motivo_rechazo: str = Field(..., min_length=10, description="Motivo detallado del rechazo")


class AdjustmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo_ajuste: str
    attendance_log_id: Optional[uuid.UUID] = None
    pin: str
    fecha_hora_ajuste: datetime
    sentido: int
    con_goce_sueldo: bool = False

    @field_validator("con_goce_sueldo", mode="before")
    @classmethod
    def _none_is_false(cls, v):
        return bool(v)
    motivo: str
    status: str
    solicitado_por_user_id: uuid.UUID
    fecha_solicitud: datetime
    aprobado_por_user_id: Optional[uuid.UUID] = None
    fecha_aprobacion: Optional[datetime] = None
    motivo_rechazo: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
