"""Datos del trabajador y del patrón en la bitácora de integridad (Disposiciones STPS DOF 16-12-2026).

- biometric_users.puesto: puesto o categoría (dato obligatorio del registro).
- Cada alta, cambio relevante y baja de un trabajador queda en la bitácora encadenada. Para no volver
  inmutables los datos personales (supresión ARCO, LFPDPPP), la bitácora guarda el SHA-256 de nombre,
  CURP, RFC y NSS, no su texto: prueba cuál era el dato sin conservarlo para siempre.
- Los cambios técnicos (sincronización con el reloj, foto, grupo) no generan evento.
- Un trabajador no puede borrarse: se da de baja (retención de al menos un año después de la baja).
- app_settings (datos del patrón y parámetros) también queda auditado.
- registry_exports: cada registro exportado (PDF/CSV/JSON) con el SHA-256 del documento y quién lo generó,
  encadenado en la bitácora: el documento entregado a la autoridad se puede verificar después.

Revision ID: 0027_worker_data_ledger
Revises: 0026_device_ip_pinning
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0027_worker_data_ledger"
down_revision: Union[str, None] = "0026_device_ip_pinning"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS_FMT = """'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'"""


def upgrade() -> None:
    op.add_column("biometric_users", sa.Column("puesto", sa.String(100), nullable=True))

    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_worker_canonical(r biometric_users) RETURNS jsonb AS $$
            SELECT jsonb_build_object(
                'id', r.id,
                'pin', r.pin,
                'numero_trabajador', r.numero_trabajador,
                'nombre_sha256', CASE WHEN coalesce(nullif(concat_ws(' ', r.nombres, r.apellido_paterno, r.apellido_materno), ''), r.name) IS NULL THEN NULL
                    ELSE encode(sha256(convert_to(upper(coalesce(nullif(concat_ws(' ', r.nombres, r.apellido_paterno, r.apellido_materno), ''), r.name)), 'UTF8')), 'hex') END,
                'curp_sha256', CASE WHEN r.curp IS NULL THEN NULL ELSE encode(sha256(convert_to(upper(r.curp), 'UTF8')), 'hex') END,
                'rfc_sha256', CASE WHEN r.rfc IS NULL THEN NULL ELSE encode(sha256(convert_to(upper(r.rfc), 'UTF8')), 'hex') END,
                'nss_sha256', CASE WHEN r.nss_imss IS NULL THEN NULL ELSE encode(sha256(convert_to(r.nss_imss, 'UTF8')), 'hex') END,
                'puesto', r.puesto,
                'fecha_alta', r.fecha_alta,
                'fecha_baja', r.fecha_baja,
                'motivo_baja', r.motivo_baja,
                'activo', r.is_active
            )
        $$ LANGUAGE sql STABLE
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_worker_ledger() RETURNS trigger AS $$
        DECLARE
            v_new jsonb;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: un trabajador no puede borrarse; dalo de baja (la ley exige conservar su registro).';
            END IF;
            v_new := fn_worker_canonical(NEW);
            IF TG_OP = 'UPDATE' AND v_new = fn_worker_canonical(OLD) THEN
                RETURN NULL;  -- cambio técnico (sincronización, foto): no es dato del registro
            END IF;
            PERFORM fn_ledger_append('biometric_users', NEW.id, lower(TG_OP), v_new::text,
                                     NULLIF(current_setting('adms.actor', true), ''));
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_worker_no_delete() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'REGISTRO-INMUTABLE: un trabajador no puede borrarse; dalo de baja (la ley exige conservar su registro).';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER trg_biometric_users_no_delete BEFORE DELETE ON biometric_users "
        "FOR EACH ROW EXECUTE FUNCTION fn_worker_no_delete()"
    )
    op.execute(
        "CREATE TRIGGER trg_biometric_users_ledger AFTER INSERT OR UPDATE ON biometric_users "
        "FOR EACH ROW EXECUTE FUNCTION fn_worker_ledger()"
    )
    op.execute(
        "CREATE TRIGGER trg_app_settings_ledger AFTER INSERT OR UPDATE OR DELETE ON app_settings "
        "FOR EACH ROW EXECUTE FUNCTION fn_audit_ledger()"
    )
    op.execute(
        """
        CREATE TABLE registry_exports (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            desde date NOT NULL,
            hasta date NOT NULL,
            pin varchar(30) NULL,
            formato varchar(10) NOT NULL,
            documento_sha256 char(64) NOT NULL,
            datos_sha256 char(64) NOT NULL,
            generado_por varchar(150) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_registry_exports_doc ON registry_exports (documento_sha256)")
    op.execute("CREATE INDEX ix_registry_exports_datos ON registry_exports (datos_sha256)")
    op.execute(
        "CREATE TRIGGER trg_registry_exports_ledger AFTER INSERT OR UPDATE OR DELETE ON registry_exports "
        "FOR EACH ROW EXECUTE FUNCTION fn_audit_ledger()"
    )
    op.execute(
        "CREATE TRIGGER trg_registry_exports_immutable BEFORE UPDATE OR DELETE ON registry_exports "
        "FOR EACH ROW EXECUTE FUNCTION fn_ledger_immutable()"
    )
    op.execute("GRANT SELECT, INSERT ON registry_exports TO adms_app")
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON registry_exports FROM adms_app")
    # Estado actual de los trabajadores como punto de partida.
    op.execute(
        """
        DO $$
        DECLARE r biometric_users;
        BEGIN
            FOR r IN SELECT * FROM biometric_users ORDER BY created_at, id LOOP
                PERFORM fn_ledger_append('biometric_users', r.id, 'backfill', fn_worker_canonical(r)::text, 'migracion_0027');
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    # La bitácora es de solo altas: los eventos ya escritos se conservan.
    op.execute("DROP TABLE IF EXISTS registry_exports")
    op.execute("DROP TRIGGER IF EXISTS trg_app_settings_ledger ON app_settings")
    op.execute("DROP TRIGGER IF EXISTS trg_biometric_users_ledger ON biometric_users")
    op.execute("DROP TRIGGER IF EXISTS trg_biometric_users_no_delete ON biometric_users")
    op.execute("DROP FUNCTION IF EXISTS fn_worker_no_delete()")
    op.execute("DROP FUNCTION IF EXISTS fn_worker_ledger()")
    op.execute("DROP FUNCTION IF EXISTS fn_worker_canonical(biometric_users)")
    op.drop_column("biometric_users", "puesto")
