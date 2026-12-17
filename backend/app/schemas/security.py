import uuid
from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class SystemUserCreate(BaseModel):
    username: str = Field(..., description="Correo electrónico o identificador de acceso")
    password: str = Field(..., min_length=8, description="Contraseña inicial (Argon2)")
    full_name: str = Field(..., min_length=3, description="Nombre completo del usuario")
    role: str = Field(default="consulta", description="Rol del usuario (admin, rh, supervisor, auditor, consulta, custom)")
    is_active: bool = Field(default=True, description="Estado de cuenta activa")
    can_view_sensitive: bool = Field(default=False, description="Permiso de visualización de datos salariales y fiscales")
    permissions: Optional[Dict[str, List[str]]] = Field(default=None, description="Permisos personalizados por sección")


class SystemUserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8)
    is_active: Optional[bool] = None
    can_view_sensitive: Optional[bool] = None
    permissions: Optional[Dict[str, List[str]]] = None


class SystemUserResponse(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: str
    is_active: bool
    is_superadmin: bool
    can_view_sensitive: bool
    permissions: Dict[str, List[str]] = Field(default_factory=dict)
    last_login_at: Optional[datetime] = None
    mfa_activo: bool = False
    bloqueado_hasta: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class APIKeyCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=100, description="Etiqueta identificadora (ej. Conector ERP, Reportes)")
    scopes: Optional[List[str]] = Field(default=None, description="Lista de permisos asignados a esta llave")
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=365, description="Días de vigencia (opcional)")


class APIKeyResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    key_prefix: str
    scopes: Optional[List[str]] = None
    is_active: bool
    expires_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class APIKeyCreatedResponse(APIKeyResponse):
    plain_key: str = Field(..., description="Llave API secreta completa. Guardar inmediatamente ya que no se volverá a mostrar.")


class RoleCatalogResponse(BaseModel):
    sections: List[str]
    actions: List[str]
    roles: Dict[str, Dict[str, List[str]]]
    section_descriptions: Dict[str, str]
