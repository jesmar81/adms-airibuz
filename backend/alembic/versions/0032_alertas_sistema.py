"""Alertas del sistema: reloj desconectado, respaldo fallido, envío a nómina con error.

Una alerta se abre una sola vez por causa (clave) y se cierra sola cuando la causa desaparece.

Revision ID: 0032_alertas_sistema
Revises: 0031_indices_consultas
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0032_alertas_sistema"
down_revision: Union[str, None] = "0031_indices_consultas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE system_alerts (
            id uuid PRIMARY KEY,
            tipo varchar(40) NOT NULL,
            clave varchar(120) NOT NULL,
            nivel varchar(10) NOT NULL DEFAULT 'alta',
            titulo varchar(200) NOT NULL,
            detalle text NULL,
            abierta_at timestamptz NOT NULL DEFAULT now(),
            cerrada_at timestamptz NULL,
            notificada_apertura boolean NOT NULL DEFAULT false,
            notificada_cierre boolean NOT NULL DEFAULT false
        )
    """)
    # Solo una alerta abierta por causa.
    op.execute("CREATE UNIQUE INDEX uq_system_alerts_abierta ON system_alerts (clave) WHERE cerrada_at IS NULL")
    op.execute("CREATE INDEX ix_system_alerts_abierta_at ON system_alerts (abierta_at)")
    op.execute("GRANT SELECT, INSERT, UPDATE ON system_alerts TO adms_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS system_alerts")
