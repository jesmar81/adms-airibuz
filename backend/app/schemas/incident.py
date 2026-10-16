import uuid
from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, model_validator


class IncidentCatalogItem(BaseModel):
    codigo: str
    nombre: str
    categoria: str
    es_default: bool
    descripcion: str
    con_goce_sueldo: bool
    descuenta_septimo_dia: bool
    es_incapacidad: bool
    requiere_folio_imss: bool
    ramo_seguro_default: Optional[str] = None
    porcentaje_subsidio: Optional[int] = None
    codigo_contpaqi: str
    codigo_noi: str


class EmployeeIncidentBase(BaseModel):
    biometric_user_id: uuid.UUID
    tipo_incidencia: str
    fecha_inicio: date
    fecha_fin: date
    numero_incapacidad_imss: Optional[str] = None
    ramo_seguro: Optional[str] = None
    control_incapacidad: Optional[str] = None
    porcentaje_subsidio: Optional[int] = None
    con_goce_sueldo: Optional[bool] = None
    descuenta_septimo_dia: Optional[bool] = None
    motivo: str
    diagnostico: Optional[str] = None
    observaciones: Optional[str] = None
    status: str = "aprobado"


class EmployeeIncidentCreate(EmployeeIncidentBase):
    @model_validator(mode="after")
    def validate_incapacidad_folio(self):
        # Si es una incidencia de tipo incapacidad, el folio IMSS es estrictamente obligatorio
        if self.tipo_incidencia.startswith("incapacidad"):
            if not self.numero_incapacidad_imss or not self.numero_incapacidad_imss.strip():
                raise ValueError(
                    "El Número de Incapacidad del IMSS (Folio oficial) es obligatorio para registrar incapacidades laborales o generales."
                )
        if self.fecha_fin < self.fecha_inicio:
            raise ValueError("La fecha fin no puede ser anterior a la fecha de inicio.")
        return self


class EmployeeIncidentUpdate(BaseModel):
    tipo_incidencia: Optional[str] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    numero_incapacidad_imss: Optional[str] = None
    ramo_seguro: Optional[str] = None
    control_incapacidad: Optional[str] = None
    porcentaje_subsidio: Optional[int] = None
    con_goce_sueldo: Optional[bool] = None
    descuenta_septimo_dia: Optional[bool] = None
    motivo: Optional[str] = None
    diagnostico: Optional[str] = None
    observaciones: Optional[str] = None
    status: Optional[str] = None


class EmployeeIncidentResponse(EmployeeIncidentBase):
    id: uuid.UUID
    employee_pin: str
    employee_name: Optional[str] = None
    dias_duracion: int
    registrado_por: str
    aprobado_por: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
