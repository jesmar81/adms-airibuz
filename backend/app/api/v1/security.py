import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_permission
from app.core.permissions import (
    ACTIONS,
    DEFAULT_ROLE_PERMISSIONS,
    SECTION_DESCRIPTIONS,
    SECTIONS,
    get_effective_permissions,
)
from app.core.security import (
    generate_api_key,
    get_password_hash,
    validate_password_strength,
)
from app.models.api_key import APIKeyModel
from app.models.user_profile import UserProfileModel
from app.schemas.auth import UserProfile
from app.schemas.security import (
    APIKeyCreate,
    APIKeyCreatedResponse,
    APIKeyResponse,
    RoleCatalogResponse,
    SystemUserCreate,
    SystemUserResponse,
    SystemUserUpdate,
)

router = APIRouter(prefix="/security", tags=["Seguridad y Control de Accesos"])


@router.get("/roles", response_model=RoleCatalogResponse)
async def get_roles_catalog(
    current_user: UserProfile = Depends(require_permission("security", "read")),
):
    """Retorna el catálogo oficial de secciones, acciones y matrices de permisos por defecto."""
    return RoleCatalogResponse(
        sections=SECTIONS,
        actions=ACTIONS,
        roles=DEFAULT_ROLE_PERMISSIONS,
        section_descriptions=SECTION_DESCRIPTIONS,
    )


# =========================================================================
# GESTIÓN DE USUARIOS DEL SISTEMA (RBAC)
# =========================================================================

@router.get("/users", response_model=List[SystemUserResponse])
async def list_system_users(
    search: Optional[str] = Query(None, description="Búsqueda por usuario o nombre"),
    role: Optional[str] = Query(None, description="Filtrar por rol"),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "read")),
):
    """Lista todos los usuarios administradores y operadores del sistema."""
    stmt = select(UserProfileModel).order_by(UserProfileModel.created_at.desc())
    if role:
        stmt = stmt.where(UserProfileModel.role == role)
    if search:
        term = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            UserProfileModel.username.ilike(term) | UserProfileModel.full_name.ilike(term)
        )

    res = await db.execute(stmt)
    users = res.scalars().all()

    output = []
    for u in users:
        effective = get_effective_permissions(u.role, u.permissions, u.is_superadmin)
        output.append(
            SystemUserResponse(
                id=u.id,
                username=u.username,
                full_name=u.full_name,
                role=u.role,
                is_active=u.is_active,
                is_superadmin=u.is_superadmin,
                can_view_sensitive=u.can_view_sensitive,
                permissions=effective,
                last_login_at=u.last_login_at,
                mfa_activo=u.mfa_activo,
                bloqueado_hasta=u.bloqueado_hasta,
                created_at=u.created_at,
                updated_at=u.updated_at,
            )
        )
    return output


@router.post("/users", response_model=SystemUserResponse, status_code=status.HTTP_201_CREATED)
async def create_system_user(
    payload: SystemUserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "create")),
):
    """Crea un nuevo usuario del sistema con contraseña cifrada bajo Argon2id."""
    clean_username = payload.username.strip().lower()

    # Validar que no exista el nombre de usuario
    stmt = select(UserProfileModel).where(UserProfileModel.username == clean_username)
    res = await db.execute(stmt)
    if res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un usuario registrado con el correo/usuario '{clean_username}'",
        )

    # Validar robustez de contraseña
    is_strong, reason = validate_password_strength(payload.password)
    if not is_strong:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=reason,
        )

    # Solo superadmin puede crear superadmins
    is_superadmin = False
    if payload.role == "superadmin":
        if not current_user.is_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo un superadministrador puede otorgar el rol 'superadmin'",
            )
        is_superadmin = True

    new_user = UserProfileModel(
        id=uuid.uuid4(),
        username=clean_username,
        full_name=payload.full_name.strip(),
        role=payload.role,
        hashed_password=get_password_hash(payload.password),
        is_active=payload.is_active,
        is_superadmin=is_superadmin,
        can_view_sensitive=payload.can_view_sensitive or is_superadmin,
        permissions=payload.permissions,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    effective = get_effective_permissions(new_user.role, new_user.permissions, new_user.is_superadmin)

    return SystemUserResponse(
        id=new_user.id,
        username=new_user.username,
        full_name=new_user.full_name,
        role=new_user.role,
        is_active=new_user.is_active,
        is_superadmin=new_user.is_superadmin,
        can_view_sensitive=new_user.can_view_sensitive,
        permissions=effective,
        last_login_at=None,
        created_at=new_user.created_at,
        updated_at=new_user.updated_at,
    )


@router.patch("/users/{user_id}", response_model=SystemUserResponse)
async def update_system_user(
    user_id: uuid.UUID,
    payload: SystemUserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "update")),
):
    """Actualiza los datos, rol, estado o permisos de un usuario del sistema."""
    stmt = select(UserProfileModel).where(UserProfileModel.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )

    # Solo superadmin puede modificar a otro superadmin o cambiar el rol a superadmin
    if (user.is_superadmin or payload.role == "superadmin") and not current_user.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren privilegios de superadministrador para modificar esta cuenta.",
        )

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
        if payload.role == "superadmin":
            user.is_superadmin = True
        elif user.is_superadmin and payload.role != "superadmin":
            user.is_superadmin = False
    if payload.is_active is not None:
        # Prevenir auto-desactivación del propio usuario autenticado
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puede suspender su propia cuenta de usuario en sesión.",
            )
        user.is_active = payload.is_active
    if payload.can_view_sensitive is not None:
        user.can_view_sensitive = payload.can_view_sensitive
    if payload.permissions is not None:
        user.permissions = payload.permissions
    if payload.password:
        is_strong, reason = validate_password_strength(payload.password)
        if not is_strong:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)
        user.hashed_password = get_password_hash(payload.password)

    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    effective = get_effective_permissions(user.role, user.permissions, user.is_superadmin)

    return SystemUserResponse(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_superadmin=user.is_superadmin,
        can_view_sensitive=user.can_view_sensitive,
        permissions=effective,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_200_OK)
async def delete_system_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "delete")),
):
    """Elimina permanentemente un usuario del sistema."""
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puede eliminar su propia cuenta de usuario.",
        )

    stmt = select(UserProfileModel).where(UserProfileModel.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if user.is_superadmin and not current_user.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tiene autorización para eliminar una cuenta superadministradora.",
        )

    await db.delete(user)
    await db.commit()
    return {"success": True, "message": f"Usuario '{user.username}' eliminado exitosamente"}


@router.post("/users/{user_id}/2fa/restablecer", status_code=status.HTTP_200_OK)
async def reset_user_mfa(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "update")),
):
    """
    Quita la doble verificación de otra cuenta (celular perdido y sin códigos de recuperación). Si la cuenta es
    de administrador, en su siguiente inicio de sesión tendrá que configurarla de nuevo. También la desbloquea.
    """
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="No puede restablecer su propia doble verificación; pídaselo a otro administrador.")
    user = await db.get(UserProfileModel, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")
    if user.is_superadmin and not current_user.is_superadmin:
        raise HTTPException(status_code=403, detail="Solo un superadministrador puede restablecer a otro superadministrador.")
    from app.services import mfa

    mfa.desactivar(user)
    mfa.registrar_exito(user)
    await db.commit()
    return {"success": True, "message": f"Doble verificación de '{user.username}' restablecida."}


# =========================================================================
# GESTIÓN DE LLAVES API CRIPTOGRÁFICAS (M2M)
# =========================================================================

@router.get("/api-keys", response_model=List[APIKeyResponse])
async def list_api_keys(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "read")),
):
    """Lista las llaves API registradas con sus prefijos y scopes asignados."""
    stmt = select(APIKeyModel).order_by(APIKeyModel.created_at.desc())
    if not current_user.is_superadmin:
        stmt = stmt.where(APIKeyModel.user_id == current_user.id)

    res = await db.execute(stmt)
    keys = res.scalars().all()
    return keys


@router.post("/api-keys", response_model=APIKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: APIKeyCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "create")),
):
    """
    Genera una nueva Llave API criptográfica para uso en integraciones seguras.
    ATENCIÓN: 'plain_key' se entrega una única vez en esta respuesta.
    """
    plain_key, key_prefix, hashed_key = generate_api_key()

    expires_at = None
    if payload.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)

    key_record = APIKeyModel(
        id=uuid.uuid4(),
        user_id=current_user.id,
        name=payload.name.strip(),
        key_prefix=key_prefix,
        hashed_key=hashed_key,
        scopes=payload.scopes,
        is_active=True,
        expires_at=expires_at,
        last_used_at=None,
        created_at=datetime.now(timezone.utc),
    )

    db.add(key_record)
    await db.commit()
    await db.refresh(key_record)

    return APIKeyCreatedResponse(
        id=key_record.id,
        user_id=key_record.user_id,
        name=key_record.name,
        key_prefix=key_record.key_prefix,
        scopes=key_record.scopes,
        is_active=key_record.is_active,
        expires_at=key_record.expires_at,
        last_used_at=key_record.last_used_at,
        created_at=key_record.created_at,
        plain_key=plain_key,
    )


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_200_OK)
async def revoke_api_key(
    key_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("security", "delete")),
):
    """Revoca inmediatamente una Llave API impidiendo futuros llamados de autenticación."""
    stmt = select(APIKeyModel).where(APIKeyModel.id == key_id)
    if not current_user.is_superadmin:
        stmt = stmt.where(APIKeyModel.user_id == current_user.id)

    res = await db.execute(stmt)
    key_record = res.scalar_one_or_none()

    if not key_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Llave API no encontrada")

    await db.delete(key_record)
    await db.commit()
    return {"success": True, "message": f"Llave API '{key_record.name}' ({key_record.key_prefix}...) revocada exitosamente"}
