"""Consentimiento del trabajador para el tratamiento de su huella (LFPDPPP 2025, art. 8).

Cada otorgamiento o revocación es un renglón nuevo e inmutable (no se edita ni se borra) y queda en la
bitácora de integridad. El estado vigente de un trabajador es su último renglón.

Revision ID: 0033_consentimiento_datos
Revises: 0032_alertas_sistema
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0033_consentimiento_datos"
down_revision: Union[str, None] = "0032_alertas_sistema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for sql in (
        """
        CREATE TABLE privacy_consents (
            id                 uuid PRIMARY KEY,
            folio              varchar(30) NOT NULL UNIQUE,
            pin                varchar(30) NOT NULL,
            tipo               varchar(10) NOT NULL CHECK (tipo IN ('otorgado', 'revocado')),
            biometrico_reloj   boolean NOT NULL,
            huella_documentos  boolean NOT NULL,
            aviso_version      varchar(20) NOT NULL,
            aviso_sha256       char(64) NOT NULL,
            fecha_firma        date NOT NULL,
            observaciones      text NULL,
            capturado_por      varchar(150) NOT NULL,
            capturado_at       timestamptz NOT NULL DEFAULT now()
        )
        """,
        "CREATE INDEX ix_privacy_consents_pin ON privacy_consents (pin, capturado_at)",
        """
        CREATE OR REPLACE FUNCTION fn_privacy_consent_guard() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'REGISTRO-INMUTABLE: un consentimiento firmado no se modifica ni se borra; registre una revocación.';
        END;
        $$ LANGUAGE plpgsql
        """,
        """
        CREATE TRIGGER trg_privacy_consents_guard BEFORE UPDATE OR DELETE ON privacy_consents
        FOR EACH ROW EXECUTE FUNCTION fn_privacy_consent_guard()
        """,
        """
        CREATE TRIGGER trg_privacy_consents_ledger AFTER INSERT OR UPDATE OR DELETE ON privacy_consents
        FOR EACH ROW EXECUTE FUNCTION fn_audit_ledger()
        """,
        "REVOKE UPDATE, DELETE, TRUNCATE ON privacy_consents FROM adms_app",
    ):
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS privacy_consents")
    op.execute("DROP FUNCTION IF EXISTS fn_privacy_consent_guard()")
