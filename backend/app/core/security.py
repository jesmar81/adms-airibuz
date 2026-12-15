import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Tuple, Union
from jose import JWTError, jwt
from passlib.context import CryptContext
from app.core.config import settings

# Contexto de contraseñas usando Argon2id con parámetros endurecidos
pwd_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
    argon2__type="ID",
    argon2__memory_cost=65536,  # 64 MB
    argon2__time_cost=3,        # 3 iteraciones
    argon2__parallelism=4,      # 4 hilos
)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica que una contraseña en texto plano coincida con el hash Argon2 almacenado."""
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    """Genera un hash Argon2id robusto para la contraseña."""
    return pwd_context.hash(password)


def validate_password_strength(password: str) -> Tuple[bool, str]:
    """
    Valida los requisitos de robustez de contraseña de acuerdo a las directrices de ciberseguridad:
    - Longitud mínima de 8 caracteres.
    - Al menos una letra mayúscula.
    - Al menos una letra minúscula.
    - Al menos un número.
    """
    if len(password) < 8:
        return False, "La contraseña debe tener al menos 8 caracteres."
    if not re.search(r"[A-Z]", password):
        return False, "La contraseña debe incluir al menos una letra mayúscula."
    if not re.search(r"[a-z]", password):
        return False, "La contraseña debe incluir al menos una letra minúscula."
    if not re.search(r"[0-9]", password):
        return False, "La contraseña debe incluir al menos un número."
    return True, "Contraseña robusta."


def generate_api_key(prefix: str = "ak_live_") -> Tuple[str, str, str]:
    """
    Genera una Llave API criptográfica para integraciones seguras M2M.
    Retorna tupla: (plain_key, key_prefix, hashed_key_sha256).
    Nota: plain_key solo debe presentarse al usuario una sola vez.
    """
    token_entropy = secrets.token_hex(20)
    plain_key = f"{prefix}{token_entropy}"
    key_prefix = plain_key[:12]
    hashed_key = hashlib.sha256(plain_key.encode("utf-8")).hexdigest()
    return plain_key, key_prefix, hashed_key


def hash_api_key(plain_key: str) -> str:
    """Calcula el hash SHA-256 de una llave API recibida en header."""
    return hashlib.sha256(plain_key.strip().encode("utf-8")).hexdigest()


def create_access_token(
    subject: Union[str, Any],
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[dict] = None,
) -> str:
    """Genera un JSON Web Token (JWT) firmado con algoritmo HS256."""
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode = {
        "sub": str(subject),
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    if extra_claims:
        to_encode.update(extra_claims)

    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str, verify_exp: bool = True) -> Optional[dict]:
    """Decodifica y valida la firma y expiración de un JWT. Retorna el payload o None si es inválido."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": verify_exp},
        )
        return payload
    except JWTError:
        return None
