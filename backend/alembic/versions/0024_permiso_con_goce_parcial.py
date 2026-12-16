"""Permiso con goce de sueldo de una parte del día ("Terminar jornada" con permiso pagado).

- attendance_adjustments.con_goce_sueldo: el fin de jornada se autorizó con goce de sueldo.
- attendance_summaries.minutos_permiso_con_goce: minutos del horario cubiertos por ese permiso
  (no se descuentan como tiempo no laborado).
- Concepto de nómina PERMISO_CON_GOCE_MINUTOS (informativo, minutos).

Revision ID: 0024_permiso_con_goce_parcial
Revises: 0023_summary_pausas
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0024_permiso_con_goce_parcial"
down_revision: Union[str, None] = "0023_summary_pausas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("attendance_adjustments",
                  sa.Column("con_goce_sueldo", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("attendance_summaries",
                  sa.Column("minutos_permiso_con_goce", sa.Integer(), nullable=False, server_default="0"))
    op.execute(
        "INSERT INTO payroll_concepts (codigo, nombre, tipo, unidad, orden) VALUES "
        "('PERMISO_CON_GOCE_MINUTOS', 'Permiso con goce de sueldo por horas (no se descuenta)', 'informativo', 'minutos', 115) "
        "ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM payroll_concepts WHERE codigo = 'PERMISO_CON_GOCE_MINUTOS'")
    op.drop_column("attendance_summaries", "minutos_permiso_con_goce")
    op.drop_column("attendance_adjustments", "con_goce_sueldo")
