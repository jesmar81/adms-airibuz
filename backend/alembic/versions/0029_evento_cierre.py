"""Contrato con Frappe: al publicar se envían tiempos e incidencias; al cerrar, `prenomina.cierre`.

- webhook_deliveries.body: cuerpo congelado para eventos que no salen tal cual de una versión
  (prenomina.cierre lleva la fecha de cierre).
- Los destinos dejan de recibir `prenomina.publicada` (Frappe no lo usa) y reciben `prenomina.cierre`.

Revision ID: 0029_evento_cierre
Revises: 0028_publicacion_y_reclamaciones
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0029_evento_cierre"
down_revision: Union[str, None] = "0028_publicacion_y_reclamaciones"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE webhook_deliveries ADD COLUMN body text NULL")
    op.execute("""
        UPDATE webhook_endpoints SET eventos = (eventos - 'prenomina.publicada') || '["prenomina.cierre"]'::jsonb
        WHERE NOT eventos ? 'prenomina.cierre'
    """)
    op.execute("""
        ALTER TABLE webhook_endpoints ALTER COLUMN eventos SET DEFAULT
        '["prenomina.tiempos", "prenomina.incidencias", "prenomina.cierre", "correccion.resuelta"]'::jsonb
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE webhook_endpoints ALTER COLUMN eventos SET DEFAULT
        '["prenomina.publicada", "prenomina.tiempos", "prenomina.incidencias", "correccion.resuelta"]'::jsonb
    """)
    op.execute("UPDATE webhook_endpoints SET eventos = (eventos - 'prenomina.cierre') || '[\"prenomina.publicada\"]'::jsonb")
    op.execute("ALTER TABLE webhook_deliveries DROP COLUMN IF EXISTS body")
