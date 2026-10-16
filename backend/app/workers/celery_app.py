from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "adms_worker",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.workers.tasks.attendance_processor",
        "app.workers.tasks.summary_calculator",
        "app.workers.tasks.device_monitor",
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
    },
)
