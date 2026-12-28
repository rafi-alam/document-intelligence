"""Uploading, reading and reprocessing documents. Finding them is in search.py."""

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    Correction,
    Document,
    DocumentPage,
    Extraction,
    FindingAcceptance,
    Invoice,
    ProcessingEvent,
    ProcessingJob,
)
from app.models.enums import DocumentStatus, JobType
from app.services.errors import (
    CorrectionsWouldBeLostError,
    DocumentNotFoundError,
    ExtractionNotAllowedError,
    FileMissingError,
    LlmNotConfiguredError,
    ReprocessNotAllowedError,
    ValidationNotAllowedError,
)
from app.services.file_validation import (
    InvalidFileError,
    check_extension,
    clean_filename,
    identify_file,
)
from app.services.storage import FileStorage, FileTooLargeError

logger = logging.getLogger(__name__)

type Enqueue = Callable[[uuid.UUID], None]


@dataclass(frozen=True)
class UploadOutcome:
    """Exactly one of: a new document, an existing one (is_duplicate), or an error."""

    filename: str
    document: Document | None = None
    is_duplicate: bool = False
    error: InvalidFileError | None = None


class DocumentService:
    def __init__(
        self,
        session: Session,
        storage: FileStorage,
        enqueue: Enqueue,
        max_file_size_bytes: int,
        llm_enabled: bool = False,
        user_id: uuid.UUID | None = None,
    ) -> None:
        """user_id is the person who asks, for the history."""
        self._session = session
        self._storage = storage
        self._enqueue = enqueue
        self._max_file_size_bytes = max_file_size_bytes
        self._llm_enabled = llm_enabled
        self._user_id = user_id

    def upload(self, filename: str | None, source: BinaryIO) -> UploadOutcome:
        name = clean_filename(filename)
        try:
            extension = check_extension(name)
            with self._storage.receive(source, self._max_file_size_bytes) as incoming:
                if existing := self._find_by_hash(incoming.sha256):
                    return UploadOutcome(name, existing, is_duplicate=True)
                kind = identify_file(incoming.path, extension)
                key = self._storage.keep(incoming, kind.extension)
        except InvalidFileError as error:
            return UploadOutcome(name, error=error)
        except FileTooLargeError:
            limit_mb = self._max_file_size_bytes // (1024 * 1024)
            message = f"The file is larger than the {limit_mb} MB limit."
            return UploadOutcome(name, error=InvalidFileError("file_too_large", message))

        document = Document(
            original_filename=name,
            file_type=kind.file_type,
            mime_type=kind.mime_type,
            size_bytes=incoming.size_bytes,
            sha256=incoming.sha256,
            storage_key=key,
        )
        try:
            self._session.add(document)
            self._session.flush()
            job = self._add_job(document)
            self._add_event(document, job, "uploaded", "The file was uploaded.")
            self._session.commit()
        except IntegrityError:
            # The same file arrived twice at the same moment and the other request won.
            self._session.rollback()
            self._storage.delete(key)
            existing = self._find_by_hash(incoming.sha256)
            if existing is None:
                raise
            return UploadOutcome(name, existing, is_duplicate=True)
        except Exception:
            self._session.rollback()
            self._storage.delete(key)
            raise
        self._enqueue(job.id)
        logger.info(
            "Document uploaded",
            extra={"document_id": document.id, "size_bytes": document.size_bytes},
        )
        return UploadOutcome(name, document)

    def reprocess(self, document_id: uuid.UUID, discard_corrections: bool = False) -> Document:
        """Start again on a document that failed or needs review."""
        document = self._session.get(Document, document_id, with_for_update=True)
        if document is None:
            raise DocumentNotFoundError
        if document.status not in (DocumentStatus.FAILED, DocumentStatus.NEEDS_REVIEW):
            raise ReprocessNotAllowedError
        if document.status == DocumentStatus.FAILED and self._failed_in_validation(document):
            return self._start_validation(document)
        if not discard_corrections:
            self._check_nothing_corrected(document)
        if (
            document.status == DocumentStatus.FAILED
            and document.page_count is not None
            and self._llm_enabled
        ):
            # The text was read; only finding the invoices failed.
            return self._start_extraction(document)

        self._session.execute(delete(DocumentPage).where(DocumentPage.document_id == document.id))
        document.status = DocumentStatus.QUEUED
        document.error_code = document.error_message = None
        document.warnings = []
        document.text_requires_review = False
        document.page_count = document.processed_at = None
        job = self._add_job(document)
        self._add_event(document, job, "reprocess_requested", "Processing was started again.")
        self._session.commit()
        self._enqueue(job.id)
        return document

    def extract_invoices(
        self, document_id: uuid.UUID, discard_corrections: bool = False
    ) -> Document:
        """Find the invoices, or find them again, in a document whose text is already read."""
        if not self._llm_enabled:
            raise LlmNotConfiguredError
        document = self._session.get(Document, document_id, with_for_update=True)
        if document is None:
            raise DocumentNotFoundError
        is_busy = document.status in (DocumentStatus.QUEUED, DocumentStatus.PROCESSING)
        if is_busy or document.page_count is None:
            raise ExtractionNotAllowedError
        if not discard_corrections:
            self._check_nothing_corrected(document)
        return self._start_extraction(document)

    def validate_invoices(self, document_id: uuid.UUID) -> Document:
        """Check the invoices again, for example after a setting changed."""
        document = self._session.get(Document, document_id, with_for_update=True)
        if document is None:
            raise DocumentNotFoundError
        is_settled = document.status in (DocumentStatus.COMPLETED, DocumentStatus.NEEDS_REVIEW)
        can_retry = document.status == DocumentStatus.FAILED and self._failed_in_validation(
            document
        )
        if not (is_settled or can_retry) or self.current_extraction(document_id) is None:
            raise ValidationNotAllowedError
        return self._start_validation(document)

    def _check_nothing_corrected(self, document: Document) -> None:
        """New invoices start without corrections and accepted findings, so a person has to agree
        to that."""
        invoice_ids = (
            select(Invoice.id)
            .join(Extraction, Extraction.id == Invoice.extraction_id)
            .where(Extraction.document_id == document.id, Extraction.is_current)
        )
        has_decisions = self._session.scalar(
            select(
                or_(
                    exists().where(Correction.invoice_id.in_(invoice_ids)),
                    exists().where(
                        FindingAcceptance.invoice_id.in_(invoice_ids), FindingAcceptance.is_current
                    ),
                )
            )
        )
        if has_decisions:
            raise CorrectionsWouldBeLostError

    def _failed_in_validation(self, document: Document) -> bool:
        job = self.latest_job(document.id)
        return job is not None and job.job_type == JobType.VALIDATION

    def _start_extraction(self, document: Document) -> Document:
        return self._start(
            document,
            JobType.INVOICE_EXTRACTION,
            document.page_count,
            "extraction_requested",
            "Finding invoices was started.",
        )

    def _start_validation(self, document: Document) -> Document:
        return self._start(
            document,
            JobType.VALIDATION,
            None,
            "validation_requested",
            "Checking the invoices was started.",
        )

    def _start(
        self,
        document: Document,
        job_type: JobType,
        progress_total: int | None,
        event_type: str,
        message: str,
    ) -> Document:
        document.status = DocumentStatus.QUEUED
        document.error_code = document.error_message = None
        document.processed_at = None
        job = self._add_job(document, job_type, progress_total)
        self._add_event(document, job, event_type, message)
        self._session.commit()
        self._enqueue(job.id)
        return document

    def current_extraction(self, document_id: uuid.UUID) -> Extraction | None:
        return self._session.scalar(
            select(Extraction).where(Extraction.document_id == document_id, Extraction.is_current)
        )

    def list_invoices(
        self, document_id: uuid.UUID, page: int, page_size: int
    ) -> tuple[Sequence[Invoice], int]:
        self.get(document_id)
        extraction = self.current_extraction(document_id)
        if extraction is None:
            return [], 0
        items = self._session.scalars(
            select(Invoice)
            .where(Invoice.extraction_id == extraction.id)
            .options(selectinload(Invoice.line_items), joinedload(Invoice.validation))
            .order_by(Invoice.position)
            .limit(page_size)
            .offset((page - 1) * page_size)
        ).all()
        return items, extraction.invoice_count

    def get(self, document_id: uuid.UUID) -> Document:
        document = self._session.get(Document, document_id)
        if document is None:
            raise DocumentNotFoundError
        return document

    def latest_job(self, document_id: uuid.UUID) -> ProcessingJob | None:
        """The one that the status of the document is about."""
        return self._session.scalar(
            select(ProcessingJob)
            .where(
                ProcessingJob.document_id == document_id,
                ProcessingJob.job_type != JobType.SEARCH_INDEXING,
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )

    def file_path(self, document: Document) -> Path:
        path = self._storage.path_for(document.storage_key)
        if not path.is_file():
            logger.error("Stored file is missing", extra={"document_id": document.id})
            raise FileMissingError
        return path

    def list_pages(
        self, document_id: uuid.UUID, page: int, page_size: int
    ) -> tuple[Sequence[DocumentPage], int]:
        self.get(document_id)
        in_document = DocumentPage.document_id == document_id
        total = self._session.scalar(
            select(func.count()).select_from(DocumentPage).where(in_document)
        )
        items = self._session.scalars(
            select(DocumentPage)
            .where(in_document)
            .order_by(DocumentPage.page_number)
            .limit(page_size)
            .offset((page - 1) * page_size)
        ).all()
        return items, total or 0

    def history(self, document_id: uuid.UUID) -> Sequence[ProcessingEvent]:
        self.get(document_id)
        return self._session.scalars(
            select(ProcessingEvent)
            .where(ProcessingEvent.document_id == document_id)
            .order_by(ProcessingEvent.created_at)
        ).all()

    def _find_by_hash(self, sha256: str) -> Document | None:
        return self._session.scalar(select(Document).where(Document.sha256 == sha256))

    def _add_job(
        self,
        document: Document,
        job_type: JobType = JobType.TEXT_EXTRACTION,
        progress_total: int | None = None,
    ) -> ProcessingJob:
        job = ProcessingJob(
            document_id=document.id, job_type=job_type, progress_total=progress_total
        )
        self._session.add(job)
        self._session.flush()
        return job

    def _add_event(
        self, document: Document, job: ProcessingJob, event_type: str, message: str
    ) -> None:
        self._session.add(
            ProcessingEvent(
                document_id=document.id,
                job_id=job.id,
                user_id=self._user_id,
                event_type=event_type,
                message=message,
            )
        )
