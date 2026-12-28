"""Celery tasks. They only connect the queue to ProcessingService."""

import uuid
from functools import lru_cache

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.extraction.llm import ChatApiClient
from app.processing.types import ReaderOptions
from app.semantic.embedding import Embedder, LocalEmbedder
from app.services.invoice_extraction import InvoiceExtractionService
from app.services.processing import ProcessingService
from app.services.search_index import SearchIndexService, add_index_jobs
from app.services.storage import FileStorage
from app.services.validation import ValidationService
from app.validation.types import ValidationOptions
from app.workers.celery_app import celery_app
from app.workers.queue import enqueue_job, queue_is_empty


def language_model() -> ChatApiClient | None:
    """The model from the settings, or None without a key."""
    settings = get_settings()
    if not settings.llm_enabled:
        return None
    return ChatApiClient(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key.get_secret_value().strip(),
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        patience_seconds=settings.llm_patience_seconds,
        reasoning_effort=settings.llm_reasoning_effort,
    )


def _invoice_extraction() -> InvoiceExtractionService | None:
    client = language_model()
    return client and InvoiceExtractionService(client, get_settings().llm_part_characters)


@lru_cache
def _embedder() -> Embedder:
    settings = get_settings()
    return LocalEmbedder(settings.search_model_dir, settings.ocr_threads)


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
        validation=ValidationService(
            ValidationOptions(
                required_fields=settings.required_field_names,
                amount_tolerance=settings.validation_amount_tolerance,
                max_tax_rate=settings.validation_max_tax_rate,
            )
        ),
        search_index=SearchIndexService(_embedder),
        invoice_extraction=_invoice_extraction(),
    )


@celery_app.task(name="process_document")
def process_document(job_id: str) -> None:
    _processing_service().run(uuid.UUID(job_id))


@celery_app.task(name="recover_lost_jobs", expires=60)
def recover_lost_jobs() -> None:
    _processing_service().recover_lost_jobs(queue_is_empty=queue_is_empty())


@celery_app.task(name="index_new_pages", expires=15)
def index_new_pages() -> None:
    with get_session_factory()() as session:
        job_ids = add_index_jobs(session)
    for job_id in job_ids:
        enqueue_job(job_id)
