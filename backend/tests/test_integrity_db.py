"""
Pruebas de integración de la bitácora de integridad contra PostgreSQL real.

Se ejecutan SOLO si se define INTEGRATION_DATABASE_URL apuntando a una base DESECHABLE ya migrada
(nunca a la base de operación), p. ej.:
    INTEGRATION_DATABASE_URL=postgresql://adms_user:***@db:5432/adms_test pytest tests/test_integrity_db.py
Cada prueba corre dentro de una transacción que se revierte al final.
"""
import json
import os
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio

from app.services.integrity import (
    GENESIS_PREV_HASH,
    LedgerEntry,
    compare_attendance,
    compute_entry_hash,
    sha256_hex,
    verify_chain,
)

DB_URL = os.environ.get("INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="INTEGRATION_DATABASE_URL no definido")

if DB_URL and DB_URL.rstrip("/").split("/")[-1] in ("adms_db",):
    raise RuntimeError("INTEGRATION_DATABASE_URL apunta a la base de operación; use una base desechable.")


@pytest_asyncio.fixture
async def conn():
    import asyncpg
    c = await asyncpg.connect(DB_URL.replace("postgresql+asyncpg://", "postgresql://"))
    tr = c.transaction()
    await tr.start()
    try:
        yield c
    finally:
        await tr.rollback()
        await c.close()


async def _insert_log(c, pin="T-1", status=0, operator=None):
    lid = uuid.uuid4()
    await c.execute(
        "INSERT INTO attendance_logs (id, device_id, pin, punch_time, status, verify_mode, raw_line, processed, is_manual, operator, created_at) "
        "VALUES ($1, NULL, $2, $3, $4, 1, $5, false, false, $6, now())",
        lid, pin, datetime(2027, 1, 4, 14, 0, 5, 123456, tzinfo=timezone.utc), status, f"{pin}\t2027-01-04 08:00:05\t0\t1", operator,
    )
    return lid


async def _expect_immutable(c, sql, *args):
    """Lo rechaza el trigger de inmutabilidad o, antes, la falta de permiso del rol de la aplicación."""
    import asyncpg
    with pytest.raises((asyncpg.exceptions.RaiseError, asyncpg.exceptions.InsufficientPrivilegeError)) as exc:
        async with c.transaction():  # savepoint
            await c.execute(sql, *args)
    if isinstance(exc.value, asyncpg.exceptions.RaiseError):
        assert "REGISTRO-INMUTABLE" in str(exc.value)


@pytest.mark.asyncio
async def test_insert_creates_chained_ledger_entry(conn):
    head_before = await conn.fetchrow("SELECT last_seq, last_hash FROM integrity_ledger_head")
    lid = await _insert_log(conn)
    e = await conn.fetchrow("SELECT * FROM integrity_ledger WHERE entity_type='attendance_log' AND entity_id=$1", lid)
    assert e["seq"] == head_before["last_seq"] + 1
    assert e["prev_hash"] == head_before["last_hash"]
    assert e["payload_hash"] == sha256_hex(e["canonical"])
    assert e["entry_hash"] == compute_entry_hash(e["seq"], e["entity_type"], str(e["entity_id"]), e["action"],
                                                 e["payload_hash"], e["prev_hash"], e["recorded_at"])
    canon = json.loads(e["canonical"])
    assert canon["punch_time"] == "2027-01-04T14:00:05.123456Z"
    row = dict(await conn.fetchrow("SELECT * FROM attendance_logs WHERE id=$1", lid))
    assert compare_attendance(e["canonical"], row) == []
    head_after = await conn.fetchrow("SELECT last_seq, last_hash FROM integrity_ledger_head")
    assert head_after["last_hash"] == e["entry_hash"]


@pytest.mark.asyncio
async def test_attendance_cannot_be_modified_or_deleted(conn):
    lid = await _insert_log(conn)
    await _expect_immutable(conn, "UPDATE attendance_logs SET status = 5 WHERE id=$1", lid)
    await _expect_immutable(conn, "UPDATE attendance_logs SET operator = 'x' WHERE id=$1", lid)
    await _expect_immutable(conn, "UPDATE attendance_logs SET raw_line = 'x' WHERE id=$1", lid)
    # La bandera técnica sí puede cambiar
    async with conn.transaction():
        await conn.execute("UPDATE attendance_logs SET processed = true WHERE id=$1", lid)
    import asyncpg
    with pytest.raises((asyncpg.exceptions.RaiseError, asyncpg.exceptions.InsufficientPrivilegeError)):
        async with conn.transaction():
            await conn.execute("DELETE FROM attendance_logs WHERE id=$1", lid)


@pytest.mark.asyncio
async def test_ledger_cannot_be_modified_deleted_or_truncated(conn):
    await _insert_log(conn)
    seq = await conn.fetchval("SELECT max(seq) FROM integrity_ledger")
    await _expect_immutable(conn, "UPDATE integrity_ledger SET canonical = 'x' WHERE seq=$1", seq)
    await _expect_immutable(conn, "DELETE FROM integrity_ledger WHERE seq=$1", seq)
    await _expect_immutable(conn, "TRUNCATE integrity_ledger")


@pytest.mark.asyncio
async def test_full_chain_verifies(conn):
    await _insert_log(conn, pin="T-2")
    await _insert_log(conn, pin="T-3")
    rows = await conn.fetch("SELECT seq, entity_type, entity_id::text AS entity_id, action, canonical, payload_hash, "
                            "prev_hash, entry_hash, recorded_at, actor FROM integrity_ledger ORDER BY seq")
    r = verify_chain([LedgerEntry(**dict(x)) for x in rows], GENESIS_PREV_HASH, 1)
    assert r.ok, r.errors
    assert r.entries_checked == len(rows)


@pytest.mark.asyncio
async def test_audited_tables_are_logged(conn):
    sid = uuid.uuid4()
    await conn.execute(
        "INSERT INTO shifts (id, nombre, hora_entrada, hora_salida, tolerancia_minutos, retardo_mayor_minutos, dias_laborales, "
        "is_active, salida_automatica, created_at, updated_at) "
        "VALUES ($1, 'Prueba', '08:00', '16:00', 10, 30, '[1,2,3,4,5]', true, false, now(), now())", sid)
    await conn.execute("SELECT set_config('adms.actor', 'rh@prueba', true)")
    await conn.execute("UPDATE shifts SET tolerancia_minutos = 5 WHERE id=$1", sid)
    ev = await conn.fetch("SELECT action, actor, canonical FROM integrity_ledger WHERE entity_type='shifts' AND entity_id=$1 ORDER BY seq", sid)
    assert [e["action"] for e in ev] == ["insert", "update"]
    assert ev[1]["actor"] == "rh@prueba"
    assert json.loads(ev[1]["canonical"])["tolerancia_minutos"] == 5


@pytest.mark.asyncio
async def test_sealed_seal_is_immutable(conn):
    sid = uuid.uuid4()
    await conn.execute(
        "INSERT INTO integrity_seals (id, sealed_date, from_seq, to_seq, head_hash, statement, digest, status) "
        "VALUES ($1, '2027-01-04', 1, 1, repeat('a',64), 's', repeat('b',64), 'pendiente')", sid)
    async with conn.transaction():
        await conn.execute("UPDATE integrity_seals SET status='sellado' WHERE id=$1", sid)
    await _expect_immutable(conn, "UPDATE integrity_seals SET tsa_serial='x' WHERE id=$1", sid)
    await _expect_immutable(conn, "DELETE FROM integrity_seals WHERE id=$1", sid)


def test_verify_chain_detects_tampering_offline():
    t = datetime(2027, 1, 4, tzinfo=timezone.utc)
    entries, prev = [], GENESIS_PREV_HASH
    for i in range(1, 4):
        canon = json.dumps({"n": i})
        ph = sha256_hex(canon)
        eh = compute_entry_hash(i, "x", None, "insert", ph, prev, t)
        entries.append(LedgerEntry(i, "x", None, "insert", canon, ph, prev, eh, t))
        prev = eh
    assert verify_chain(entries, GENESIS_PREV_HASH, 1).ok
    # contenido alterado
    bad = [LedgerEntry(**{**e.__dict__}) for e in entries]
    bad[1].canonical = json.dumps({"n": 99})
    assert {x["codigo"] for x in verify_chain(bad, GENESIS_PREV_HASH, 1).errors} == {"CONTENIDO_ALTERADO"}
    # evento eliminado
    r = verify_chain([entries[0], entries[2]], GENESIS_PREV_HASH, 1)
    assert {"SECUENCIA_ROTA", "CADENA_ROTA"} <= {x["codigo"] for x in r.errors}
    # reescritura completa del contenido + hashes (sin cambiar entry_hash del siguiente) -> cadena rota
    forged = [LedgerEntry(**{**e.__dict__}) for e in entries]
    forged[1].canonical = json.dumps({"n": 7})
    forged[1].payload_hash = sha256_hex(forged[1].canonical)
    forged[1].entry_hash = compute_entry_hash(2, "x", None, "insert", forged[1].payload_hash, forged[1].prev_hash, t)
    assert "CADENA_ROTA" in {x["codigo"] for x in verify_chain(forged, GENESIS_PREV_HASH, 1).errors}


@pytest.mark.asyncio
async def test_app_role_cannot_bypass_immutability(conn):
    """Con el rol de la aplicación (sin privilegios) no se pueden apagar triggers ni escribir la bitácora a mano."""
    import asyncpg
    if await conn.fetchval("SELECT rolsuper FROM pg_roles WHERE rolname = current_user"):
        pytest.skip("Conectado como superusuario: esta prueba es para el rol de la aplicación")
    for sql in (
        "ALTER TABLE attendance_logs DISABLE TRIGGER ALL",
        "DROP TRIGGER trg_attendance_ledger ON attendance_logs",
        "TRUNCATE attendance_logs",
        "DELETE FROM attendance_logs WHERE false",
        "INSERT INTO integrity_ledger (seq) VALUES (-1)",
        "UPDATE integrity_ledger_head SET last_seq = last_seq",
        "SELECT fn_ledger_append('x', NULL, 'insert', 'x', NULL)",
        "SET session_replication_role = replica",
        "CREATE TABLE intruso (id int)",
    ):
        with pytest.raises((asyncpg.exceptions.InsufficientPrivilegeError, asyncpg.exceptions.UndefinedObjectError)):
            async with conn.transaction():
                await conn.execute(sql)
    # Lo normal sigue funcionando y deja su renglón encadenado en la bitácora.
    lid = await _insert_log(conn)
    assert await conn.fetchval("SELECT count(*) FROM integrity_ledger WHERE entity_id = $1", lid) == 1
