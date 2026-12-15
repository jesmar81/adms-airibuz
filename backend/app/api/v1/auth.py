from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.permissions import get_effective_permissions
from app.core.security import (
    create_access_token,
    get_password_hash,
    validate_password_strength,
    verify_password,
)
from app.models.user_profile import UserProfileModel
from app.schemas.auth import ChangePasswordRequest, LoginRequest, Token, UserProfile

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/login", response_model=Token)
async def login(credentials: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Autenticación de usuario del sistema contra base de datos con verificación de hash Argon2id.
    Retorna token JWT con claims y permisos del usuario.
    """
    stmt = select(UserProfileModel).where(UserProfileModel.username == credentials.username.strip().lower())
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas (usuario o contraseña no válidos)",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de usuario se encuentra suspendida o inactiva",
        )

    # Actualizar fecha de último acceso
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    effective_perms = get_effective_permissions(user.role, user.permissions, user.is_superadmin)

    profile = UserProfile(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_superadmin=user.is_superadmin,
        can_view_sensitive=user.can_view_sensitive,
        permissions=effective_perms,
        last_login_at=user.last_login_at,
    )

    token = create_access_token(
        subject=profile.username,
        extra_claims={
            "uid": str(profile.id),
            "name": profile.full_name,
            "role": profile.role,
            "is_superadmin": profile.is_superadmin,
            "can_view_sensitive": profile.can_view_sensitive,
        },
    )

    return Token(
        access_token=token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=profile,
    )


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: UserProfile = Depends(get_current_user)):
    """Retorna el perfil del usuario actualmente autenticado con su matriz de permisos calculada."""
    return current_user


@router.post("/change-password", status_code=status.HTTP_200_OK)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: UserProfile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Permite al usuario autenticado cambiar su contraseña, validando la actual y
    verificando la robustez de la nueva antes de cifrarla con Argon2id.
    """
    stmt = select(UserProfileModel).where(UserProfileModel.id == current_user.id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )

    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual proporcionada es incorrecta",
        )

    is_strong, reason = validate_password_strength(payload.new_password)
    if not is_strong:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=reason,
        )

    user.hashed_password = get_password_hash(payload.new_password)
    user.updated_at = datetime.now(timezone.utc)
    await db.commit()

    return {"success": True, "message": "Contraseña actualizada exitosamente con cifrado Argon2id"}
