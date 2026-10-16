import base64
import pytest
from app.core.crypto import encrypt_template, decrypt_template, CryptoError

SAMPLE_TMP = "TOVTUzIxAAAFpqkECAUHCc7QAAApp5EBAAAAhUsvj6a4AH4PgwBUAJirYwCcAGoPtAAXp0kKQACcAKQN5KbLAKAPawD0ATaoTABrAPUPEAB8phUP"


def test_encrypt_decrypt_cycle():
    """Valida que una plantilla biométrica se cifre y recupere con exactitud de bytes."""
    encrypted = encrypt_template(SAMPLE_TMP)
    assert encrypted != SAMPLE_TMP
    assert len(encrypted) > 0

    decrypted = decrypt_template(encrypted)
    assert decrypted == SAMPLE_TMP


def test_encryption_generates_unique_ivs():
    """Valida que dos operaciones de cifrado sobre el mismo texto generen ciphertexts distintos por el IV único."""
    enc1 = encrypt_template(SAMPLE_TMP)
    enc2 = encrypt_template(SAMPLE_TMP)
    assert enc1 != enc2

    assert decrypt_template(enc1) == SAMPLE_TMP
    assert decrypt_template(enc2) == SAMPLE_TMP


def test_tampered_ciphertext_fails():
    """Valida que una adulteración del tag o ciphertext lance CryptoError (InvalidTag)."""
    encrypted = encrypt_template(SAMPLE_TMP)
    raw_bytes = bytearray(base64.b64decode(encrypted))
    
    # Alterar un byte en el payload autenticado
    raw_bytes[-1] ^= 0xFF
    tampered_b64 = base64.b64encode(raw_bytes).decode("utf-8")

    with pytest.raises(CryptoError):
        decrypt_template(tampered_b64)


def test_wrong_key_fails():
    """Valida que descifrar con una clave incorrecta falle."""
    encrypted = encrypt_template(SAMPLE_TMP)
    wrong_key = b"0" * 32

    with pytest.raises(CryptoError):
        decrypt_template(encrypted, key_override=wrong_key)


def test_empty_string_handling():
    """Valida el manejo de cadenas vacías."""
    assert encrypt_template("") == ""
    assert decrypt_template("") == ""
