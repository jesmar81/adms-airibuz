"""add manual punches fields and payroll_periods table

Revision ID: 0005_manual_punches_payroll
Revises: 0004_add_picnic_overrides
Create Date: 2026-10-15 18:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0005_manual_punches_payroll"
down_revision: Union[str, None] = "0004_add_picnic_overrides"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # 1. Modificar attendance_logs
    att_cols = [c["name"] for c in inspector.get_columns("attendance_logs")]
    if "is_manual" not in att_cols:
        op.add_column("attendance_logs", sa.Column("is_manual", sa.Boolean(), server_default="false", nullable=False))
    if "manual_reason" not in att_cols:
        op.add_column("attendance_logs", sa.Column("manual_reason", sa.String(length=255), nullable=True))
    if "operator" not in att_cols:
        op.add_column("attendance_logs", sa.Column("operator", sa.String(length=100), nullable=True))

    # Permitir device_id nullable
    op.alter_column("attendance_logs", "device_id", nullable=True)

    # Eliminar constraint uq_device_pin_punch_time si existe
    constraints = [c["name"] for c in inspector.get_unique_constraints("attendance_logs")]
    if "uq_device_pin_punch_time" in constraints:
        op.drop_constraint("uq_device_pin_punch_time", "attendance_logs", type_="unique")

    # 2. Crear tabla payroll_periods
    tables = inspector.get_table_names()
    if "payroll_periods" not in tables:
        op.create_table(
            "payroll_periods",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("nombre", sa.String(length=100), nullable=False),
            sa.Column("tipo", sa.String(length=20), server_default="quincenal", nullable=False),
            sa.Column("fecha_inicio", sa.Date(), nullable=False),
            sa.Column("fecha_fin", sa.Date(), nullable=False),
            sa.Column("status", sa.String(length=20), server_default="abierto", nullable=False),
            sa.Column("cerrado_por", sa.String(length=100), nullable=True),
            sa.Column("cerrado_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("notas", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_payroll_periods_fecha_inicio", "payroll_periods", ["fecha_inicio"])
        op.create_index("ix_payroll_periods_fecha_fin", "payroll_periods", ["fecha_fin"])
        op.create_index("ix_payroll_periods_status", "payroll_periods", ["status"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()
    if "payroll_periods" in tables:
        op.drop_table("payroll_periods")

    att_cols = [c["name"] for c in inspector.get_columns("attendance_logs")]
    if "operator" in att_cols:
        op.drop_column("attendance_logs", "operator")
    if "manual_reason" in att_cols:
        op.drop_column("attendance_logs", "manual_reason")
    if "is_manual" in att_cols:
        op.drop_column("attendance_logs", "is_manual")
