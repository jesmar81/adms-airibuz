"""Encolado de tareas Celery desde la API (no-op en pruebas para no tocar el broker ni la BD real)."""
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)


def enqueue(task_name: str, *args) -> None:
    if settings.ENVIRONMENT == "testing":
        return
    try:
        from app.workers.celery_app import celery_app
        celery_app.send_task(task_name, args=list(args))
    except Exception as exc:  # el despachador periódico reintenta lo pendiente
        logger.warning(f"No se pudo encolar {task_name}: {exc}")
