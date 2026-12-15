"""horarios por dia, minutos exactos de pre-nomina y parametros de empresa

Revision ID: 0018_day_schedules
Revises: 0017_device_blacklist
Create Date: 2026-12-15 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0018_day_schedules"
down_revision: Union[str, None] = "0017_device_blacklist"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "shift_day_schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("shift_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("shifts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dia_semana", sa.Integer(), nullable=False),
        sa.Column("hora_entrada", sa.Time(), nullable=False),
        sa.Column("hora_salida", sa.Time(), nullable=False),
        sa.Column("hora_inicio_comida", sa.Time(), nullable=True),
        sa.Column("hora_fin_comida", sa.Time(), nullable=True),
        sa.Column("minutos_comida", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("comida_descontable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("hora_inicio_descanso", sa.Time(), nullable=True),
        sa.Column("hora_fin_descanso", sa.Time(), nullable=True),
        sa.Column("minutos_descanso", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("descanso_descontable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("shift_id", "dia_semana", name="uq_shift_day_schedule"),
        sa.CheckConstraint("dia_semana BETWEEN 1 AND 7", name="ck_shift_day_schedule_dia"),
        sa.CheckConstraint("minutos_comida >= 0 AND minutos_descanso >= 0", name="ck_shift_day_schedule_minutos"),
    )
    op.create_index("ix_shift_day_schedules_shift_id", "shift_day_schedules", ["shift_id"])

    for col in (
        "minutos_retardo_descontados",
        "minutos_salida_anticipada",
        "minutos_extra_autorizados",
        "minutos_extra_dobles",
        "minutos_extra_triples",
        "minutos_programados",
    ):
        op.add_column("attendance_summaries", sa.Column(col, sa.Integer(), nullable=False, server_default="0"))
    op.add_column(
        "attendance_summaries",
        sa.Column("alertas_legales", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("updated_by", sa.String(100), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.execute(
        "INSERT INTO app_settings (key, value, updated_by) VALUES "
        "('payroll_week_start', '1'::jsonb, 'migracion_0018') ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("app_settings")
    op.drop_column("attendance_summaries", "alertas_legales")
    for col in (
        "minutos_programados",
        "minutos_extra_triples",
        "minutos_extra_dobles",
        "minutos_extra_autorizados",
        "minutos_salida_anticipada",
        "minutos_retardo_descontados",
    ):
        op.drop_column("attendance_summaries", col)
    op.drop_index("ix_shift_day_schedules_shift_id", table_name="shift_day_schedules")
    op.drop_table("shift_day_schedules")
