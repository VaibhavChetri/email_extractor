"""
Celery application configuration.

- Redis as broker and result backend
- Beat schedule for Gmail watch renewal (every 6 days)
- All retry/timeout settings from the PRD
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

# --- Celery App ---
celery_app = Celery(
    "email_llm_pipeline",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

# --- Serialization ---
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)

# --- Task Retry & Timeout ---
celery_app.conf.update(
    task_acks_late=True,                    # Acknowledge after completion
    worker_prefetch_multiplier=1,            # One task per thread
    task_time_limit=300,                     # Hard kill at 5 minutes
    task_soft_time_limit=240,                # Soft limit at 4 minutes
    task_default_retry_delay=30,             # Initial retry delay
    task_max_retries=3,                      # Maximum retry attempts
)

# --- Task Routing ---
celery_app.conf.update(
    task_routes={
        "app.workers.tasks.*": {"queue": "default"},
    },
)

# --- Beat Schedule ---
celery_app.conf.beat_schedule = {
    "renew-gmail-watch": {
        "task": "app.workers.tasks.renew_gmail_watch",
        "schedule": crontab(hour=0, minute=0, day_of_week="*/6"),  # Every 6 days
        "options": {"queue": "default"},
    },
}

# --- Auto-discover tasks ---
celery_app.autodiscover_tasks(["app.workers"])
