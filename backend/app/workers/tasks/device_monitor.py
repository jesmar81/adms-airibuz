import asyncio
import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from app.core.database import AsyncWorkerSessionLocal
from app.models.device import Device, DeviceStatus
from app.services import alerts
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
        # Avisos: reloj sin reportarse, respaldo y envíos a nómina (abre/cierra y avisa por correo).
        try:
            cambios = await alerts.revisar(db)
            for a in cambios["nuevas"]:
                logger.warning("ALERTA: %s", a.titulo)
            await alerts.notificar_pendientes(db)
            await db.commit()
        except Exception:  # noqa: BLE001
            await db.rollback()
            logger.exception("No se pudieron revisar las alertas")
        return offline_count


@celery_app.task(name="check_device_heartbeats")
def check_device_heartbeats() -> str:
    """Tarea periódica ejecutada cada 60s por Celery Beat."""
    count = asyncio.run(_check_device_heartbeats_async())
    return f"Device watchdog check complete: {count} marked offline."


async def _recover_recent_async() -> int:
    from datetime import timedelta as _td

    from app.core.hoy import hoy_mx
    from app.services import attlog_recovery as rec

    hoy = hoy_mx()
    async with AsyncWorkerSessionLocal() as db:
        devs = (await db.execute(select(Device.id).where(Device.authorization_status == "authorized"))).scalars().all()
        for d in devs:
            rec.encolar(db, d, hoy - _td(days=2), hoy - _td(days=1))
        await db.commit()
        return len(devs)


@celery_app.task(name="recover_recent_attlogs")
def recover_recent_attlogs() -> str:
    """Diario 01:10: pide a cada reloj autorizado las checadas de los dos días anteriores."""
    n = asyncio.run(_recover_recent_async())
    return f"Recuperación de checadas solicitada a {n} reloj(es)."
