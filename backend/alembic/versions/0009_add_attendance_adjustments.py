"""add user_profiles and attendance_adjustments tables with immutability triggers (AUD-005, AUD-009)

Revision ID: 0009_attendance_adjustments
Revises: 0008_fix_device_cascade_aud009
Create Date: 2026-10-16 11:35:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0009_attendance_adjustments"
down_revision: Union[str, None] = "0008_fix_device_cascade_aud009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Crear tabla user_profiles para autenticacion y firmas de autorizacion
    op.create_table(
        "user_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("username", sa.String(length=100), nullable=False, unique=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # Insertar usuario administrador inicial con el UUID fijado en config/auth
    op.execute("""
    INSERT INTO user_profiles (id, username, full_name, role, is_active, created_at, updated_at)
    VALUES (
        '3fa85f64-5717-4562-b3fc-2c963f66afa6',
        'admin@adms.local',
        'Administrador General',
        'admin',
        true,
        NOW(),
        NOW()
    ) ON CONFLICT (id) DO NOTHING;
    """)

    # 2. Crear tabla attendance_adjustments
    op.create_table(
        "attendance_adjustments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tipo_ajuste", sa.String(length=20), nullable=False),
        sa.Column(
            "attendance_log_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("attendance_logs.id", ondelete="RESTRICT"),
            nullable=True,
            index=True,
        ),
        sa.Column("pin", sa.String(length=30), nullable=False, index=True),
        sa.Column("fecha_hora_ajuste", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sentido", sa.Integer(), nullable=False),  # 0: entrada, 1: salida, etc.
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
            "tipo_ajuste IN ('agregar', 'editar', 'desactivar')",
            name="ck_attendance_adjustment_tipo",
        ),
        sa.CheckConstraint(
            "status IN ('pendiente', 'aprobado', 'rechazado')",
            name="ck_attendance_adjustment_status",
        ),
        sa.CheckConstraint(
            "char_length(motivo) >= 10",
            name="ck_attendance_adjustment_motivo_min_length",
        ),
        sa.CheckConstraint(
            "(tipo_ajuste = 'agregar' AND attendance_log_id IS NULL) OR (tipo_ajuste != 'agregar' AND attendance_log_id IS NOT NULL)",
            name="ck_attendance_adjustment_log_id_nullable_only_for_agregar",
        ),
        sa.CheckConstraint(
            "(status != 'aprobado') OR (aprobado_por_user_id IS NOT NULL AND fecha_aprobacion IS NOT NULL AND aprobado_por_user_id <> solicitado_por_user_id)",
            name="ck_attendance_adjustment_aprobacion_rules",
        ),
    )

    # 3. Triggers de inmutabilidad para attendance_adjustments
    op.execute("""
    CREATE OR REPLACE FUNCTION fn_prevent_attendance_adjustment_delete()
    RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'AUD-005: Prohibido eliminar registros de ajustes de asistencia.';
    END;
    $$ LANGUAGE plpgsql;
    """)

    op.execute("""
    CREATE TRIGGER trg_prevent_attendance_adjustment_delete
    BEFORE DELETE ON attendance_adjustments
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_attendance_adjustment_delete();
    """)

    op.execute("""
    CREATE OR REPLACE FUNCTION fn_prevent_attendance_adjustment_resolved_update()
    RETURNS TRIGGER AS $$
    BEGIN
        IF (OLD.status IN ('aprobado', 'rechazado')) THEN
            RAISE EXCEPTION 'AUD-005: Prohibido modificar un ajuste de asistencia que ya fue resuelto.';
        END IF;
        IF (OLD.status = 'pendiente' AND NEW.status = 'pendiente') THEN
            IF (NEW.tipo_ajuste IS DISTINCT FROM OLD.tipo_ajuste) OR
               (NEW.attendance_log_id IS DISTINCT FROM OLD.attendance_log_id) OR
               (NEW.pin IS DISTINCT FROM OLD.pin) OR
               (NEW.fecha_hora_ajuste IS DISTINCT FROM OLD.fecha_hora_ajuste) OR
               (NEW.sentido IS DISTINCT FROM OLD.sentido) OR
               (NEW.solicitado_por_user_id IS DISTINCT FROM OLD.solicitado_por_user_id) THEN
                RAISE EXCEPTION 'AUD-005: Prohibido modificar los datos originales de una solicitud pendiente. Debe rechazarse y crearse una nueva.';
            END IF;
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """)

    op.execute("""
    CREATE TRIGGER trg_prevent_attendance_adjustment_resolved_update
    BEFORE UPDATE ON attendance_adjustments
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_attendance_adjustment_resolved_update();
    """)


def downgrade() -> None:
    # 1. Eliminar triggers
    op.execute("DROP TRIGGER IF EXISTS trg_prevent_attendance_adjustment_resolved_update ON attendance_adjustments;")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_attendance_adjustment_resolved_update();")
    op.execute("DROP TRIGGER IF EXISTS trg_prevent_attendance_adjustment_delete ON attendance_adjustments;")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_attendance_adjustment_delete();")

    # 2. Eliminar tablas
    op.drop_table("attendance_adjustments")
    op.drop_table("user_profiles")
