"""Sellos de tiempo RFC 3161 de la bitácora de integridad."""
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional
import zoneinfo

from sqlalchemy import text

from app.core.config import settings
from app.core.database import AsyncWorkerSessionLocal
from app.services.integrity import build_seal_statement, sha256_hex
from app.services.tsa import TSAError, request_timestamp
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")


def _tsa_urls():
    return [u.strip() for u in settings.TSA_URLS.split(",") if u.strip()]


async def create_seal_async(motivo: str = "diario", force: bool = False) -> Optional[str]:
    """Crea un sello sobre la cabeza actual de la bitácora (si hay eventos nuevos) y lo envía a la TSA."""
    async with AsyncWorkerSessionLocal() as db:
        head = (await db.execute(text("SELECT last_seq, last_hash FROM integrity_ledger_head WHERE id = 1 FOR UPDATE"))).mappings().first()
        prev = (await db.execute(text("SELECT coalesce(max(to_seq), 0) AS s FROM integrity_seals"))).mappings().first()
        if head is None or head["last_seq"] == 0:
            return None
        if head["last_seq"] <= prev["s"] and not force:
            logger.info("Sello omitido: sin eventos nuevos desde el último sello.")
            await db.rollback()
            return None
        sealed_date = datetime.now(mx_tz).date()
        from_seq = prev["s"] + 1 if head["last_seq"] > prev["s"] else head["last_seq"]
        statement = build_seal_statement(sealed_date, from_seq, head["last_seq"], head["last_hash"])
        seal_id = str(uuid.uuid4())
        await db.execute(text(
            "INSERT INTO integrity_seals (id, sealed_date, from_seq, to_seq, head_hash, statement, digest, motivo) "
            "VALUES (CAST(:id AS uuid), :d, :f, :t, :h, :st, :dg, :m)"
        ), {"id": seal_id, "d": sealed_date, "f": from_seq, "t": head["last_seq"], "h": head["last_hash"],
            "st": statement, "dg": sha256_hex(statement), "m": motivo})
        await db.commit()
    await stamp_seal_async(seal_id)
    return seal_id


async def stamp_seal_async(seal_id: str) -> bool:
    async with AsyncWorkerSessionLocal() as db:
        row = (await db.execute(text("SELECT digest, status FROM integrity_seals WHERE id = CAST(:id AS uuid)"), {"id": seal_id})).mappings().first()
        if row is None or row["status"] == "sellado":
            return False
        try:
            info = await asyncio.get_running_loop().run_in_executor(None, request_timestamp, row["digest"], _tsa_urls())
        except TSAError as exc:
            await db.execute(text(
                "UPDATE integrity_seals SET attempts = attempts + 1, last_error = :e, status = 'pendiente' WHERE id = CAST(:id AS uuid)"
            ), {"id": seal_id, "e": str(exc)[:2000]})
            await db.commit()
            logger.warning(f"Sello {seal_id} pendiente: {exc}")
            return False
        await db.execute(text(
            "UPDATE integrity_seals SET status = 'sellado', tsa_url = :u, tsa_token = :tok, tsa_gen_time = :g, "
            "tsa_serial = :s, sealed_at = :now, attempts = attempts + 1, last_error = NULL WHERE id = CAST(:id AS uuid)"
        ), {"id": seal_id, "u": info["tsa_url"], "tok": info["token_der"], "g": info["gen_time"], "s": info["serial"],
            "now": datetime.now(timezone.utc)})
        await db.commit()
        logger.info(f"Sello {seal_id} emitido por {info['tsa_url']} ({info['gen_time']}).")
        return True


async def retry_pending_seals_async() -> int:
    async with AsyncWorkerSessionLocal() as db:
        ids = [r[0] for r in (await db.execute(text(
            "SELECT id::text FROM integrity_seals WHERE status <> 'sellado' ORDER BY to_seq"
        ))).all()]
    ok = 0
    for sid in ids:
        ok += 1 if await stamp_seal_async(sid) else 0
    return ok


@celery_app.task(name="integrity_daily_seal_task")
def integrity_daily_seal_task() -> str:
    seal = asyncio.run(create_seal_async("diario"))
    return f"seal={seal}"


@celery_app.task(name="integrity_retry_pending_seals_task")
def integrity_retry_pending_seals_task() -> str:
    return f"stamped={asyncio.run(retry_pending_seals_async())}"


@celery_app.task(name="integrity_seal_now_task")
def integrity_seal_now_task(motivo: str = "manual") -> str:
    """Sello inmediato (p. ej. al cerrar un periodo de nómina)."""
    seal = asyncio.run(create_seal_async(motivo))
    return f"seal={seal}"
