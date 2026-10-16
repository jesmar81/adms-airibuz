import asyncio
import logging
import uuid
from datetime import datetime, timezone
from sqlalchemy import select, update
from app.core.database import AsyncWorkerSessionLocal
from app.models.attendance import AttendanceLog
from app.models.user import BiometricUser
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _process_punch_async(log_id_str: str) -> None:
    """Procesa e integra una checada registrada en el log de asistencias."""
    try:
        log_uuid = uuid.UUID(log_id_str)
    except ValueError:
        return

    async with AsyncWorkerSessionLocal() as db:
        stmt = select(AttendanceLog).where(AttendanceLog.id == log_uuid)
        res = await db.execute(stmt)
        log_entry = res.scalar_one_or_none()

        if not log_entry:
            return

        # Marcar como procesado
        log_entry.processed = True
        await db.commit()
        logger.info(f"Checada {log_id_str} (PIN {log_entry.pin}) procesada exitosamente.")


@celery_app.task(name="process_punch")
def process_punch(attendance_log_id: str) -> str:
    """Tarea Celery transaccional disparada al recibir una checada en ATTLOG."""
    asyncio.run(_process_punch_async(attendance_log_id))
    return f"Processed {attendance_log_id}"
