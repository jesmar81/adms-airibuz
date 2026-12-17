from datetime import datetime, timezone
from typing import Optional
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
from app.services import mfa
from app.schemas.auth import ChangePasswordRequest, LoginRequest, Token, UserProfile
from pydantic import BaseModel

router = APIRouter(prefix="/auth", tags=["Autenticación"])
_HASH_SEÑUELO = get_password_hash("señuelo-para-igualar-tiempos")
CLAVE_DE_EJEMPLO = "PasswordSeguro123!"  # la que siembra la migración 0015; nunca se acepta en producción


def perfil(user: UserProfileModel) -> UserProfile:
    return UserProfile(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_superadmin=user.is_superadmin,
        can_view_sensitive=user.can_view_sensitive,
        permissions=get_effective_permissions(user.role, user.permissions, user.is_superadmin),
        last_login_at=user.last_login_at,
        mfa_activo=user.mfa_activo,
        mfa_pendiente=mfa.pendiente_configurar(user),
    )


def sesion(user: UserProfileModel, con_mfa: bool) -> Token:
    """Token de sesión. El claim `mfa` dice si se entró con segundo factor (lo exige get_current_user)."""
    profile = perfil(user)
    token = create_access_token(
        subject=profile.username,
        extra_claims={
            "uid": str(profile.id),
            "name": profile.full_name,
            "role": profile.role,
            "is_superadmin": profile.is_superadmin,
            "can_view_sensitive": profile.can_view_sensitive,
            "mfa": con_mfa,
        },
    )
    return Token(access_token=token, token_type="bearer", expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, user=profile)


CREDENCIALES_INVALIDAS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Credenciales incorrectas (usuario o contraseña no válidos)",
    headers={"WWW-Authenticate": "Bearer"},
)


@router.post("/login", response_model=Token)
async def login(credentials: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Usuario + contraseña (Argon2id) y, si la cuenta tiene doble verificación, el código de la app.
    Sin código responde 401 con detail "mfa_requerido" para que la pantalla lo pida.
    5 intentos fallidos (contraseña o código) bloquean la cuenta 15 minutos.
    """
    stmt = select(UserProfileModel).where(UserProfileModel.username == credentials.username.strip().lower())
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        verify_password(credentials.password, _HASH_SEÑUELO)  # mismo tiempo de respuesta exista o no la cuenta
        raise CREDENCIALES_INVALIDAS

    faltan = mfa.bloqueado(user)
    if faltan:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Cuenta bloqueada por intentos fallidos. Intenta de nuevo en {faltan} min.")

    if not verify_password(credentials.password, user.hashed_password):
        mfa.registrar_fallo(user)
        await db.commit()
        raise CREDENCIALES_INVALIDAS

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de usuario se encuentra suspendida o inactiva",
        )

    if settings.es_produccion and credentials.password == CLAVE_DE_EJEMPLO:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta tiene la contraseña de ejemplo. Crea el administrador con scripts/crear_admin.py.",
        )

    if user.mfa_activo:
        if not (credentials.codigo or "").strip():
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="mfa_requerido")
        if not mfa.verificar(user, credentials.codigo):
            mfa.registrar_fallo(user)
            await db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código de verificación incorrecto o ya usado.")

    mfa.registrar_exito(user)
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    return sesion(user, con_mfa=user.mfa_activo)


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


# =========================================================================
# DOBLE VERIFICACIÓN (Google Authenticator)
# =========================================================================
class MfaPassword(BaseModel):
    password: str
    codigo: Optional[str] = None


class MfaCodigo(BaseModel):
    codigo: str


async def _yo(db: AsyncSession, current_user: UserProfile) -> UserProfileModel:
    if current_user.username.startswith("apikey:"):
        raise HTTPException(status_code=403, detail="La doble verificación se configura con sesión de usuario, no con llave API.")
    user = await db.get(UserProfileModel, current_user.id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return user


@router.get("/2fa")
async def mfa_estado(current_user: UserProfile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return mfa.estado(await _yo(db, current_user))


@router.post("/2fa/iniciar")
async def mfa_iniciar(body: MfaPassword, current_user: UserProfile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Genera la semilla y el QR para escanear con Google Authenticator. No se activa hasta confirmar un código."""
    user = await _yo(db, current_user)
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="La contraseña no es correcta.")
    if user.mfa_activo and not mfa.verificar(user, body.codigo or ""):
        raise HTTPException(status_code=400, detail="Para cambiar de celular escribe también un código de la app actual (o uno de recuperación).")
    semilla, uri, svg = mfa.nueva_semilla(user)
    await db.commit()
    return {"semilla": semilla, "uri": uri, "qr_svg": svg, "emisor": settings.MFA_EMISOR, "cuenta": user.username}


@router.post("/2fa/activar")
async def mfa_activar(body: MfaCodigo, current_user: UserProfile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Confirma con el primer código de la app. Devuelve los códigos de recuperación (una sola vez) y una sesión nueva."""
    user = await _yo(db, current_user)
    if not user.mfa_secreto:
        raise HTTPException(status_code=409, detail="Primero genera el código QR.")
    codigos = mfa.activar(user, body.codigo)
    if codigos is None:
        await db.rollback()
        raise HTTPException(status_code=400, detail="El código no coincide. Revisa que la hora del celular sea automática y escribe el código actual.")
    await db.commit()
    await db.refresh(user)
    return {"codigos_recuperacion": codigos, "sesion": sesion(user, con_mfa=True)}


@router.post("/2fa/recuperacion")
async def mfa_regenerar(body: MfaCodigo, current_user: UserProfile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Genera 10 códigos de recuperación nuevos (los anteriores dejan de servir)."""
    user = await _yo(db, current_user)
    if not user.mfa_activo or not mfa.verificar_totp(user, body.codigo):
        raise HTTPException(status_code=400, detail="Código de la app incorrecto.")
    codigos = mfa.nuevos_codigos_recuperacion(user)
    await db.commit()
    return {"codigos_recuperacion": codigos}


@router.post("/2fa/desactivar")
async def mfa_desactivar(body: MfaPassword, current_user: UserProfile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    user = await _yo(db, current_user)
    if mfa.requerido(user):
        raise HTTPException(status_code=409, detail="Los administradores deben tener doble verificación; solo se puede cambiar de celular.")
    if not verify_password(body.password, user.hashed_password) or not mfa.verificar(user, body.codigo or ""):
        raise HTTPException(status_code=400, detail="Contraseña o código incorrecto.")
    mfa.desactivar(user)
    await db.commit()
    return {"ok": True}
