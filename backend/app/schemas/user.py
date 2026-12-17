import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class BiometricUserBase(BaseModel):
    pin: str
    name: Optional[str] = None
    nombre_reloj: Optional[str] = None
    priv: int = 0
    passwd: Optional[str] = None
    card: Optional[str] = None
    group_no: int = 1
    tz_mask: str = "0001000000000000"
    photo: Optional[str] = None

    # Datos México
    numero_trabajador: Optional[str] = None
    nombres: Optional[str] = None
    apellido_paterno: Optional[str] = None
    apellido_materno: Optional[str] = None

    # Fiscales y Seguridad Social
    curp: Optional[str] = None
    rfc: Optional[str] = None
    puesto: Optional[str] = None
    nss_imss: Optional[str] = None

    # Fechas
    fecha_nacimiento: Optional[date] = None
    fecha_alta: Optional[date] = None
    fecha_baja: Optional[date] = None
    motivo_baja: Optional[int] = None

    # Dirección México
    direccion_calle: Optional[str] = None
    colonia: Optional[str] = None
    codigo_postal: Optional[str] = None
    municipio_alcaldia: Optional[str] = None
    estado: Optional[str] = None

    # Salarios
    salario_diario: Optional[Decimal] = None
    salario_diario_cotizacion: Optional[Decimal] = None
    fecha_ultimo_cambio_salario: Optional[date] = None


class BiometricUserCreate(BiometricUserBase):
    device_id: uuid.UUID


class BiometricUserUpdate(BaseModel):
    name: Optional[str] = None
    nombre_reloj: Optional[str] = None
    priv: Optional[int] = None
    passwd: Optional[str] = None
    card: Optional[str] = None
    group_no: Optional[int] = None
    tz_mask: Optional[str] = None
    is_active: Optional[bool] = None
    photo: Optional[str] = None

    numero_trabajador: Optional[str] = None
    nombres: Optional[str] = None
    apellido_paterno: Optional[str] = None
    apellido_materno: Optional[str] = None
    curp: Optional[str] = None
    rfc: Optional[str] = None
    puesto: Optional[str] = None
    nss_imss: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    fecha_alta: Optional[date] = None
    fecha_baja: Optional[date] = None
    motivo_baja: Optional[int] = None
    direccion_calle: Optional[str] = None
    colonia: Optional[str] = None
    codigo_postal: Optional[str] = None
    municipio_alcaldia: Optional[str] = None
    estado: Optional[str] = None
    salario_diario: Optional[Decimal] = None
    salario_diario_cotizacion: Optional[Decimal] = None
    fecha_ultimo_cambio_salario: Optional[date] = None


class FingerprintEnrollRequest(BaseModel):
    device_id: uuid.UUID
    fid: int = 8  # 0..9 (8 = Anular derecho por defecto)
    retry: int = 3
    overwrite: int = 1


class BiometricUserResponse(BiometricUserBase):
    id: uuid.UUID
    device_id: uuid.UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime
    fingerprints_count: int = 0
    enrolled_fids: List[int] = []
    motivo_baja_label: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserImportRow(BaseModel):
    pin: str
    fila: Optional[int] = None
    nombre_completo: Optional[str] = None
    nombres: Optional[str] = None
    apellido_paterno: Optional[str] = None
    apellido_materno: Optional[str] = None
    numero_trabajador: Optional[str] = None
    fecha_alta: Optional[str] = None
    turno: Optional[str] = None
    salario_diario: Optional[Decimal] = None
    salario_diario_cotizacion: Optional[Decimal] = None
    curp: Optional[str] = None
    rfc: Optional[str] = None
    puesto: Optional[str] = None
    nss_imss: Optional[str] = None
    fecha_nacimiento: Optional[str] = None
    card: Optional[str] = None
    direccion_calle: Optional[str] = None
    colonia: Optional[str] = None
    codigo_postal: Optional[str] = None
    municipio_alcaldia: Optional[str] = None
    estado: Optional[str] = None
    device_id: Optional[uuid.UUID] = None


class UserImportRequest(BaseModel):
    users: List[UserImportRow]
    default_device_id: Optional[uuid.UUID] = None
    mode: str = "upsert"  # "upsert" or "create_only"


class UserImportResultItem(BaseModel):
    pin: str
    name: Optional[str] = None
    action: str  # "creado", "actualizado", "omitido", "error"
    success: bool
    message: str
    fila: Optional[int] = None
    errores: List[str] = []
    avisos: List[str] = []


class UserImportResponse(BaseModel):
    total_procesados: int
    creados: int
    actualizados: int
    errores: int
    detalles: List[UserImportResultItem]
