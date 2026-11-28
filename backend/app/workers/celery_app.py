from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

celery_app = Celery("wms", broker=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    worker_hijack_root_logger=False,
    beat_schedule={
        "yard-demurrage-and-sla": {
            "task": "app.workers.tasks.scan_yard_and_sla",
            "schedule": 60.0,
        }
    },
)
celery_app.autodiscover_tasks(["app.workers"])
