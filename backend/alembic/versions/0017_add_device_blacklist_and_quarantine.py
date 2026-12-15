"""add device blacklist and quarantine

Revision ID: 0017_device_blacklist
Revises: 0016_attendance_uq
Create Date: 2026-10-16 16:05:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0017_device_blacklist"
down_revision: Union[str, None] = "0016_attendance_uq"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add authorization and blacklist columns
    op.add_column(
        "devices",
        sa.Column(
            "authorization_status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "devices",
        sa.Column("blocked_reason", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "devices",
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "devices",
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_index(
        "ix_devices_authorization_status",
        "devices",
        ["authorization_status"],
    )

    # 2. Existing pre-registered devices are granted authorized status
    op.execute("""
        UPDATE devices
        SET authorization_status = 'authorized',
            authorized_at = NOW()
        WHERE authorization_status = 'pending';
    """)


def downgrade() -> None:
    op.drop_index("ix_devices_authorization_status", table_name="devices")
    op.drop_column("devices", "blocked_at")
    op.drop_column("devices", "authorized_at")
    op.drop_column("devices", "blocked_reason")
    op.drop_column("devices", "authorization_status")
