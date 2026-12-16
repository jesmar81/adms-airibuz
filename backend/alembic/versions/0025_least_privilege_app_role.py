"""Rol de aplicación con privilegios mínimos (adms_app).

La aplicación (API y workers) deja de conectarse como superusuario. Con adms_app:
- No puede desactivar ni borrar triggers, ni alterar tablas o funciones (no es dueño de nada).
- No puede usar TRUNCATE (que no dispara los triggers de fila).
- No puede escribir directamente en la bitácora de integridad: solo los triggers lo hacen, porque
  sus funciones corren como el dueño (SECURITY DEFINER con search_path fijo).
- No puede borrar checadas, ajustes, sellos ni versiones de pre-nómina.

El rol se crea SIN contraseña (no puede entrar hasta que se le asigne una fuera de la migración).
Las migraciones siguen corriendo con el dueño (MIGRATION_DATABASE_URL).

Revision ID: 0025_least_privilege_app_role
Revises: 0024_permiso_con_goce_parcial
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0025_least_privilege_app_role"
down_revision: Union[str, None] = "0024_permiso_con_goce_parcial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP = "adms_app"
# Funciones de trigger que escriben en la bitácora: corren con los privilegios del dueño.
LEDGER_FUNCS = ("fn_attendance_ledger()", "fn_audit_ledger()", "fn_ledger_append")
# Tablas que la aplicación solo lee.
READ_ONLY = ("integrity_ledger", "integrity_ledger_head")
# Tablas en las que la aplicación nunca borra.
NO_DELETE = ("attendance_logs", "attendance_adjustments", "integrity_seals", "payroll_period_snapshots",
             "payroll_acknowledgments", "webhook_deliveries")


_EXEC_APPEND = """
    DO $$
    DECLARE s text;
    BEGIN
        FOR s IN SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                 WHERE n.nspname = 'public' AND p.proname = 'fn_ledger_append' LOOP
            EXECUTE '{0} EXECUTE ON FUNCTION ' || s || ' {1} PUBLIC';
        END LOOP;
    END $$;
"""


def _func_signatures(name: str) -> str:
    return (f"SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            f"WHERE n.nspname = 'public' AND p.proname = '{name.split('(')[0]}'")


def upgrade() -> None:
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP}') THEN
                CREATE ROLE {APP} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
            ELSE
                ALTER ROLE {APP} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
            END IF;
        END $$;
    """)
    op.execute(f"DO $$ BEGIN EXECUTE format('GRANT CONNECT ON DATABASE %I TO {APP}', current_database()); END $$;")
    op.execute(f"REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP}")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP}")
    for t in READ_ONLY:
        op.execute(f"REVOKE INSERT, UPDATE, DELETE ON {t} FROM {APP}")
    for t in NO_DELETE:
        op.execute(f"REVOKE DELETE ON {t} FROM {APP}")
    op.execute(f"REVOKE ALL ON alembic_version FROM {APP}")
    # Tablas futuras creadas por el dueño en migraciones: permisos básicos (sin TRUNCATE/TRIGGER).
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP}")
    # Las funciones de la bitácora corren como su dueño y con search_path fijo.
    for f in LEDGER_FUNCS:
        op.execute(f"""
            DO $$
            DECLARE s text;
            BEGIN
                FOR s IN {_func_signatures(f)} LOOP
                    EXECUTE 'ALTER FUNCTION ' || s || ' SECURITY DEFINER SET search_path = public, pg_temp';
                END LOOP;
            END $$;
        """)
    # Nadie puede llamar directamente a la función que agrega renglones a la bitácora (solo los triggers).
    op.execute(_EXEC_APPEND.format("REVOKE", "FROM"))


def downgrade() -> None:
    for f in LEDGER_FUNCS:
        op.execute(f"""
            DO $$
            DECLARE s text;
            BEGIN
                FOR s IN {_func_signatures(f)} LOOP
                    EXECUTE 'ALTER FUNCTION ' || s || ' SECURITY INVOKER RESET search_path';
                END LOOP;
            END $$;
        """)
    op.execute(f"{_EXEC_APPEND.format('GRANT', 'TO')}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {APP}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {APP}")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {APP}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP}")
    op.execute(f"DO $$ BEGIN EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM {APP}', current_database()); END $$;")
    # El rol no se borra aquí: es de todo el servidor y puede tener permisos en otras bases.
