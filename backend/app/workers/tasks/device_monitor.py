import asyncio
import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from app.core.database import AsyncWorkerSessionLocal
from app.models.device import Device, DeviceStatus
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _check_device_heartbeats_async() -> int:
    """
    Actualiza el estado de las terminales biométricas a 'offline' si no han enviado
    solicitudes HTTP en los últimos 90 segundos.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=90)
    async with AsyncWorkerSessionLocal() as db:
        stmt = (
            update(Device)
            .where(
                Device.status == DeviceStatus.ONLINE,
                (Device.last_seen.is_(None) | (Device.last_seen < cutoff)),
            )
            .values(status=DeviceStatus.OFFLINE)
        )
        res = await db.execute(stmt)
        await db.commit()
        offline_count = res.rowcount
        if offline_count > 0:
            logger.warning(f"Watchdog de dispositivos: {offline_count} terminales marcadas como OFFLINE.")
        return offline_count


@celery_app.task(name="check_device_heartbeats")
def check_device_heartbeats() -> str:
    """Tarea periódica ejecutada cada 60s por Celery Beat."""
    count = asyncio.run(_check_device_heartbeats_async())
    return f"Device watchdog check complete: {count} marked offline."
