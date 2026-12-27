"""Uploading, listing and reprocessing documents."""

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import BinaryIO

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage, ProcessingEvent, ProcessingJob
from app.models.enums import DocumentStatus, JobType
from app.services.errors import DocumentNotFoundError, ReprocessNotAllowedError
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
        self, session: Session, storage: FileStorage, enqueue: Enqueue, max_file_size_bytes: int
    ) -> None:
        self._session = session
        self._storage = storage
        self._enqueue = enqueue
        self._max_file_size_bytes = max_file_size_bytes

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

    def reprocess(self, document_id: uuid.UUID) -> Document:
        """Start again on a document that failed or needs review."""
        document = self._session.get(Document, document_id, with_for_update=True)
        if document is None:
            raise DocumentNotFoundError
        if document.status not in (DocumentStatus.FAILED, DocumentStatus.NEEDS_REVIEW):
            raise ReprocessNotAllowedError

        self._session.execute(delete(DocumentPage).where(DocumentPage.document_id == document.id))
        document.status = DocumentStatus.QUEUED
        document.error_code = document.error_message = None
        document.warnings = []
        document.page_count = document.processed_at = None
        job = self._add_job(document)
        self._add_event(document, job, "reprocess_requested", "Processing was started again.")
        self._session.commit()
        self._enqueue(job.id)
        return document

    def get(self, document_id: uuid.UUID) -> Document:
        document = self._session.get(Document, document_id)
        if document is None:
            raise DocumentNotFoundError
        return document

    def latest_job(self, document_id: uuid.UUID) -> ProcessingJob | None:
        return self._session.scalar(
            select(ProcessingJob)
            .where(ProcessingJob.document_id == document_id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )

    def list_documents(
        self, page: int, page_size: int, status: DocumentStatus | None
    ) -> tuple[Sequence[Document], int]:
        query = select(Document)
        if status is not None:
            query = query.where(Document.status == status)
        total = self._session.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = self._session.scalars(
            query.order_by(Document.created_at.desc(), Document.id)
            .limit(page_size)
            .offset((page - 1) * page_size)
        ).all()
        return items, total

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

    def _add_job(self, document: Document) -> ProcessingJob:
        job = ProcessingJob(document_id=document.id, job_type=JobType.TEXT_EXTRACTION)
        self._session.add(job)
        self._session.flush()
        return job

    def _add_event(
        self, document: Document, job: ProcessingJob, event_type: str, message: str
    ) -> None:
        self._session.add(
            ProcessingEvent(
                document_id=document.id, job_id=job.id, event_type=event_type, message=message
            )
        )
