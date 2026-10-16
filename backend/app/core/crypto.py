import base64
import os
from typing import Optional
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from app.core.config import settings


class CryptoError(Exception):
    """Excepción base para errores de cifrado/descifrado biométrico."""
    pass


def _get_aes_key() -> bytes:
    """Obtiene y valida la clave simétrica de 32 bytes (256 bits) para AES-GCM."""
    raw_key = settings.AES_SECRET_KEY.strip()
    try:
        key_bytes = bytes.fromhex(raw_key)
    except ValueError as e:
        raise CryptoError(f"AES_SECRET_KEY no tiene formato hexadecimal válido: {e}")

    if len(key_bytes) != 32:
        raise CryptoError(
            f"AES_SECRET_KEY debe tener exactamente 32 bytes (64 caracteres hex), longitud actual: {len(key_bytes)} bytes."
        )
    return key_bytes


def encrypt_template(template_str: str, key_override: Optional[bytes] = None) -> str:
    """
    Cifra una plantilla biométrica ZKTeco (TMP) usando AES-256-GCM con un nonce/IV único de 12 bytes.
    Retorna una cadena codificada en Base64 con el formato binario:
    [12 bytes Nonce/IV] + [Ciphertext + 16 bytes Auth Tag].
    """
    if not template_str:
        return ""

    key = key_override or _get_aes_key()
    aesgcm = AESGCM(key)

    # Generar Nonce / IV aleatorio de 96 bits (12 bytes) recomendado para AES-GCM
    nonce = os.urandom(12)
    plaintext = template_str.encode("utf-8")

    # AESGCM.encrypt concatena automáticamente el authentication tag (16 bytes) al final del ciphertext
    ciphertext_and_tag = aesgcm.encrypt(nonce, plaintext, None)

    # Empaquetar nonce + ciphertext_and_tag en una sola cadena base64
    combined = nonce + ciphertext_and_tag
    return base64.b64encode(combined).decode("utf-8")


def decrypt_template(encrypted_payload: str, key_override: Optional[bytes] = None) -> str:
    """
    Descifra un payload biométrico cifrado con AES-256-GCM.
    Valida la integridad del Authentication Tag de 16 bytes.
    Lanza CryptoError si el tag es adulterado o la clave es incorrecta.
    """
    if not encrypted_payload:
        return ""

    key = key_override or _get_aes_key()
    aesgcm = AESGCM(key)

    try:
        combined = base64.b64decode(encrypted_payload.encode("utf-8"))
    except Exception as e:
        raise CryptoError(f"Error al decodificar Base64 de la plantilla cifrada: {e}")

    # Estructura mínima: 12 bytes (nonce) + 16 bytes (tag) = 28 bytes
    if len(combined) < 28:
        raise CryptoError("Payload cifrado inválido o longitud insuficiente para AES-GCM.")

    nonce = combined[:12]
    ciphertext_and_tag = combined[12:]

    try:
        decrypted_bytes = aesgcm.decrypt(nonce, ciphertext_and_tag, None)
        return decrypted_bytes.decode("utf-8")
    except InvalidTag:
        raise CryptoError("Fallo de autenticación criptográfica: el tag o contenido ha sido adulterado.")
    except Exception as e:
        raise CryptoError(f"Error al descifrar plantilla: {e}")
