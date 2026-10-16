"""add photo field to biometric_users

Revision ID: 0003_add_photo
Revises: 0002_mexico_fields
Create Date: 2026-09-21 13:03:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0003_add_photo"
down_revision: Union[str, None] = "0002_mexico_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [c["name"] for c in inspector.get_columns("biometric_users")]
    if "photo" not in columns:
        op.add_column("biometric_users", sa.Column("photo", sa.Text(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [c["name"] for c in inspector.get_columns("biometric_users")]
    if "photo" in columns:
        op.drop_column("biometric_users", "photo")

