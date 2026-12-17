from datetime import datetime, timezone
from typing import AsyncGenerator, Callable, List, Optional
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_async_session
from app.core.permissions import get_effective_permissions, has_permission
from app.core.security import decode_access_token, hash_api_key
from app.models.api_key import APIKeyModel
from app.models.user_profile import UserProfileModel
from app.schemas.auth import UserProfile

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Inyección de dependencias de sesión de base de datos."""
    async for session in get_async_session():
        yield session


async def _bind_actor_safe(db, profile) -> None:
    try:
        from app.core.database import bind_actor
        if isinstance(db, AsyncSession):
            await bind_actor(db, f"{profile.username}")
    except Exception:  # nunca bloquear la autenticación por la bitácora
        pass


# Rutas que un administrador sin doble verificación configurada sí puede usar (para configurarla).
RUTAS_SIN_MFA = ("/api/v1/auth/",)


async def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """
    Valida la identidad del solicitante mediante:
    1. Llave API en header 'X-API-Key' (para integraciones M2M/scripts).
    2. Token JWT en header 'Authorization: Bearer <token>' (para usuarios web).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudieron validar las credenciales de autenticación",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. Autenticación con Llave API
    if x_api_key and x_api_key.strip():
        hashed = hash_api_key(x_api_key.strip())
        stmt = (
            select(APIKeyModel)
            .options(selectinload(APIKeyModel.user))
            .where(APIKeyModel.hashed_key == hashed, APIKeyModel.is_active == True)
        )
        res = await db.execute(stmt)
        key_record = res.scalar_one_or_none()

        if not key_record or not key_record.user or not key_record.user.is_active:
            raise credentials_exception

        now_utc = datetime.now(timezone.utc)
        if key_record.expires_at and key_record.expires_at < now_utc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="La Llave API proporcionada ha expirado",
            )

        # Registrar último uso
        key_record.last_used_at = now_utc
        await db.commit()

        user = key_record.user
        effective = get_effective_permissions(user.role, user.permissions, user.is_superadmin)

        # Si la llave restringe scopes específicos, acotar permisos
        if key_record.scopes:
            scoped_permissions = {}
            for scope in key_record.scopes:
                if ":" in scope:
                    sec, act = scope.split(":", 1)
                    if sec in effective and act in effective[sec]:
                        scoped_permissions.setdefault(sec, []).append(act)
            effective = scoped_permissions

        _profile = UserProfile(
            id=user.id,
            username=f"apikey:{key_record.name} ({user.username})",
            full_name=f"API Key: {key_record.name}",
            role=user.role,
            is_active=True,
            is_superadmin=user.is_superadmin and (not key_record.scopes),
            can_view_sensitive=user.can_view_sensitive,
            permissions=effective,
            last_login_at=key_record.last_used_at,
        )
        await _bind_actor_safe(db, _profile)
        return _profile

    # 2. Autenticación con Token JWT Bearer
    if not token:
        raise credentials_exception

    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    username: str = payload.get("sub")
    if not username:
        raise credentials_exception

    stmt = select(UserProfileModel).where(UserProfileModel.username == username)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de usuario se encuentra suspendida o inactiva",
        )

    from app.services import mfa as _mfa

    # Sesión abierta antes de activar la doble verificación: ya no vale.
    if user.mfa_activo and not payload.get("mfa"):
        raise credentials_exception
    # Administrador que todavía no configura la doble verificación: solo puede ir a configurarla.
    pendiente = _mfa.pendiente_configurar(user)
    if pendiente and not request.url.path.startswith(RUTAS_SIN_MFA):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="mfa_configuracion_requerida")

    effective = get_effective_permissions(user.role, user.permissions, user.is_superadmin)

    _profile = UserProfile(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_superadmin=user.is_superadmin,
        can_view_sensitive=user.can_view_sensitive,
        permissions=effective,
        last_login_at=user.last_login_at,
        mfa_activo=user.mfa_activo,
        mfa_pendiente=pendiente,
    )
    await _bind_actor_safe(db, _profile)
    return _profile


async def get_optional_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> Optional[UserProfile]:
    """Retorna el usuario si las credenciales son válidas, o None sin lanzar excepción 401."""
    try:
        return await get_current_user(request=request, token=token, x_api_key=x_api_key, db=db)
    except HTTPException:
        return None


def require_permission(section: str, action: str) -> Callable:
    """
    Inyector de dependencias declarativo para proteger rutas según sección y acción:
    Ejemplo: @router.post("/employees", dependencies=[Depends(require_permission("employees", "create"))])
    """
    async def permission_checker(current_user: UserProfile = Depends(get_current_user)) -> UserProfile:
        if not has_permission(current_user.permissions, current_user.is_superadmin, section, action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso denegado: Se requiere permiso '{action}' en la sección '{section}'.",
            )
        return current_user

    return permission_checker


def require_role(allowed_roles: List[str]) -> Callable:
    """
    Inyector de dependencias que valida si el usuario pertenece a uno de los roles permitidos.
    Superadmin tiene bypass automático.
    """
    async def role_checker(current_user: UserProfile = Depends(get_current_user)) -> UserProfile:
        if current_user.is_superadmin:
            return current_user
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso denegado: El rol '{current_user.role}' no cuenta con privilegios para esta operación.",
            )
        return current_user

    return role_checker


async def require_sensitive_data(current_user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Verifica que el usuario tenga privilegios para consultar o modificar datos fiscales y salarios."""
    if current_user.is_superadmin or current_user.can_view_sensitive or current_user.role in ["superadmin", "admin"]:
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Acceso denegado: No cuenta con autorización para visualizar información confidencial de nómina.",
    )
