from typing import AsyncGenerator, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_async_session
from app.core.security import decode_access_token
from app.schemas.auth import UserProfile

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Inyección de dependencias de sesión de base de datos."""
    async for session in get_async_session():
        yield session


async def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
) -> UserProfile:
    """Valida el token JWT del usuario solicitante."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudieron validar las credenciales de autenticación",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception

    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    username: str = payload.get("sub")
    if username is None:
        raise credentials_exception

    # Perfil sintetizado o consultado de BD
    import uuid
    return UserProfile(
        id=uuid.uuid4(),
        username=username,
        full_name=payload.get("name", "Administrador"),
        role=payload.get("role", "admin"),
    )
