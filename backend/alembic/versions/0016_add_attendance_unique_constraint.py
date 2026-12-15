"""add attendance unique constraint

Revision ID: 0016_attendance_unique_constraint
Revises: 0015_security_rbac_api_keys
Create Date: 2026-10-16 15:50:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0016_attendance_uq"
down_revision: Union[str, None] = "0015_security_rbac_api_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Clean up any accidental duplicate punches before adding unique constraint
    op.execute("""
        DELETE FROM attendance_logs a
        USING attendance_logs b
        WHERE a.ctid < b.ctid
          AND a.device_id IS NOT DISTINCT FROM b.device_id
          AND a.pin = b.pin
          AND a.punch_time = b.punch_time;
    """)

    # 2. Create unique constraint / index
    op.create_unique_constraint(
        "uq_attendance_device_pin_time",
        "attendance_logs",
        ["device_id", "pin", "punch_time"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_attendance_device_pin_time", "attendance_logs", type_="unique")
