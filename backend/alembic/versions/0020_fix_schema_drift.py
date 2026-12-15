"""columnas que existian en la base de operacion pero ninguna migracion creaba

Revision ID: 0020_schema_drift
Revises: 0019_integrity_ledger
Create Date: 2026-12-15 15:00:00.000000

Una instalación nueva desde cero quedaba sin estas columnas y el sistema fallaba.
ADD COLUMN IF NOT EXISTS: en bases que ya las tienen no cambia nada.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0020_schema_drift"
down_revision: Union[str, None] = "0019_integrity_ledger"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    ("attendance_summaries", "es_festivo", "boolean DEFAULT false"),
    ("attendance_summaries", "horas_comida", "numeric(4,2) DEFAULT 0.00"),
    ("attendance_summaries", "horas_extra", "numeric(5,2) DEFAULT 0.00"),
    ("attendance_summaries", "horas_extra_dobles", "numeric(5,2) DEFAULT 0.00"),
    ("attendance_summaries", "horas_extra_triples", "numeric(5,2) DEFAULT 0.00"),
    ("attendance_summaries", "salida_automatica_aplicada", "boolean DEFAULT false"),
    ("biometric_users", "nombre_reloj", "varchar(100)"),
    ("shifts", "hora_inicio_comida", "time"),
    ("shifts", "hora_fin_comida", "time"),
    ("shifts", "minutos_comida", "integer DEFAULT 60"),
    ("shifts", "salida_automatica", "boolean DEFAULT false"),
    ("user_shifts", "updated_at", "timestamptz DEFAULT now()"),
]


def upgrade() -> None:
    for table, col, ddl in COLUMNS:
        op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ddl}")


def downgrade() -> None:
    # No se eliminan: en bases existentes estas columnas tienen datos previos a esta migración.
    pass
