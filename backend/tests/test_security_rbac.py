import pytest
from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    decode_access_token,
    generate_api_key,
    hash_api_key,
    validate_password_strength,
)
from app.core.permissions import (
    DEFAULT_ROLE_PERMISSIONS,
    get_effective_permissions,
    has_permission,
    SECTIONS,
)
from app.api.v1.users import mask_sensitive_user_data


def test_argon2_password_hashing():
    password = "SuperPassword2026!"
    hashed = get_password_hash(password)
    assert hashed.startswith("$argon2id$")
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_password_strength_validation():
    # Valid password
    is_valid, msg = validate_password_strength("Fuerte!Pass1234")
    assert is_valid is True

    # Too short
    is_valid, msg = validate_password_strength("Short1!")
    assert is_valid is False
    assert "al menos 8" in msg

    # No uppercase
    is_valid, msg = validate_password_strength("fuerte!pass1234")
    assert is_valid is False

    # No number
    is_valid, msg = validate_password_strength("Fuerte!Password")
    assert is_valid is False


def test_api_key_generation_and_hashing():
    raw_key, key_prefix, hashed_key = generate_api_key()
    assert raw_key.startswith("ak_live_")
    assert key_prefix == raw_key[:12]
    assert len(hashed_key) == 64  # SHA-256 hex length
    assert hash_api_key(raw_key) == hashed_key


def test_jwt_token_claims():
    extra = {
        "role": "admin",
        "is_superadmin": False,
        "can_view_sensitive": True,
    }
    token = create_access_token(subject="user@empresa.com", extra_claims=extra)
    decoded = decode_access_token(token)
    assert decoded["sub"] == "user@empresa.com"
    assert decoded["role"] == "admin"
    assert decoded["can_view_sensitive"] is True


def test_rbac_effective_permissions():
    # Superadmin has full access across all sections
    super_perms = get_effective_permissions("superadmin", is_superadmin=True)
    for section in SECTIONS:
        assert has_permission(super_perms, True, section, "read") is True
        assert has_permission(super_perms, True, section, "delete") is True

    # Supervisor has read on dashboard, attendance, employees, but NOT delete on employees
    supervisor_perms = get_effective_permissions("supervisor", is_superadmin=False)
    assert has_permission(supervisor_perms, False, "attendance", "read") is True
    assert has_permission(supervisor_perms, False, "employees", "delete") is False
    assert has_permission(supervisor_perms, False, "security", "read") is False

    # Auditor has read and export across most sections, but NO write/create
    auditor_perms = get_effective_permissions("auditor", is_superadmin=False)
    assert has_permission(auditor_perms, False, "payroll", "read") is True
    assert has_permission(auditor_perms, False, "payroll", "export") is True
    assert has_permission(auditor_perms, False, "payroll", "create") is False

    # Custom override
    custom_perms = get_effective_permissions(
        "custom",
        user_permissions={"employees": ["read", "update"]},
        is_superadmin=False
    )
    assert has_permission(custom_perms, False, "employees", "read") is True
    assert has_permission(custom_perms, False, "employees", "update") is True
    assert has_permission(custom_perms, False, "employees", "delete") is False


def test_sensitive_user_data_masking():
    from app.schemas.auth import UserProfile
    import uuid

    raw_data = {
        "id": str(uuid.uuid4()),
        "pin": "101",
        "name": "Juan Perez",
        "curp": "PELJ850101HDFRRN01",
        "rfc": "PELJ850101ABC",
        "nss_imss": "12345678901",
        "salario_diario": 450.50,
        "salario_diario_cotizacion": 475.20,
    }

    # Supervisor profile without sensitive access
    supervisor = UserProfile(
        id=uuid.uuid4(),
        username="supervisor@empresa.com",
        full_name="Supervisor General",
        role="supervisor",
        is_superadmin=False,
        can_view_sensitive=False,
        is_active=True,
    )

    masked = mask_sensitive_user_data(raw_data, supervisor)
    assert masked["salario_diario"] is None
    assert masked["salario_diario_cotizacion"] is None
    assert masked["rfc"] == "PELJ******BC"
    assert masked["curp"] == "PELJ********01"
    assert masked["nss_imss"] == "***-**-8901"

    # Admin profile with sensitive access
    admin = UserProfile(
        id=uuid.uuid4(),
        username="admin@empresa.com",
        full_name="Administrador Empresa",
        role="admin",
        is_superadmin=True,
        can_view_sensitive=True,
        is_active=True,
    )

    unmasked = mask_sensitive_user_data(raw_data, admin)
    assert unmasked["salario_diario"] == 450.50
    assert unmasked["salario_diario_cotizacion"] == 475.20
    assert unmasked["rfc"] == "PELJ850101ABC"
    assert unmasked["curp"] == "PELJ850101HDFRRN01"
    assert unmasked["nss_imss"] == "12345678901"
