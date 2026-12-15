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
