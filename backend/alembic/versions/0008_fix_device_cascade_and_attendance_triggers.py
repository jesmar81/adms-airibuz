"""fix device cascade delete (AUD-009) and install immutability triggers on attendance_logs (AUD-005)

Revision ID: 0008_fix_device_cascade_aud009
Revises: 0007_employee_incidents
Create Date: 2026-10-16 11:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0008_fix_device_cascade_aud009"
down_revision: Union[str, None] = "0007_employee_incidents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Cambiar FK attendance_logs.device_id a ON DELETE RESTRICT (AUD-009)
    op.drop_constraint("attendance_logs_device_id_fkey", "attendance_logs", type_="foreignkey")
    op.create_foreign_key(
        "attendance_logs_device_id_fkey",
        "attendance_logs",
        "devices",
        ["device_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # 2. Trigger BEFORE DELETE por fila en attendance_logs (AUD-005)
    op.execute("""
    CREATE OR REPLACE FUNCTION fn_prevent_attendance_log_delete()
    RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'AUD-005: Prohibido eliminar registros biometricos (attendance_logs). Los registros de asistencia son inmutables.';
    END;
    $$ LANGUAGE plpgsql;
    """)

    op.execute("""
    CREATE TRIGGER trg_prevent_attendance_log_delete
    BEFORE DELETE ON attendance_logs
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_attendance_log_delete();
    """)

    # 3. Trigger BEFORE TRUNCATE por sentencia en attendance_logs (AUD-005)
    op.execute("""
    CREATE OR REPLACE FUNCTION fn_prevent_attendance_log_truncate()
    RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'AUD-005: Prohibido truncar la tabla de checadas (attendance_logs).';
    END;
    $$ LANGUAGE plpgsql;
    """)

    op.execute("""
    CREATE TRIGGER trg_prevent_attendance_log_truncate
    BEFORE TRUNCATE ON attendance_logs
    FOR EACH STATEMENT
    EXECUTE FUNCTION fn_prevent_attendance_log_truncate();
    """)

    # 4. Trigger BEFORE UPDATE por fila para proteger identidad biometrica (AUD-005)
    # Permite updates legitimos de metadatos (processed, operator, etc.)
    # Bloquea mutaciones de punch_time, pin o device_id usando IS DISTINCT FROM
    op.execute("""
    CREATE OR REPLACE FUNCTION fn_prevent_attendance_log_identity_update()
    RETURNS TRIGGER AS $$
    BEGIN
        IF (NEW.punch_time IS DISTINCT FROM OLD.punch_time) THEN
            RAISE EXCEPTION 'AUD-005: Prohibido modificar punch_time en attendance_logs. Las correcciones deben registrarse en attendance_adjustments.';
        END IF;
        IF (NEW.pin IS DISTINCT FROM OLD.pin) THEN
            RAISE EXCEPTION 'AUD-005: Prohibido modificar pin en attendance_logs.';
        END IF;
        IF (NEW.device_id IS DISTINCT FROM OLD.device_id) THEN
            RAISE EXCEPTION 'AUD-005: Prohibido modificar device_id en attendance_logs.';
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """)

    op.execute("""
    CREATE TRIGGER trg_prevent_attendance_log_identity_update
    BEFORE UPDATE ON attendance_logs
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_attendance_log_identity_update();
    """)


def downgrade() -> None:
    # 1. Eliminar triggers y funciones de inmutabilidad
    op.execute("DROP TRIGGER IF EXISTS trg_prevent_attendance_log_identity_update ON attendance_logs;")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_attendance_log_identity_update();")
    op.execute("DROP TRIGGER IF EXISTS trg_prevent_attendance_log_truncate ON attendance_logs;")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_attendance_log_truncate();")
    op.execute("DROP TRIGGER IF EXISTS trg_prevent_attendance_log_delete ON attendance_logs;")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_attendance_log_delete();")

    # 2. Restaurar FK a ON DELETE CASCADE
    op.drop_constraint("attendance_logs_device_id_fkey", "attendance_logs", type_="foreignkey")
    op.create_foreign_key(
        "attendance_logs_device_id_fkey",
        "attendance_logs",
        "devices",
        ["device_id"],
        ["id"],
        ondelete="CASCADE",
    )
