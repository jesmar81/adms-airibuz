"""Flujo semanal: publicar → plazo de reclamaciones → cierre automático; reclamaciones del trabajador.

- payroll_periods: publicado_por/at (se manda a Frappe para que el trabajador vea y firme sus tiempos),
  reclamaciones_hasta (fin del plazo para reclamar), cierre_programado (cuándo se cierra solo) y
  cierre_bloqueo (por qué el cierre automático no pudo hacerse).
- correction_requests: reclamaciones del trabajador (desde el portal de Frappe, en persona o anotadas
  en el acuse). Quedan en la bitácora; no se borran; una vez resueltas no cambian.
- webhook_deliveries.correction_id: la respuesta `correccion.resuelta` que se devuelve a Frappe.

Revision ID: 0028_publicacion_y_reclamaciones
Revises: 0027_worker_data_ledger
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0028_publicacion_y_reclamaciones"
down_revision: Union[str, None] = "0027_worker_data_ledger"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for stmt in (
        "ALTER TABLE payroll_periods ADD COLUMN publicado_por varchar(150) NULL",
        "ALTER TABLE payroll_periods ADD COLUMN publicado_at timestamptz NULL",
        "ALTER TABLE payroll_periods ADD COLUMN reclamaciones_hasta timestamptz NULL",
        "ALTER TABLE payroll_periods ADD COLUMN cierre_programado timestamptz NULL",
        "ALTER TABLE payroll_periods ADD COLUMN cierre_bloqueo text NULL",
        """
        CREATE TABLE correction_requests (
            id                 uuid PRIMARY KEY,
            folio              varchar(40) NOT NULL UNIQUE,
            solicitud_id       varchar(80) NULL UNIQUE,
            origen             varchar(20) NOT NULL CHECK (origen IN ('frappe', 'presencial', 'acuse')),
            period_id          uuid NOT NULL REFERENCES payroll_periods(id) ON DELETE RESTRICT,
            version            integer NOT NULL,
            pin                varchar(30) NOT NULL,
            fecha              date NULL,
            tipo               varchar(30) NOT NULL,
            hora_propuesta     varchar(5) NULL,
            sentido_propuesto  varchar(30) NULL,
            motivo             text NOT NULL,
            solicitado_por     varchar(150) NULL,
            solicitado_en      timestamptz NOT NULL,
            referencia         jsonb NULL,
            body_sha256        char(64) NULL,
            estatus            varchar(20) NOT NULL DEFAULT 'pendiente'
                               CHECK (estatus IN ('pendiente', 'aprobada', 'rechazada')),
            resuelto_por       varchar(150) NULL,
            resuelto_en        timestamptz NULL,
            comentario         text NULL,
            resolucion         text NULL,
            resolucion_sha256  char(64) NULL,
            capturado_por      varchar(150) NULL,
            created_at         timestamptz NOT NULL DEFAULT now()
        )
        """,
        "CREATE INDEX ix_correction_requests_period ON correction_requests (period_id, estatus)",
        """
        CREATE OR REPLACE FUNCTION fn_correction_guard() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: una reclamación del trabajador no puede borrarse.';
            END IF;
            IF OLD.estatus <> 'pendiente' THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: la reclamación % ya fue resuelta y no puede modificarse.', OLD.folio;
            END IF;
            IF (NEW.folio, NEW.solicitud_id, NEW.origen, NEW.period_id, NEW.version, NEW.pin, NEW.fecha, NEW.tipo,
                NEW.hora_propuesta, NEW.sentido_propuesto, NEW.motivo, NEW.solicitado_por, NEW.solicitado_en,
                NEW.referencia, NEW.body_sha256)
               IS DISTINCT FROM
               (OLD.folio, OLD.solicitud_id, OLD.origen, OLD.period_id, OLD.version, OLD.pin, OLD.fecha, OLD.tipo,
                OLD.hora_propuesta, OLD.sentido_propuesto, OLD.motivo, OLD.solicitado_por, OLD.solicitado_en,
                OLD.referencia, OLD.body_sha256) THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: lo que el trabajador reclamó no puede modificarse.';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """,
        """
        CREATE TRIGGER trg_correction_requests_guard
        BEFORE UPDATE OR DELETE ON correction_requests
        FOR EACH ROW EXECUTE FUNCTION fn_correction_guard()
        """,
        """
        CREATE TRIGGER trg_correction_requests_ledger AFTER INSERT OR UPDATE OR DELETE ON correction_requests
        FOR EACH ROW EXECUTE FUNCTION fn_audit_ledger()
        """,
        "REVOKE DELETE, TRUNCATE ON correction_requests FROM adms_app",
        "ALTER TABLE webhook_deliveries ADD COLUMN correction_id uuid NULL REFERENCES correction_requests(id) ON DELETE RESTRICT",
        # Destinos ya dados de alta: también reciben la publicación y la respuesta a reclamaciones.
        """
        UPDATE webhook_endpoints SET eventos = eventos || '["prenomina.publicada", "correccion.resuelta"]'::jsonb
        WHERE NOT eventos ? 'prenomina.publicada'
        """,
        """
        ALTER TABLE webhook_endpoints ALTER COLUMN eventos SET DEFAULT
        '["prenomina.publicada", "prenomina.tiempos", "prenomina.incidencias", "correccion.resuelta"]'::jsonb
        """,
    ):
        op.execute(stmt)


def downgrade() -> None:
    for stmt in (
        """
        ALTER TABLE webhook_endpoints ALTER COLUMN eventos SET DEFAULT
        '["prenomina.tiempos", "prenomina.incidencias"]'::jsonb
        """,
        "UPDATE webhook_endpoints SET eventos = eventos - 'prenomina.publicada' - 'correccion.resuelta'",
        "ALTER TABLE webhook_deliveries DROP COLUMN IF EXISTS correction_id",
        "DROP TABLE IF EXISTS correction_requests",
        "DROP FUNCTION IF EXISTS fn_correction_guard()",
        "ALTER TABLE payroll_periods DROP COLUMN IF EXISTS cierre_bloqueo",
        "ALTER TABLE payroll_periods DROP COLUMN IF EXISTS cierre_programado",
        "ALTER TABLE payroll_periods DROP COLUMN IF EXISTS reclamaciones_hasta",
        "ALTER TABLE payroll_periods DROP COLUMN IF EXISTS publicado_at",
        "ALTER TABLE payroll_periods DROP COLUMN IF EXISTS publicado_por",
    ):
        op.execute(stmt)
