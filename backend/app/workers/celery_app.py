"""Background queue setup. Start a worker with: celery -A app.workers.celery_app worker"""

from celery import Celery
from celery.signals import setup_logging

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()

celery_app = Celery("document_intelligence", broker=settings.redis_url)
celery_app.conf.update(
    imports=["app.workers.tasks"],
    task_ignore_result=True,  # Results live in PostgreSQL.
    worker_prefetch_multiplier=1,  # A worker busy with a long document holds no others back.
    worker_max_tasks_per_child=100,  # Returns memory that native libraries hold on to.
    # Last resort for a file that hangs a native library.
    task_time_limit=6 * 60 * 60,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_connect_timeout": 3, "socket_timeout": 30},
    beat_schedule={
        "recover-lost-jobs": {"task": "recover_lost_jobs", "schedule": 60.0},
        "index-new-pages": {"task": "index_new_pages", "schedule": 15.0},
    },
    beat_schedule_filename="/tmp/celerybeat-schedule",  # noqa: S108  (private to the container)
)


@setup_logging.connect
def _use_our_logging(**_: object) -> None:
    configure_logging(settings.log_level)
