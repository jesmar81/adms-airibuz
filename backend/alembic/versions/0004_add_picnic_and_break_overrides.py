"""add picnic fields to shift and break_schedule_overrides table

Revision ID: 0004_add_picnic_overrides
Revises: 0003_add_photo
Create Date: 2026-10-15 17:42:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0004_add_picnic_overrides"
down_revision: Union[str, None] = "0003_add_photo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # 1. Agregar columnas a shifts si no existen
    shift_cols = [c["name"] for c in inspector.get_columns("shifts")]
    if "hora_inicio_picnic" not in shift_cols:
        op.add_column("shifts", sa.Column("hora_inicio_picnic", sa.Time(), nullable=True))
    if "hora_fin_picnic" not in shift_cols:
        op.add_column("shifts", sa.Column("hora_fin_picnic", sa.Time(), nullable=True))
    if "minutos_picnic" not in shift_cols:
        op.add_column("shifts", sa.Column("minutos_picnic", sa.Integer(), server_default="10", nullable=True))
    if "picnic_descontable" not in shift_cols:
        op.add_column("shifts", sa.Column("picnic_descontable", sa.Boolean(), server_default="false", nullable=True))

    # 2. Crear tabla break_schedule_overrides si no existe
    tables = inspector.get_table_names()
    if "break_schedule_overrides" not in tables:
        op.create_table(
            "break_schedule_overrides",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "biometric_user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("biometric_users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column(
                "shift_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("shifts.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("fecha", sa.Date(), nullable=False),
            sa.Column("tipo", sa.String(length=20), server_default="picnic", nullable=False),
            sa.Column("hora_inicio_autorizada", sa.Time(), nullable=False),
            sa.Column("hora_fin_autorizada", sa.Time(), nullable=False),
            sa.Column("minutos_autorizados", sa.Integer(), nullable=True),
            sa.Column("motivo", sa.String(length=255), nullable=False),
            sa.Column("status", sa.String(length=20), server_default="aprobado", nullable=False),
            sa.Column("autorizado_por", sa.String(length=100), nullable=False),
            sa.Column("rol_autorizador", sa.String(length=30), server_default="supervisor", nullable=False),
            sa.Column("aprobado_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_break_overrides_user_id", "break_schedule_overrides", ["biometric_user_id"])
        op.create_index("ix_break_overrides_shift_id", "break_schedule_overrides", ["shift_id"])
        op.create_index("ix_break_overrides_fecha", "break_schedule_overrides", ["fecha"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()
    if "break_schedule_overrides" in tables:
        op.drop_table("break_schedule_overrides")

    shift_cols = [c["name"] for c in inspector.get_columns("shifts")]
    if "picnic_descontable" in shift_cols:
        op.drop_column("shifts", "picnic_descontable")
    if "minutos_picnic" in shift_cols:
        op.drop_column("shifts", "minutos_picnic")
    if "hora_fin_picnic" in shift_cols:
        op.drop_column("shifts", "hora_fin_picnic")
    if "hora_inicio_picnic" in shift_cols:
        op.drop_column("shifts", "hora_inicio_picnic")
