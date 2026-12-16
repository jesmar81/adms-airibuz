"""Salida y regreso real de cada pausa (comida/descansos) en el resumen diario.

Revision ID: 0023_summary_pausas
Revises: 0022_minutes_only
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0023_summary_pausas"
down_revision: Union[str, None] = "0022_minutes_only"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("attendance_summaries", sa.Column("pausas", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("attendance_summaries", "pausas")
