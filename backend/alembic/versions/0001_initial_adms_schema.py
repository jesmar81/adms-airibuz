"""initial_adms_schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-09-18 10:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Crear ENUMs
    device_status_enum = postgresql.ENUM("online", "offline", "rebooting", name="device_status_enum")
    device_status_enum.create(op.get_bind(), checkfirst=True)

    summary_status_enum = postgresql.ENUM(
        "normal", "retardo", "falta", "incidencia", "dia_libre", "justificado", name="summary_status_enum"
    )
    summary_status_enum.create(op.get_bind(), checkfirst=True)

    command_state_enum = postgresql.ENUM("pending", "sent", "confirmed", "failed", name="command_state_enum")
    command_state_enum.create(op.get_bind(), checkfirst=True)

    # 2. Secuencia para cmd_id
    op.execute(sa.schema.CreateSequence(sa.Sequence("device_cmd_id_seq")))

    # 3. Tabla devices
    op.create_table(
        "devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sn", sa.String(50), nullable=False),
        sa.Column("alias", sa.String(100), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("timezone", sa.String(50), server_default="America/Mexico_City", nullable=False),
        sa.Column("firmware", sa.String(100), nullable=True),
        sa.Column("pushver", sa.String(50), nullable=True),
        sa.Column("device_name", sa.String(100), nullable=True),
        sa.Column("mac", sa.String(30), nullable=True),
        sa.Column("user_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fp_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("txn_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", postgresql.ENUM("online", "offline", "rebooting", name="device_status_enum", create_type=False), server_default="offline", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_devices_sn", "devices", ["sn"], unique=True)
    op.create_index("ix_devices_last_seen", "devices", ["last_seen"])

    # 4. Tabla biometric_users
    op.create_table(
        "biometric_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pin", sa.String(30), nullable=False),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column("priv", sa.Integer(), server_default="0", nullable=False),
        sa.Column("passwd", sa.String(100), nullable=True),
        sa.Column("card", sa.String(50), nullable=True),
        sa.Column("group_no", sa.Integer(), server_default="1", nullable=False),
        sa.Column("tz_mask", sa.String(50), server_default="0001000000000000", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("device_id", "pin", name="uq_device_user_pin"),
    )
    op.create_index("ix_biometric_users_device_id", "biometric_users", ["device_id"])
    op.create_index("ix_biometric_users_pin", "biometric_users", ["pin"])

    # 5. Tabla fingerprints
    op.create_table(
        "fingerprints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("biometric_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("biometric_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fid", sa.Integer(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("valid", sa.Integer(), server_default="1", nullable=False),
        sa.Column("template_encrypted", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("biometric_user_id", "fid", name="uq_user_fingerprint_fid"),
    )
    op.create_index("ix_fingerprints_biometric_user_id", "fingerprints", ["biometric_user_id"])

    # 6. Tabla attendance_logs
    op.create_table(
        "attendance_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pin", sa.String(30), nullable=False),
        sa.Column("punch_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Integer(), server_default="0", nullable=False),
        sa.Column("verify_mode", sa.Integer(), server_default="1", nullable=False),
        sa.Column("workcode", sa.String(20), nullable=True),
        sa.Column("raw_line", sa.Text(), nullable=False),
        sa.Column("processed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("device_id", "pin", "punch_time", name="uq_device_pin_punch_time"),
    )
    op.create_index("ix_attendance_logs_device_id", "attendance_logs", ["device_id"])
    op.create_index("ix_attendance_logs_pin", "attendance_logs", ["pin"])
    op.create_index("ix_attendance_logs_punch_time", "attendance_logs", ["punch_time"])
    op.create_index("ix_attendance_logs_processed", "attendance_logs", ["processed"])
    op.create_index("ix_attendance_pin_punch_time", "attendance_logs", ["pin", "punch_time"])

    # 7. Tabla shifts
    op.create_table(
        "shifts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nombre", sa.String(100), nullable=False),
        sa.Column("hora_entrada", sa.Time(), nullable=False),
        sa.Column("hora_salida", sa.Time(), nullable=False),
        sa.Column("tolerancia_minutos", sa.Integer(), server_default="10", nullable=False),
        sa.Column("retardo_mayor_minutos", sa.Integer(), server_default="30", nullable=False),
        sa.Column("dias_laborales", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 8. Tabla user_shifts
    op.create_table(
        "user_shifts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("biometric_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("biometric_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("shift_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("shifts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_shifts_biometric_user_id", "user_shifts", ["biometric_user_id"])
    op.create_index("ix_user_shifts_shift_id", "user_shifts", ["shift_id"])

    # 9. Tabla attendance_summaries
    op.create_table(
        "attendance_summaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("employee_pin", sa.String(30), nullable=False),
        sa.Column("biometric_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("biometric_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("shift_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("shifts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("entrada", sa.DateTime(timezone=True), nullable=True),
        sa.Column("salida", sa.DateTime(timezone=True), nullable=True),
        sa.Column("horas_trabajadas", sa.Numeric(5, 2), server_default="0.00", nullable=False),
        sa.Column("retardo_minutos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", postgresql.ENUM("normal", "retardo", "falta", "incidencia", "dia_libre", "justificado", name="summary_status_enum", create_type=False), server_default="normal", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("fecha", "employee_pin", name="uq_fecha_employee_pin"),
    )
    op.create_index("ix_attendance_summaries_fecha", "attendance_summaries", ["fecha"])
    op.create_index("ix_attendance_summaries_employee_pin", "attendance_summaries", ["employee_pin"])
    op.create_index("ix_attendance_summaries_biometric_user_id", "attendance_summaries", ["biometric_user_id"])

    # 10. Tabla device_commands
    op.create_table(
        "device_commands",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("cmd_id", sa.Integer(), sa.Sequence("device_cmd_id_seq"), server_default=sa.text("nextval('device_cmd_id_seq')"), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cmd_text", sa.Text(), nullable=False),
        sa.Column("state", postgresql.ENUM("pending", "sent", "confirmed", "failed", name="command_state_enum", create_type=False), server_default="pending", nullable=False),
        sa.Column("return_code", sa.Integer(), nullable=True),
        sa.Column("response_payload", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_device_commands_cmd_id", "device_commands", ["cmd_id"])
    op.create_index("ix_device_commands_device_id", "device_commands", ["device_id"])
    op.create_index("ix_device_commands_state", "device_commands", ["state"])


def downgrade() -> None:
    op.drop_table("device_commands")
    op.drop_table("attendance_summaries")
    op.drop_table("user_shifts")
    op.drop_table("shifts")
    op.drop_table("attendance_logs")
    op.drop_table("fingerprints")
    op.drop_table("biometric_users")
    op.drop_table("devices")
    op.execute(sa.schema.DropSequence(sa.Sequence("device_cmd_id_seq")))
    op.execute("DROP TYPE IF EXISTS command_state_enum")
    op.execute("DROP TYPE IF EXISTS summary_status_enum")
    op.execute("DROP TYPE IF EXISTS device_status_enum")
