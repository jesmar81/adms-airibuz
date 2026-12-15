"""add security rbac and api keys

Revision ID: 0015_security_rbac_api_keys
Revises: 0014_vacation_initial_balances
Create Date: 2026-10-16 15:35:00.000000

"""
from typing import Sequence, Union
import uuid
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from app.core.security import get_password_hash

revision: str = "0015_security_rbac_api_keys"
down_revision: Union[str, None] = "0014_vacation_initial_balances"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    # 1. Ampliar user_profiles
    if "user_profiles" in tables:
        cols = [c["name"] for c in inspector.get_columns("user_profiles")]
        
        if "hashed_password" not in cols:
            op.add_column("user_profiles", sa.Column("hashed_password", sa.String(255), nullable=True))
        if "is_superadmin" not in cols:
            op.add_column("user_profiles", sa.Column("is_superadmin", sa.Boolean(), server_default="false", nullable=False))
        if "can_view_sensitive" not in cols:
            op.add_column("user_profiles", sa.Column("can_view_sensitive", sa.Boolean(), server_default="false", nullable=False))
        if "permissions" not in cols:
            op.add_column("user_profiles", sa.Column("permissions", postgresql.JSONB, nullable=True))
        if "last_login_at" not in cols:
            op.add_column("user_profiles", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))

        # Sembrar hash Argon2 para usuarios existentes
        initial_hash = get_password_hash("PasswordSeguro123!")
        conn.execute(
            sa.text(
                "UPDATE user_profiles SET hashed_password = :h, is_superadmin = true, can_view_sensitive = true, role = 'superadmin' WHERE hashed_password IS NULL"
            ),
            {"h": initial_hash},
        )

        # Garantizar existencia de admin@empresa.com
        res = conn.execute(sa.text("SELECT id FROM user_profiles WHERE username = 'admin@empresa.com'")).fetchone()
        if not res:
            res_local = conn.execute(sa.text("SELECT id FROM user_profiles WHERE username = 'admin@adms.local'")).fetchone()
            if res_local:
                conn.execute(
                    sa.text("UPDATE user_profiles SET username = 'admin@empresa.com', full_name = 'Administrador General' WHERE id = :id"),
                    {"id": res_local[0]},
                )
            else:
                conn.execute(
                    sa.text(
                        """
                        INSERT INTO user_profiles (id, username, full_name, role, hashed_password, is_active, is_superadmin, can_view_sensitive, created_at, updated_at)
                        VALUES (:id, 'admin@empresa.com', 'Administrador General', 'superadmin', :h, true, true, true, now(), now())
                        """
                    ),
                    {"id": uuid.uuid4(), "h": initial_hash},
                )

        op.alter_column("user_profiles", "hashed_password", nullable=False)

    # 2. Crear tabla api_keys
    if "api_keys" not in tables:
        op.create_table(
            "api_keys",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("user_profiles.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("key_prefix", sa.String(16), nullable=False, index=True),
            sa.Column("hashed_key", sa.String(128), nullable=False, unique=True, index=True),
            sa.Column("scopes", postgresql.JSONB, nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if "api_keys" in tables:
        op.drop_table("api_keys")

    if "user_profiles" in tables:
        cols = [c["name"] for c in inspector.get_columns("user_profiles")]
        if "last_login_at" in cols:
            op.drop_column("user_profiles", "last_login_at")
        if "permissions" in cols:
            op.drop_column("user_profiles", "permissions")
        if "can_view_sensitive" in cols:
            op.drop_column("user_profiles", "can_view_sensitive")
        if "is_superadmin" in cols:
            op.drop_column("user_profiles", "is_superadmin")
        if "hashed_password" in cols:
            op.drop_column("user_profiles", "hashed_password")
