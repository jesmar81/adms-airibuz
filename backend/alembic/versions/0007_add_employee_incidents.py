"""add employee_incidents table and incident tracking columns to attendance_summaries

Revision ID: 0007_employee_incidents
Revises: 0006_pausas_adicionales
Create Date: 2026-10-16 09:56:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0007_employee_incidents"
down_revision: Union[str, None] = "0006_pausas_adicionales"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    # 1. Crear tabla employee_incidents
    if "employee_incidents" not in tables:
        op.create_table(
            "employee_incidents",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "biometric_user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("biometric_users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("employee_pin", sa.String(length=30), nullable=False),
            sa.Column("tipo_incidencia", sa.String(length=50), nullable=False),
            sa.Column("fecha_inicio", sa.Date(), nullable=False),
            sa.Column("fecha_fin", sa.Date(), nullable=False),
            sa.Column("dias_duracion", sa.Integer(), server_default="1", nullable=False),
            sa.Column("numero_incapacidad_imss", sa.String(length=50), nullable=True),
            sa.Column("ramo_seguro", sa.String(length=30), nullable=True),
            sa.Column("control_incapacidad", sa.String(length=30), nullable=True),
            sa.Column("porcentaje_subsidio", sa.Integer(), nullable=True),
            sa.Column("con_goce_sueldo", sa.Boolean(), server_default="false", nullable=False),
            sa.Column("descuenta_septimo_dia", sa.Boolean(), server_default="false", nullable=False),
            sa.Column("motivo", sa.String(length=255), nullable=False),
            sa.Column("diagnostico", sa.Text(), nullable=True),
            sa.Column("observaciones", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=20), server_default="aprobado", nullable=False),
            sa.Column("registrado_por", sa.String(length=100), nullable=False),
            sa.Column("aprobado_por", sa.String(length=100), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_employee_incidents_user_id", "employee_incidents", ["biometric_user_id"])
        op.create_index("ix_employee_incidents_pin", "employee_incidents", ["employee_pin"])
        op.create_index("ix_employee_incidents_tipo", "employee_incidents", ["tipo_incidencia"])
        op.create_index("ix_employee_incidents_fecha_inicio", "employee_incidents", ["fecha_inicio"])
        op.create_index("ix_employee_incidents_fecha_fin", "employee_incidents", ["fecha_fin"])
        op.create_index("ix_employee_incidents_numero_imss", "employee_incidents", ["numero_incapacidad_imss"])

    # 2. Agregar columnas a attendance_summaries
    sum_cols = [c["name"] for c in inspector.get_columns("attendance_summaries")]
    if "incident_id" not in sum_cols:
        op.add_column(
            "attendance_summaries",
            sa.Column(
                "incident_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("employee_incidents.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.create_index("ix_attendance_summaries_incident_id", "attendance_summaries", ["incident_id"])
    if "tipo_incidencia" not in sum_cols:
        op.add_column("attendance_summaries", sa.Column("tipo_incidencia", sa.String(length=50), nullable=True))
        op.create_index("ix_attendance_summaries_tipo_incidencia", "attendance_summaries", ["tipo_incidencia"])
    if "numero_incapacidad_imss" not in sum_cols:
        op.add_column("attendance_summaries", sa.Column("numero_incapacidad_imss", sa.String(length=50), nullable=True))
    if "con_goce_sueldo" not in sum_cols:
        op.add_column("attendance_summaries", sa.Column("con_goce_sueldo", sa.Boolean(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    sum_cols = [c["name"] for c in inspector.get_columns("attendance_summaries")]
    if "con_goce_sueldo" in sum_cols:
        op.drop_column("attendance_summaries", "con_goce_sueldo")
    if "numero_incapacidad_imss" in sum_cols:
        op.drop_column("attendance_summaries", "numero_incapacidad_imss")
    if "tipo_incidencia" in sum_cols:
        op.drop_column("attendance_summaries", "tipo_incidencia")
    if "incident_id" in sum_cols:
        op.drop_column("attendance_summaries", "incident_id")

    tables = inspector.get_table_names()
    if "employee_incidents" in tables:
        op.drop_table("employee_incidents")
