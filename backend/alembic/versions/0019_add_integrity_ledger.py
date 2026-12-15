"""bitacora de integridad encadenada por hash (registro electronico de jornada, LFT art. 132 fr. XXXIV)

Revision ID: 0019_integrity_ledger
Revises: 0018_day_schedules
Create Date: 2026-12-15 12:00:00.000000

Diseño
------
- `integrity_ledger`: bitácora de SOLO ALTAS. Cada evento guarda el texto canónico del registro,
  su SHA-256 (payload_hash), el hash del evento anterior (prev_hash) y su propio hash (entry_hash):
      entry_hash = sha256( seq | entity_type | entity_id | action | payload_hash | prev_hash | recorded_at_utc )
  Alterar cualquier evento, o borrarlo, rompe la cadena a partir de ese punto.
- Los hashes se calculan DENTRO de PostgreSQL con triggers: ningún camino de la aplicación puede
  insertar una checada sin que quede encadenada.
- `attendance_logs` queda inmutable: no se puede borrar, truncar ni cambiar ningún dato de la checada
  (solo la bandera técnica `processed`, que no forma parte del registro).
- Tablas que afectan la jornada o la nómina (ajustes, horas extra, incidencias, turnos, horarios,
  asignaciones, permisos, periodos) registran en la bitácora cada alta, cambio y baja.
- `integrity_seals`: sellos diarios del último hash con un sello de tiempo RFC 3161 de un tercero.
  Un sello emitido no puede modificarse ni borrarse.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0019_integrity_ledger"
down_revision: Union[str, None] = "0018_day_schedules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def _run(sql: str) -> None:
    """asyncpg no admite varias sentencias por execute: se separan con la marca ';;'."""
    for stmt in sql.split(";;"):
        if stmt.strip():
            op.execute(stmt)


TS_FMT = """'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'"""

AUDITED_TABLES = (
    "attendance_adjustments",
    "overtime_authorizations",
    "employee_incidents",
    "shifts",
    "shift_day_schedules",
    "user_shifts",
    "time_replacement_permits",
    "break_schedule_overrides",
    "payroll_periods",
)


def upgrade() -> None:
    # Tablas que existían en producción pero ninguna migración creaba (una instalación nueva fallaba).
    # IF NOT EXISTS: en bases existentes no cambia nada.
    _run(
        """
        CREATE TABLE IF NOT EXISTS holidays (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            fecha date NOT NULL UNIQUE,
            nombre varchar(150) NOT NULL,
            tipo varchar(50) NOT NULL DEFAULT 'oficial_lft',
            con_goce_sueldo boolean NOT NULL DEFAULT true,
            requiere_checada boolean NOT NULL DEFAULT false,
            descripcion text,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );;
        CREATE TABLE IF NOT EXISTS overtime_authorizations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            biometric_user_id uuid NOT NULL REFERENCES biometric_users(id) ON DELETE CASCADE,
            fecha date NOT NULL,
            horas_detectadas numeric(5,2) NOT NULL DEFAULT 0.00,
            horas_autorizadas numeric(5,2) NOT NULL DEFAULT 0.00,
            tipo varchar(20) NOT NULL DEFAULT 'doble',
            status varchar(20) NOT NULL DEFAULT 'pendiente',
            motivo varchar(255),
            aprobado_por varchar(100),
            aprobado_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_overtime_user_date UNIQUE (biometric_user_id, fecha)
        )
        """
    )
    _run(
        """
        CREATE TABLE integrity_ledger (
            seq           bigint PRIMARY KEY,
            entity_type   varchar(60)  NOT NULL,
            entity_id     uuid         NULL,
            action        varchar(20)  NOT NULL,
            canonical     text         NOT NULL,
            payload_hash  char(64)     NOT NULL,
            prev_hash     char(64)     NOT NULL,
            entry_hash    char(64)     NOT NULL UNIQUE,
            recorded_at   timestamptz  NOT NULL,
            actor         varchar(150) NULL
        );;
        CREATE INDEX ix_integrity_ledger_entity ON integrity_ledger (entity_type, entity_id);;
        CREATE INDEX ix_integrity_ledger_recorded_at ON integrity_ledger (recorded_at);;

        CREATE TABLE integrity_ledger_head (
            id        int PRIMARY KEY CHECK (id = 1),
            last_seq  bigint   NOT NULL,
            last_hash char(64) NOT NULL
        );;
        INSERT INTO integrity_ledger_head (id, last_seq, last_hash) VALUES (1, 0, repeat('0', 64));
        """
    )

    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION fn_ledger_append(
            p_entity_type text, p_entity_id uuid, p_action text, p_canonical text, p_actor text
        ) RETURNS char(64) AS $$
        DECLARE
            v_last_seq  bigint;
            v_last_hash char(64);
            v_seq       bigint;
            v_payload   char(64);
            v_entry     char(64);
            v_at        timestamptz := date_trunc('microseconds', clock_timestamp());
        BEGIN
            -- Serializa las altas: el renglón único de la cabeza se bloquea hasta el COMMIT.
            SELECT last_seq, last_hash INTO v_last_seq, v_last_hash
              FROM integrity_ledger_head WHERE id = 1 FOR UPDATE;
            v_seq := v_last_seq + 1;
            v_payload := encode(sha256(convert_to(p_canonical, 'UTF8')), 'hex');
            v_entry := encode(sha256(convert_to(concat_ws('|',
                v_seq::text, p_entity_type, coalesce(p_entity_id::text, ''), p_action,
                v_payload, v_last_hash, to_char(v_at AT TIME ZONE 'UTC', {TS_FMT})
            ), 'UTF8')), 'hex');
            INSERT INTO integrity_ledger (seq, entity_type, entity_id, action, canonical, payload_hash,
                                          prev_hash, entry_hash, recorded_at, actor)
            VALUES (v_seq, p_entity_type, p_entity_id, p_action, p_canonical, v_payload,
                    v_last_hash, v_entry, v_at, p_actor);
            UPDATE integrity_ledger_head SET last_seq = v_seq, last_hash = v_entry WHERE id = 1;
            RETURN v_entry;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Texto canónico de una checada: estable y reproducible por el verificador en Python.
    _run(
        f"""
        CREATE OR REPLACE FUNCTION fn_attendance_canonical(r attendance_logs) RETURNS text AS $$
            SELECT json_build_object(
                'id', r.id,
                'device_id', r.device_id,
                'pin', r.pin,
                'punch_time', to_char(r.punch_time AT TIME ZONE 'UTC', {TS_FMT}),
                'status', r.status,
                'verify_mode', r.verify_mode,
                'workcode', r.workcode,
                'raw_line', r.raw_line,
                'is_manual', r.is_manual,
                'manual_reason', r.manual_reason,
                'operator', r.operator,
                'received_at', to_char(r.created_at AT TIME ZONE 'UTC', {TS_FMT})
            )::text
        $$ LANGUAGE sql STABLE;;

        CREATE OR REPLACE FUNCTION fn_attendance_ledger() RETURNS trigger AS $$
        BEGIN
            PERFORM fn_ledger_append('attendance_log', NEW.id, 'insert', fn_attendance_canonical(NEW),
                                     coalesce(NEW.operator, 'dispositivo'));
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;;

        CREATE TRIGGER trg_attendance_ledger
        AFTER INSERT ON attendance_logs
        FOR EACH ROW EXECUTE FUNCTION fn_attendance_ledger();
        """
    )

    # attendance_logs: inmutable salvo la bandera técnica `processed`.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_attendance_log_identity_update()
        RETURNS TRIGGER AS $$
        BEGIN
            IF (NEW.id, NEW.device_id, NEW.pin, NEW.punch_time, NEW.status, NEW.verify_mode, NEW.workcode,
                NEW.raw_line, NEW.is_manual, NEW.manual_reason, NEW.operator, NEW.created_at)
               IS DISTINCT FROM
               (OLD.id, OLD.device_id, OLD.pin, OLD.punch_time, OLD.status, OLD.verify_mode, OLD.workcode,
                OLD.raw_line, OLD.is_manual, OLD.manual_reason, OLD.operator, OLD.created_at) THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: las checadas no pueden modificarse. Registre un ajuste autorizado (attendance_adjustments).';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Bitácora y sellos: nunca se modifican ni se borran.
    _run(
        """
        CREATE OR REPLACE FUNCTION fn_ledger_immutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'REGISTRO-INMUTABLE: la bitácora de integridad no admite % ', TG_OP;
        END;
        $$ LANGUAGE plpgsql;;

        CREATE TRIGGER trg_integrity_ledger_immutable
        BEFORE UPDATE OR DELETE ON integrity_ledger
        FOR EACH ROW EXECUTE FUNCTION fn_ledger_immutable();;
        CREATE TRIGGER trg_integrity_ledger_no_truncate
        BEFORE TRUNCATE ON integrity_ledger
        FOR EACH STATEMENT EXECUTE FUNCTION fn_ledger_immutable();
        """
    )

    # Auditoría genérica de tablas que afectan jornada y nómina.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_audit_ledger() RETURNS trigger AS $$
        DECLARE
            v_row jsonb;
            v_id  uuid;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                v_row := to_jsonb(OLD);
            ELSE
                v_row := to_jsonb(NEW);
            END IF;
            BEGIN
                v_id := (v_row ->> 'id')::uuid;
            EXCEPTION WHEN others THEN
                v_id := NULL;
            END;
            PERFORM fn_ledger_append(TG_TABLE_NAME, v_id, lower(TG_OP), v_row::text,
                                     NULLIF(current_setting('adms.actor', true), ''));
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for t in AUDITED_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{t}_ledger AFTER INSERT OR UPDATE OR DELETE ON {t} "
            f"FOR EACH ROW EXECUTE FUNCTION fn_audit_ledger();"
        )

    # Sellos de tiempo RFC 3161
    _run(
        """
        CREATE TABLE integrity_seals (
            id            uuid PRIMARY KEY,
            sealed_date   date         NOT NULL,
            from_seq      bigint       NOT NULL,
            to_seq        bigint       NOT NULL,
            head_hash     char(64)     NOT NULL,
            statement     text         NOT NULL,
            digest        char(64)     NOT NULL,
            motivo        varchar(60)  NOT NULL DEFAULT 'diario',
            status        varchar(20)  NOT NULL DEFAULT 'pendiente',
            tsa_url       text         NULL,
            tsa_token     bytea        NULL,
            tsa_gen_time  timestamptz  NULL,
            tsa_serial    text         NULL,
            attempts      int          NOT NULL DEFAULT 0,
            last_error    text         NULL,
            created_at    timestamptz  NOT NULL DEFAULT now(),
            sealed_at     timestamptz  NULL
        );;
        CREATE INDEX ix_integrity_seals_date ON integrity_seals (sealed_date);;
        CREATE INDEX ix_integrity_seals_to_seq ON integrity_seals (to_seq);;

        CREATE OR REPLACE FUNCTION fn_seal_guard() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: los sellos no pueden borrarse.';
            END IF;
            IF OLD.status = 'sellado' THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: un sello emitido no puede modificarse.';
            END IF;
            IF (NEW.sealed_date, NEW.from_seq, NEW.to_seq, NEW.head_hash, NEW.statement, NEW.digest)
               IS DISTINCT FROM
               (OLD.sealed_date, OLD.from_seq, OLD.to_seq, OLD.head_hash, OLD.statement, OLD.digest) THEN
                RAISE EXCEPTION 'REGISTRO-INMUTABLE: el contenido sellado no puede cambiar.';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;;

        CREATE TRIGGER trg_integrity_seals_guard
        BEFORE UPDATE OR DELETE ON integrity_seals
        FOR EACH ROW EXECUTE FUNCTION fn_seal_guard();
        """
    )

    # Incorporación (backfill) de lo existente: acta de génesis + checadas + estado actual de tablas auditadas.
    op.execute(
        """
        DO $$
        DECLARE
            r attendance_logs;
            t text;
            rec record;
        BEGIN
            PERFORM fn_ledger_append('genesis', NULL, 'genesis', json_build_object(
                'evento', 'Inicio de la bitácora de integridad del registro electrónico de jornada',
                'fundamento', 'LFT art. 132 fr. XXXIV (DOF 01-05-2026)',
                'checadas_existentes', (SELECT count(*) FROM attendance_logs),
                'nota', 'Las checadas previas a esta fecha se incorporan como backfill. La migración 0016 eliminó checadas duplicadas exactas (mismo dispositivo, PIN y hora) antes de esta bitácora.'
            )::text, 'migracion_0019');

            FOR r IN SELECT * FROM attendance_logs ORDER BY created_at, id LOOP
                PERFORM fn_ledger_append('attendance_log', r.id, 'backfill', fn_attendance_canonical(r), 'migracion_0019');
            END LOOP;
        END $$;
        """
    )
    for t in AUDITED_TABLES:
        op.execute(
            f"""
            DO $$
            DECLARE rec record;
            BEGIN
                FOR rec IN SELECT to_jsonb(x) AS j FROM {t} x ORDER BY x.id LOOP
                    PERFORM fn_ledger_append('{t}', (rec.j ->> 'id')::uuid, 'backfill', rec.j::text, 'migracion_0019');
                END LOOP;
            END $$;
            """
        )


def downgrade() -> None:
    for t in AUDITED_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{t}_ledger ON {t};")
    op.execute("DROP TRIGGER IF EXISTS trg_attendance_ledger ON attendance_logs;")
    op.execute("DROP FUNCTION IF EXISTS fn_attendance_ledger();")
    op.execute("DROP FUNCTION IF EXISTS fn_audit_ledger();")
    op.execute("DROP TABLE IF EXISTS integrity_seals;")
    op.execute("DROP FUNCTION IF EXISTS fn_seal_guard();")
    op.execute("DROP TABLE IF EXISTS integrity_ledger;")
    op.execute("DROP TABLE IF EXISTS integrity_ledger_head;")
    op.execute("DROP FUNCTION IF EXISTS fn_ledger_immutable();")
    op.execute("DROP FUNCTION IF EXISTS fn_ledger_append(text, uuid, text, text, text);")
    op.execute("DROP FUNCTION IF EXISTS fn_attendance_canonical(attendance_logs);")
    # Restaurar la protección previa (0008): solo punch_time, pin y device_id
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_attendance_log_identity_update()
        RETURNS TRIGGER AS $$
        BEGIN
            IF (NEW.punch_time IS DISTINCT FROM OLD.punch_time) THEN
                RAISE EXCEPTION 'AUD-005: Prohibido modificar punch_time en attendance_logs.';
            END IF;
            IF (NEW.pin IS DISTINCT FROM OLD.pin) THEN
                RAISE EXCEPTION 'AUD-005: Prohibido modificar pin en attendance_logs.';
            END IF;
            IF (NEW.device_id IS DISTINCT FROM OLD.device_id) THEN
                RAISE EXCEPTION 'AUD-005: Prohibido modificar device_id en attendance_logs.';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
