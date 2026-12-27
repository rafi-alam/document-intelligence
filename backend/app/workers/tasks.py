"""Celery tasks. They only connect the queue to ProcessingService."""

import uuid

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.processing.types import ReaderOptions
from app.services.processing import ProcessingService
from app.services.storage import FileStorage
from app.workers.celery_app import celery_app
from app.workers.queue import enqueue_job, queue_is_empty


def _processing_service() -> ProcessingService:
    settings = get_settings()
    return ProcessingService(
        sessions=get_session_factory(),
        storage=FileStorage(settings.upload_dir),
        enqueue=enqueue_job,
        options=ReaderOptions(
            ocr_languages=settings.ocr_languages,
            ocr_threads=settings.ocr_threads,
            ocr_dpi=settings.ocr_dpi,
            ocr_page_timeout_seconds=settings.ocr_page_timeout_seconds,
            ocr_review_confidence=settings.ocr_review_confidence,
            max_pages=settings.max_pages,
            max_spreadsheet_rows=settings.max_spreadsheet_rows,
        ),
        max_attempts=settings.job_max_attempts,
        stale_after_seconds=settings.job_stale_after_seconds,
    )


@celery_app.task(name="process_document")
def process_document(job_id: str) -> None:
    _processing_service().run(uuid.UUID(job_id))


@celery_app.task(name="recover_lost_jobs", expires=60)
def recover_lost_jobs() -> None:
    _processing_service().recover_lost_jobs(queue_is_empty=queue_is_empty())
