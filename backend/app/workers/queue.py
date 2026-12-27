"""Puts jobs on the queue."""

import logging
import uuid

from celery.exceptions import OperationalError as CeleryOperationalError
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def enqueue_job(job_id: uuid.UUID, delay_seconds: int = 0) -> None:
    """Never raises when the queue is down: the job is stored, and the scheduler re-sends it."""
    try:
        celery_app.send_task(
            "process_document", args=[str(job_id)], countdown=delay_seconds or None, retry=False
        )
    except (OperationalError, CeleryOperationalError, RedisError, OSError):
        logger.exception("Queue unavailable, job will be sent later", extra={"job_id": job_id})


def queue_is_empty() -> bool:
    with celery_app.connection_for_read() as connection:
        return connection.default_channel.client.llen(celery_app.conf.task_default_queue) == 0
