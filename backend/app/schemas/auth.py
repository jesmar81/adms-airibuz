import uuid
from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, model_validator
from app.core.permissions import get_effective_permissions


class LoginRequest(BaseModel):
    username: str
    password: str
    codigo: Optional[str] = Field(None, description="Código de 6 dígitos de la app autenticadora o código de recuperación")


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., description="Contraseña actual del usuario")
    new_password: str = Field(..., min_length=8, description="Nueva contraseña (mínimo 8 caracteres, mayúsculas, minúsculas y números)")


class UserProfile(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: str
    is_active: bool = True
    is_superadmin: bool = False
    can_view_sensitive: bool = False
    permissions: Dict[str, List[str]] = Field(default_factory=dict)
    last_login_at: Optional[datetime] = None
    mfa_activo: bool = False
    mfa_pendiente: bool = False  # administrador que todavía no configura la doble verificación

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def populate_default_permissions(self) -> "UserProfile":
        if not self.permissions:
            self.permissions = get_effective_permissions(
                role=self.role,
                user_permissions=None,
                is_superadmin=self.is_superadmin,
            )
        return self


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfile


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    exp: Optional[int] = None
    role: Optional[str] = None
    is_superadmin: Optional[bool] = None
