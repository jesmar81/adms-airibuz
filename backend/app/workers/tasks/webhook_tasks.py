"""Entrega de webhooks de pre-nómina con reintentos."""
import asyncio
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncWorkerSessionLocal
from app.models.prenomina import WebhookDelivery
from app.services.webhooks import deliver
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _deliver_one(delivery_id: str) -> str:
    async with AsyncWorkerSessionLocal() as db:
        d = await deliver(db, uuid.UUID(delivery_id))
        return d.status if d else "no_encontrado"


async def _dispatch_due() -> int:
    async with AsyncWorkerSessionLocal() as db:
        ids = (await db.execute(select(WebhookDelivery.id).where(
            WebhookDelivery.status.in_(("pendiente", "reintentando")),
            WebhookDelivery.next_attempt_at <= datetime.now(timezone.utc),
        ).order_by(WebhookDelivery.created_at).limit(50))).scalars().all()
    for i in ids:
        await _deliver_one(str(i))
    return len(ids)


@celery_app.task(name="deliver_webhook_task")
def deliver_webhook_task(delivery_id: str) -> str:
    return asyncio.run(_deliver_one(delivery_id))


@celery_app.task(name="dispatch_due_webhooks_task")
def dispatch_due_webhooks_task() -> str:
    return f"procesadas={asyncio.run(_dispatch_due())}"


async def _auto_close() -> list:
    from app.services.payroll_workflow import cerrar_vencidos
    async with AsyncWorkerSessionLocal() as db:
        return await cerrar_vencidos(db)


@celery_app.task(name="prenomina_auto_close_task")
def prenomina_auto_close_task() -> str:
    """Cierra las semanas publicadas cuyo plazo de reclamaciones venció (si el flujo está activo)."""
    res = asyncio.run(_auto_close())
    for r in res:
        logger.info("Cierre automático de pre-nómina: %s", r)
    return "; ".join(res) or "nada que cerrar"
