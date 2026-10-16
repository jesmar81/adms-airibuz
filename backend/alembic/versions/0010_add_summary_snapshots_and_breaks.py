"""add summary snapshots integer seconds columns, dias_pagaderos, and shift_break_configs table (AUD-003, AUD-008)

Revision ID: 0010_summary_snapshots_and_breaks
Revises: 0009_attendance_adjustments
Create Date: 2026-10-16 11:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0010_summary_snapshots"
down_revision: Union[str, None] = "0009_attendance_adjustments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Agregar valores de enum 'pendiente_revision' a summary_status_enum
    # NOTA: ALTER TYPE ... ADD VALUE no puede ejecutarse dentro de un bloque de transaccion habitual en versiones viejas,
    # pero en Postgres 12+ si, o usando commit previo si es necesario.
    # En PostgreSQL moderno, 'COMMIT; ALTER TYPE ... ADD VALUE ...' funciona bien.
    conn = op.get_bind()
    conn.execute(sa.text("COMMIT"))
    conn.execute(sa.text("ALTER TYPE summary_status_enum ADD VALUE IF NOT EXISTS 'pendiente_revision'"))
    conn.execute(sa.text("ALTER TYPE summary_status_enum ADD VALUE IF NOT EXISTS 'PENDIENTE_REVISION'"))
    conn.execute(sa.text("BEGIN"))

    # 2. Agregar columnas snapshot a attendance_summaries
    op.add_column("attendance_summaries", sa.Column("retardo_segundos", sa.Integer(), server_default="0", nullable=False))
    op.add_column("attendance_summaries", sa.Column("salida_anticipada_segundos", sa.Integer(), server_default="0", nullable=False))
    op.add_column("attendance_summaries", sa.Column("laborado_segundos", sa.Integer(), server_default="0", nullable=False))
    op.add_column("attendance_summaries", sa.Column("comida_segundos", sa.Integer(), server_default="0", nullable=False))
    op.add_column("attendance_summaries", sa.Column("duracion_turno_segundos", sa.Integer(), server_default="0", nullable=False))
    op.add_column("attendance_summaries", sa.Column("minutos_no_laborados", sa.Integer(), server_default="0", nullable=False))
    op.add_column("attendance_summaries", sa.Column("dias_pagaderos", sa.Numeric(precision=6, scale=4), server_default="1.0000", nullable=False))

    # 3. Crear tabla shift_break_configs con FK a shifts.id (RESTRICT)
    op.create_table(
        "shift_break_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("shifts.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("hora_inicio", sa.Time(), nullable=True),
        sa.Column("hora_fin", sa.Time(), nullable=True),
        sa.Column("duracion_minutos", sa.Integer(), server_default="60", nullable=False),
        sa.Column("descontable", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("orden", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    # 1. Eliminar tabla shift_break_configs
    op.drop_table("shift_break_configs")

    # 2. Eliminar columnas snapshot de attendance_summaries
    op.drop_column("attendance_summaries", "dias_pagaderos")
    op.drop_column("attendance_summaries", "minutos_no_laborados")
    op.drop_column("attendance_summaries", "duracion_turno_segundos")
    op.drop_column("attendance_summaries", "comida_segundos")
    op.drop_column("attendance_summaries", "laborado_segundos")
    op.drop_column("attendance_summaries", "salida_anticipada_segundos")
    op.drop_column("attendance_summaries", "retardo_segundos")
