import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.schemas.auth import LoginRequest, Token, UserProfile

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/login", response_model=Token)
async def login(credentials: LoginRequest):
    """Autenticación de usuario administrador para obtención de JWT."""
    # Validación contra credenciales iniciales de configuración o BD
    is_valid_user = (
        credentials.username == settings.INITIAL_ADMIN_EMAIL
        and credentials.password == settings.INITIAL_ADMIN_PASSWORD
    )

    if not is_valid_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas (usuario o contraseña no válidos)",
            headers={"WWW-Authenticate": "Bearer"},
        )

    profile = UserProfile(
        id=uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6"),
        username=settings.INITIAL_ADMIN_EMAIL,
        full_name="Administrador General",
        role="admin",
    )

    token = create_access_token(
        subject=profile.username,
        extra_claims={"name": profile.full_name, "role": profile.role},
    )

    return Token(
        access_token=token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=profile,
    )


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: UserProfile = Depends(get_current_user)):
    """Retorna el perfil del usuario actualmente autenticado."""
    return current_user
