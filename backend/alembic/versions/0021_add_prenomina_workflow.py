"""pre-nomina semanal: versiones selladas, conceptos, webhooks a nomina y acuses del trabajador

Revision ID: 0021_prenomina_workflow
Revises: 0020_schema_drift
Create Date: 2026-12-15 16:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0021_prenomina_workflow"
down_revision: Union[str, None] = "0020_schema_drift"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_AUDITED = ("payroll_period_snapshots", "payroll_concepts", "webhook_endpoints", "webhook_deliveries", "payroll_acknowledgments")

DEFAULT_CONCEPTS = [
    # codigo, nombre, tipo, unidad, orden
    ("TIEMPO_NO_LABORADO", "Tiempo no laborado (retardo fuera de tolerancia y salidas anticipadas)", "deduccion", "minutos", 10),
    ("FALTA_INJUSTIFICADA", "Falta injustificada", "deduccion", "dias", 20),
    ("PERMISO_SIN_GOCE", "Permiso sin goce de sueldo", "deduccion", "dias", 30),
    ("INCAPACIDAD", "Incapacidad IMSS", "deduccion", "dias", 40),
    ("HORAS_EXTRA_DOBLES", "Horas extra dobles (Art. 67)", "percepcion", "minutos", 50),
    ("HORAS_EXTRA_TRIPLES", "Horas extra triples (Art. 68)", "percepcion", "minutos", 60),
    ("PRIMA_DOMINICAL", "Prima dominical 25% (Art. 71)", "percepcion", "dias", 70),
    ("DESCANSO_LABORADO", "Día de descanso laborado (Art. 73)", "percepcion", "dias", 80),
    ("FESTIVO_LABORADO", "Día festivo laborado (Art. 75)", "percepcion", "dias", 90),
    ("VACACIONES", "Vacaciones disfrutadas", "informativo", "dias", 100),
    ("PERMISO_CON_GOCE", "Permiso con goce de sueldo", "informativo", "dias", 110),
    ("FALTA_JUSTIFICADA", "Falta justificada", "informativo", "dias", 120),
    ("RETARDO", "Retardo fuera de tolerancia (número de eventos)", "informativo", "eventos", 130),
]


def _run(sql: str) -> None:
    for stmt in sql.split(";;"):
        if stmt.strip():
            op.execute(stmt)


def upgrade() -> None:
    _run(
        """
        ALTER TABLE payroll_periods ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 0;;
        ALTER TABLE payroll_periods ADD COLUMN IF NOT EXISTS motivo_reapertura text NULL;;
        ALTER TABLE payroll_periods ADD COLUMN IF NOT EXISTS reabierto_por varchar(100) NULL;;
        ALTER TABLE payroll_periods ADD COLUMN IF NOT EXISTS reabierto_at timestamptz NULL;;
        ALTER TABLE payroll_periods ADD COLUMN IF NOT EXISTS enviado_at timestamptz NULL;;

        CREATE TABLE payroll_period_snapshots (
            id            uuid PRIMARY KEY,
            period_id     uuid NOT NULL REFERENCES payroll_periods(id) ON DELETE RESTRICT,
            version       integer NOT NULL,
            payload       text NOT NULL,
            payload_hash  char(64) NOT NULL,
            empleados     integer NOT NULL DEFAULT 0,
            seal_id       uuid NULL,
            created_by    varchar(150) NULL,
            created_at    timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_period_snapshot_version UNIQUE (period_id, version)
        );;
        CREATE INDEX ix_payroll_period_snapshots_period ON payroll_period_snapshots (period_id);;

        CREATE OR REPLACE FUNCTION fn_snapshot_guard() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: una versión cerrada de pre-nómina no puede borrarse.';
            END IF;
            IF (NEW.period_id, NEW.version, NEW.payload, NEW.payload_hash)
               IS DISTINCT FROM (OLD.period_id, OLD.version, OLD.payload, OLD.payload_hash) THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: una versión cerrada de pre-nómina no puede modificarse.';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;;
        CREATE TRIGGER trg_payroll_period_snapshots_guard
        BEFORE UPDATE OR DELETE ON payroll_period_snapshots
        FOR EACH ROW EXECUTE FUNCTION fn_snapshot_guard();;

        CREATE TABLE payroll_concepts (
            codigo         varchar(40) PRIMARY KEY,
            nombre         varchar(150) NOT NULL,
            tipo           varchar(20) NOT NULL CHECK (tipo IN ('percepcion', 'deduccion', 'informativo')),
            unidad         varchar(20) NOT NULL CHECK (unidad IN ('minutos', 'dias', 'eventos')),
            clave_externa  varchar(60) NULL,
            activo         boolean NOT NULL DEFAULT true,
            orden          integer NOT NULL DEFAULT 0,
            updated_at     timestamptz NOT NULL DEFAULT now()
        );;

        CREATE TABLE webhook_endpoints (
            id                 uuid PRIMARY KEY,
            nombre             varchar(100) NOT NULL,
            url                text NOT NULL,
            secret_enc         text NOT NULL,
            headers_enc        text NULL,
            eventos            jsonb NOT NULL DEFAULT '["prenomina.tiempos", "prenomina.incidencias"]'::jsonb,
            activo             boolean NOT NULL DEFAULT true,
            created_at         timestamptz NOT NULL DEFAULT now(),
            updated_at         timestamptz NOT NULL DEFAULT now()
        );;

        CREATE TABLE webhook_deliveries (
            id               uuid PRIMARY KEY,
            endpoint_id      uuid NOT NULL REFERENCES webhook_endpoints(id) ON DELETE RESTRICT,
            period_id        uuid NOT NULL REFERENCES payroll_periods(id) ON DELETE RESTRICT,
            snapshot_id      uuid NOT NULL REFERENCES payroll_period_snapshots(id) ON DELETE RESTRICT,
            version          integer NOT NULL,
            evento           varchar(60) NOT NULL,
            idempotency_key  varchar(200) NOT NULL,
            body_hash        char(64) NOT NULL,
            status           varchar(20) NOT NULL DEFAULT 'pendiente',
            attempts         integer NOT NULL DEFAULT 0,
            response_status  integer NULL,
            response_body    text NULL,
            last_error       text NULL,
            next_attempt_at  timestamptz NULL,
            created_at       timestamptz NOT NULL DEFAULT now(),
            delivered_at     timestamptz NULL,
            CONSTRAINT uq_webhook_delivery UNIQUE (endpoint_id, idempotency_key)
        );;
        CREATE INDEX ix_webhook_deliveries_period ON webhook_deliveries (period_id);;
        CREATE INDEX ix_webhook_deliveries_status ON webhook_deliveries (status);;

        CREATE TABLE payroll_acknowledgments (
            id              uuid PRIMARY KEY,
            period_id       uuid NOT NULL REFERENCES payroll_periods(id) ON DELETE RESTRICT,
            snapshot_id     uuid NOT NULL REFERENCES payroll_period_snapshots(id) ON DELETE RESTRICT,
            version         integer NOT NULL,
            pin             varchar(30) NOT NULL,
            folio           varchar(40) NOT NULL,
            documento_hash  char(64) NOT NULL,
            status          varchar(30) NOT NULL DEFAULT 'pendiente'
                            CHECK (status IN ('pendiente', 'firmado_conforme', 'firmado_con_observaciones', 'se_nego_a_firmar')),
            observaciones   text NULL,
            capturado_por   varchar(150) NULL,
            capturado_at    timestamptz NULL,
            created_at      timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_payroll_ack UNIQUE (period_id, version, pin),
            CONSTRAINT uq_payroll_ack_folio UNIQUE (folio)
        );;
        CREATE INDEX ix_payroll_acknowledgments_period ON payroll_acknowledgments (period_id)
        """
    )
    for t in NEW_AUDITED:
        op.execute(
            f"CREATE TRIGGER trg_{t}_ledger AFTER INSERT OR UPDATE OR DELETE ON {t} "
            f"FOR EACH ROW EXECUTE FUNCTION fn_audit_ledger();"
        )
    values = ", ".join(f"('{c}', '{n}', '{t}', '{u}', {o})" for c, n, t, u, o in DEFAULT_CONCEPTS)
    op.execute(f"INSERT INTO payroll_concepts (codigo, nombre, tipo, unidad, orden) VALUES {values} ON CONFLICT DO NOTHING")


def downgrade() -> None:
    for t in NEW_AUDITED:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{t}_ledger ON {t};")
    for t in ("payroll_acknowledgments", "webhook_deliveries", "webhook_endpoints", "payroll_concepts", "payroll_period_snapshots"):
        op.execute(f"DROP TABLE IF EXISTS {t};")
    op.execute("DROP FUNCTION IF EXISTS fn_snapshot_guard();")
    for c in ("enviado_at", "reabierto_at", "reabierto_por", "motivo_reapertura", "version"):
        op.execute(f"ALTER TABLE payroll_periods DROP COLUMN IF EXISTS {c};")
