"""Doble verificación (TOTP, Google Authenticator) y bloqueo por intentos fallidos de inicio de sesión.

- mfa_secreto: semilla TOTP cifrada con AES-256-GCM (AES_SECRET_KEY); nunca en claro.
- mfa_ultimo_paso: último intervalo de 30 s aceptado, para que un código no se pueda reusar.
- mfa_recuperacion: hashes SHA-256 de los códigos de recuperación de un solo uso.
- login_fallidos / bloqueado_hasta: 5 intentos fallidos bloquean la cuenta 15 minutos.

Revision ID: 0034_doble_verificacion
Revises: 0033_consentimiento_datos
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0034_doble_verificacion"
down_revision: Union[str, None] = "0033_consentimiento_datos"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("mfa_secreto", sa.Text(), nullable=True))
    op.add_column("user_profiles", sa.Column("mfa_activo", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("user_profiles", sa.Column("mfa_activado_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("user_profiles", sa.Column("mfa_ultimo_paso", sa.BigInteger(), nullable=True))
    op.add_column("user_profiles", sa.Column("mfa_recuperacion", JSONB(), nullable=True))
    op.add_column("user_profiles", sa.Column("login_fallidos", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("user_profiles", sa.Column("bloqueado_hasta", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for c in ("bloqueado_hasta", "login_fallidos", "mfa_recuperacion", "mfa_ultimo_paso", "mfa_activado_at",
              "mfa_activo", "mfa_secreto"):
        op.drop_column("user_profiles", c)
