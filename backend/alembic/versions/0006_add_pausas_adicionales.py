"""add pausas_adicionales to shifts and expand break_schedule_overrides

Revision ID: 0006_pausas_adicionales
Revises: 0005_manual_punches_payroll
Create Date: 2026-10-16 09:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0006_pausas_adicionales"
down_revision: Union[str, None] = "0005_manual_punches_payroll"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # 1. Columna pausas_adicionales en tabla shifts
    shift_cols = [c["name"] for c in inspector.get_columns("shifts")]
    if "pausas_adicionales" not in shift_cols:
        op.add_column(
            "shifts",
            sa.Column(
                "pausas_adicionales",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default=sa.text("'[]'::jsonb"),
                nullable=False,
            ),
        )

    # 2. Expandir tipo y agregar pausa_id a break_schedule_overrides
    if "break_schedule_overrides" in inspector.get_table_names():
        bso_cols = [c["name"] for c in inspector.get_columns("break_schedule_overrides")]
        if "pausa_id" not in bso_cols:
            op.add_column(
                "break_schedule_overrides",
                sa.Column("pausa_id", sa.String(length=50), nullable=True),
            )
        op.alter_column(
            "break_schedule_overrides",
            "tipo",
            type_=sa.String(length=50),
            existing_type=sa.String(length=20),
            existing_nullable=False,
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    if "break_schedule_overrides" in inspector.get_table_names():
        bso_cols = [c["name"] for c in inspector.get_columns("break_schedule_overrides")]
        if "pausa_id" in bso_cols:
            op.drop_column("break_schedule_overrides", "pausa_id")

    shift_cols = [c["name"] for c in inspector.get_columns("shifts")]
    if "pausas_adicionales" in shift_cols:
        op.drop_column("shifts", "pausas_adicionales")
