"""Índices para consultas que crecen con los años.

- Ajustes de checada y tiempo extra se buscan por rango de fechas al armar cada semana.
- El reloj pregunta cada pocos segundos por sus órdenes pendientes; la tabla de órdenes nunca se vacía.
- El turno vigente de un trabajador se busca por trabajador y fecha de inicio.

Revision ID: 0031_indices_consultas
Revises: 0030_frappe_empleado_id
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0031_indices_consultas"
down_revision: Union[str, None] = "0030_frappe_empleado_id"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDICES = [
    ("ix_attendance_adjustments_pin_fecha", "attendance_adjustments", "(pin, fecha_hora_ajuste)"),
    ("ix_attendance_adjustments_fecha", "attendance_adjustments", "(fecha_hora_ajuste)"),
    ("ix_overtime_authorizations_fecha", "overtime_authorizations", "(fecha)"),
    ("ix_device_commands_device_state_created", "device_commands", "(device_id, state, created_at)"),
    ("ix_user_shifts_user_start", "user_shifts", "(biometric_user_id, start_date)"),
]


def upgrade() -> None:
    for name, table, cols in INDICES:
        op.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {cols}")


def downgrade() -> None:
    for name, _, _ in INDICES:
        op.execute(f"DROP INDEX IF EXISTS {name}")
