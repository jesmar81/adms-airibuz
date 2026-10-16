"""add vacation and schedule breakdown columns to employee_incidents

Revision ID: 0013_vacation_breakdown
Revises: 0012_comida_descontable
Create Date: 2026-10-16 13:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0013_vacation_breakdown"
down_revision: Union[str, None] = "0012_comida_descontable"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    cols = [c["name"] for c in inspector.get_columns("employee_incidents")]

    if "dias_laborales" not in cols:
        op.add_column("employee_incidents", sa.Column("dias_laborales", sa.Integer(), server_default="1", nullable=False))
    if "dias_naturales" not in cols:
        op.add_column("employee_incidents", sa.Column("dias_naturales", sa.Integer(), server_default="1", nullable=False))
    if "dias_descanso" not in cols:
        op.add_column("employee_incidents", sa.Column("dias_descanso", sa.Integer(), server_default="0", nullable=False))
    if "dias_festivos" not in cols:
        op.add_column("employee_incidents", sa.Column("dias_festivos", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    cols = [c["name"] for c in inspector.get_columns("employee_incidents")]

    if "dias_festivos" in cols:
        op.drop_column("employee_incidents", "dias_festivos")
    if "dias_descanso" in cols:
        op.drop_column("employee_incidents", "dias_descanso")
    if "dias_naturales" in cols:
        op.drop_column("employee_incidents", "dias_naturales")
    if "dias_laborales" in cols:
        op.drop_column("employee_incidents", "dias_laborales")
