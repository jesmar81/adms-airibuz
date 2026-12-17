from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

celery_app = Celery(
    "adms_worker",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.workers.tasks.attendance_processor",
        "app.workers.tasks.summary_calculator",
        "app.workers.tasks.device_monitor",
        "app.workers.tasks.integrity_tasks",
        "app.workers.tasks.webhook_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone=settings.ADMS_DEFAULT_TIMEZONE,
    enable_utc=True,
    task_track_started=True,
    beat_schedule={
        "device-heartbeat-watchdog": {
            "task": "check_device_heartbeats",
            "schedule": 60.0,  # Cada 60 segundos
        },
        "daily-midnight-summary-closure": {
            "task": "calculate_daily_summary_task",
            "schedule": 3600.0,  # Cada hora o a las 00:05
        },
        # Registro electrónico de jornada: sello de tiempo RFC 3161 diario de la bitácora
        "integrity-daily-seal": {
            "task": "integrity_daily_seal_task",
            "schedule": crontab(hour=settings.INTEGRITY_SEAL_HOUR, minute=settings.INTEGRITY_SEAL_MINUTE),
        },
        "prenomina-webhooks-dispatch": {
            "task": "dispatch_due_webhooks_task",
            "schedule": 120.0,
        },
        # Flujo semanal: cierre automático al vencer el plazo de reclamaciones
        "prenomina-auto-close": {
            "task": "prenomina_auto_close_task",
            "schedule": crontab(minute="*/15"),
        },
        "integrity-retry-pending-seals": {
            "task": "integrity_retry_pending_seals_task",
            "schedule": crontab(minute=45),
        },
        # Pide a cada reloj las checadas de antier y ayer: si alguna no llegó, se recupera sola.
        "attlog-daily-recovery": {
            "task": "recover_recent_attlogs",
            "schedule": crontab(hour=1, minute=10),
        },
    },
)
