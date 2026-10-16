"""add time_replacement_permits table with validation checks (AUD-003)

Revision ID: 0011_replacement_permits
Revises: 0010_summary_snapshots
Create Date: 2026-10-16 11:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0011_replacement_permits"
down_revision: Union[str, None] = "0010_summary_snapshots"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "time_replacement_permits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "biometric_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("biometric_users.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("employee_pin", sa.String(length=30), nullable=False, index=True),
        sa.Column("fecha_incidencia", sa.Date(), nullable=False, index=True),
        sa.Column("minutos_autorizados", sa.Integer(), nullable=False),
        sa.Column("minutos_repuestos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fecha_reposicion", sa.Date(), nullable=True),
        sa.Column("motivo", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pendiente", nullable=False, index=True),
        sa.Column(
            "solicitado_por_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_profiles.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("fecha_solicitud", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column(
            "aprobado_por_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_profiles.id", ondelete="RESTRICT"),
            nullable=True,
            index=True,
        ),
        sa.Column("fecha_aprobacion", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_rechazo", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        # Restricciones CHECK
        sa.CheckConstraint(
            "minutos_autorizados > 0",
            name="ck_replacement_permit_minutos_autorizados_positive",
        ),
        sa.CheckConstraint(
            "minutos_repuestos >= 0",
            name="ck_replacement_permit_minutos_repuestos_non_negative",
        ),
        sa.CheckConstraint(
            "char_length(motivo) >= 10",
            name="ck_replacement_permit_motivo_min_length",
        ),
        sa.CheckConstraint(
            "status IN ('pendiente', 'aprobado', 'rechazado', 'completado')",
            name="ck_replacement_permit_status",
        ),
        sa.CheckConstraint(
            "(status NOT IN ('aprobado', 'completado')) OR (aprobado_por_user_id IS NOT NULL AND fecha_aprobacion IS NOT NULL AND aprobado_por_user_id <> solicitado_por_user_id)",
            name="ck_replacement_permit_aprobacion_rules",
        ),
    )


def downgrade() -> None:
    op.drop_table("time_replacement_permits")
