"""
Doble verificación con códigos TOTP de 6 dígitos (RFC 6238): Google Authenticator, Microsoft Authenticator,
Authy, etc.

- La semilla se guarda cifrada (AES-256-GCM con AES_SECRET_KEY), nunca en claro.
- Un código se acepta en su intervalo de 30 s y uno antes o después (reloj del celular desfasado), pero
  nunca dos veces: se guarda el último intervalo usado.
- 10 códigos de recuperación de un solo uso (por si se pierde el celular); se guardan como hash.
- Bloqueo: LOGIN_MAX_FALLIDOS intentos fallidos (contraseña o código) bloquean la cuenta LOGIN_BLOQUEO_MINUTOS.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import pyotp
import segno

from app.core.config import settings
from app.core.crypto import decrypt_template, encrypt_template
from app.models.user_profile import UserProfileModel

ROLES_ADMIN = {"admin", "superadmin"}
PASO = 30
N_RECUPERACION = 10


def requerido(u: UserProfileModel) -> bool:
    """Los administradores deben tener doble verificación (configurable)."""
    return settings.MFA_OBLIGATORIO_ADMIN and (u.is_superadmin or u.role in ROLES_ADMIN)


def pendiente_configurar(u: UserProfileModel) -> bool:
    return requerido(u) and not u.mfa_activo


# ----------------------------------------------------------------------------- semilla y QR
def nueva_semilla(u: UserProfileModel) -> Tuple[str, str, str]:
    """Genera una semilla nueva (aún no activa). Devuelve (semilla base32, uri otpauth, QR en SVG)."""
    semilla = pyotp.random_base32()
    u.mfa_secreto = encrypt_template(semilla)
    u.mfa_activo = False
    u.mfa_ultimo_paso = None
    uri = pyotp.TOTP(semilla).provisioning_uri(name=u.username, issuer_name=settings.MFA_EMISOR)
    svg = segno.make(uri, error="m").svg_inline(scale=5, border=2, dark="#000", light="#fff")
    return semilla, uri, svg


def _semilla(u: UserProfileModel) -> Optional[str]:
    if not u.mfa_secreto:
        return None
    try:
        return decrypt_template(u.mfa_secreto)
    except Exception:
        return None


def _limpio(codigo: str) -> str:
    return "".join(ch for ch in (codigo or "") if ch.isalnum()).lower()


def verificar_totp(u: UserProfileModel, codigo: str, ahora: Optional[float] = None) -> bool:
    """True si el código de 6 dígitos es válido y no se había usado. Marca el intervalo como usado."""
    semilla = _semilla(u)
    codigo = _limpio(codigo)
    if not semilla or len(codigo) != 6 or not codigo.isdigit():
        return False
    t = time.time() if ahora is None else ahora
    totp = pyotp.TOTP(semilla)
    paso_actual = int(t // PASO)
    for d in (0, -1, 1):
        paso = paso_actual + d
        if hmac.compare_digest(totp.at(paso * PASO), codigo):
            if u.mfa_ultimo_paso is not None and paso <= u.mfa_ultimo_paso:
                return False  # ya usado (repetición)
            u.mfa_ultimo_paso = paso
            return True
    return False


# ----------------------------------------------------------------------------- recuperación
def _hash(codigo: str) -> str:
    return hashlib.sha256(_limpio(codigo).encode()).hexdigest()


def nuevos_codigos_recuperacion(u: UserProfileModel) -> List[str]:
    """10 códigos de 10 caracteres (xxxxx-xxxxx). Se muestran una sola vez; se guarda solo su hash."""
    alfabeto = "abcdefghjkmnpqrstuvwxyz23456789"  # sin 0/o/1/l/i para que no se confundan al teclear
    codigos = ["".join(secrets.choice(alfabeto) for _ in range(10)) for _ in range(N_RECUPERACION)]
    u.mfa_recuperacion = [_hash(c) for c in codigos]
    return [f"{c[:5]}-{c[5:]}" for c in codigos]


def usar_codigo_recuperacion(u: UserProfileModel, codigo: str) -> bool:
    h = _hash(codigo)
    restantes = list(u.mfa_recuperacion or [])
    for i, guardado in enumerate(restantes):
        if hmac.compare_digest(guardado, h):
            del restantes[i]
            u.mfa_recuperacion = restantes
            return True
    return False


def verificar(u: UserProfileModel, codigo: str) -> bool:
    """Código de la app (6 dígitos) o código de recuperación."""
    c = _limpio(codigo)
    if len(c) == 6 and c.isdigit():
        return verificar_totp(u, c)
    return len(c) == 10 and usar_codigo_recuperacion(u, c)


def activar(u: UserProfileModel, codigo: str) -> Optional[List[str]]:
    """Confirma la semilla con un código de la app. Devuelve los códigos de recuperación o None."""
    if not verificar_totp(u, codigo):
        return None
    u.mfa_activo = True
    u.mfa_activado_at = datetime.now(timezone.utc)
    return nuevos_codigos_recuperacion(u)


def desactivar(u: UserProfileModel) -> None:
    u.mfa_secreto = None
    u.mfa_activo = False
    u.mfa_activado_at = None
    u.mfa_ultimo_paso = None
    u.mfa_recuperacion = None


# ----------------------------------------------------------------------------- bloqueo por intentos
def bloqueado(u: UserProfileModel, ahora: Optional[datetime] = None) -> Optional[int]:
    """Minutos que faltan de bloqueo, o None si no está bloqueada."""
    ahora = ahora or datetime.now(timezone.utc)
    if u.bloqueado_hasta and u.bloqueado_hasta > ahora:
        return max(1, int((u.bloqueado_hasta - ahora).total_seconds() // 60) + 1)
    return None


def registrar_fallo(u: UserProfileModel, ahora: Optional[datetime] = None) -> None:
    ahora = ahora or datetime.now(timezone.utc)
    u.login_fallidos = (u.login_fallidos or 0) + 1
    if u.login_fallidos >= settings.LOGIN_MAX_FALLIDOS:
        u.bloqueado_hasta = ahora + timedelta(minutes=settings.LOGIN_BLOQUEO_MINUTOS)
        u.login_fallidos = 0


def registrar_exito(u: UserProfileModel) -> None:
    u.login_fallidos = 0
    u.bloqueado_hasta = None


def estado(u: UserProfileModel) -> dict:
    return {
        "activo": u.mfa_activo,
        "requerido": requerido(u),
        "activado_at": u.mfa_activado_at.isoformat() if u.mfa_activado_at else None,
        "codigos_recuperacion_restantes": len(u.mfa_recuperacion or []),
    }
