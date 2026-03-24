import os
from celery import Celery
from app.core.config import settings

# In production this should be REDIS_URL from env
broker = settings.CELERY_BROKER_URL
backend = settings.CELERY_RESULT_BACKEND

celery_app = Celery("document_processor", broker=broker, backend=backend)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600, # 1 hour max
    worker_prefetch_multiplier=1, # Ensure long tasks don't get stuck behind others
)

# Ensure manuscript tasks are registered for the worker.
celery_app.conf.imports = (
    "app.tasks.orchestrator",
)
celery_app.autodiscover_tasks(["app.tasks"])
