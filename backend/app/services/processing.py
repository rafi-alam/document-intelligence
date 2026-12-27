"""Runs background jobs (read the text, find the invoices, check them, index the text for semantic
search) and recovers lost ones.

PostgreSQL holds the truth about every job; the queue only says "look at this one". Losing,
repeating or delaying a queue message is therefore harmless.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import Integer, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.extraction.errors import LlmError
from app.models import Document, DocumentPage, ProcessingEvent, ProcessingJob
from app.models.enums import DocumentStatus, JobStatus, JobType
from app.processing.readers import open_reader
from app.processing.types import DocumentError, PageResult, Reader, ReaderOptions
from app.services.invoice_extraction import InvoiceExtractionService
from app.services.search_index import SearchIndexService
from app.services.storage import FileStorage
from app.services.validation import ValidationService, document_needs_review

logger = logging.getLogger(__name__)

# (job id, seconds to wait)
type EnqueueLater = Callable[[uuid.UUID, int], None]

_RETRY_DELAY_SECONDS = 30
_LONGEST_RETRY_DELAY_SECONDS = 15 * 60
_ORPHAN_AFTER = timedelta(minutes=1)


_NO_INVOICE = {
    "code": "no_invoice_found",
    "message": "No invoice was found in this document.",
}


class _JobTakenOverError(Exception):
    """Another worker owns this job now, so this one must stop writing."""


class ProcessingService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        storage: FileStorage,
        enqueue: EnqueueLater,
        options: ReaderOptions,
        max_attempts: int,
        stale_after_seconds: int,
        validation: ValidationService,
        search_index: SearchIndexService,
        invoice_extraction: InvoiceExtractionService | None = None,
    ) -> None:
        """Without invoice_extraction, documents are finished once their text is read."""
        self._sessions = sessions
        self._storage = storage
        self._enqueue = enqueue
        self._options = options
        self._max_attempts = max_attempts
        self._stale_after = timedelta(seconds=stale_after_seconds)
        self._validation = validation
        self._search_index = search_index
        self._invoice_extraction = invoice_extraction

    def run(self, job_id: uuid.UUID) -> None:
        with self._sessions() as session:
            job = self._claim(session, job_id)
            if job is None:
                logger.info("Job skipped, not waiting to run", extra={"job_id": job_id})
                return
            attempt = job.attempts
            document = session.get_one(Document, job.document_id)
            log_context = {"job_id": job_id, "document_id": document.id, "attempt": attempt}
            logger.info("Processing started", extra=log_context)
            try:
                if job.job_type == JobType.INVOICE_EXTRACTION:
                    self._find_invoices(session, job, attempt, document)
                elif job.job_type == JobType.VALIDATION:
                    self._validate(session, job, attempt, document)
                elif job.job_type == JobType.SEARCH_INDEXING:
                    self._index(session, job, attempt)
                else:
                    self._extract(session, job, attempt, document)
            except _JobTakenOverError:
                session.rollback()
                logger.warning("Job was taken over by another worker", extra=log_context)
            except DocumentError as error:
                session.rollback()
                logger.info("Document rejected", extra={**log_context, "error_code": error.code})
                self._fail(session, job_id, attempt, error.code, error.message)
            except LlmError as error:
                session.rollback()
                logger.warning(
                    "Language model failed", extra={**log_context, "error_code": error.code}
                )
                if error.retryable:
                    self._retry_or_fail(
                        session,
                        job_id,
                        attempt,
                        error.code,
                        error.message,
                        error.retry_after_seconds,
                    )
                else:
                    self._fail(session, job_id, attempt, error.code, error.message)
            except Exception:
                session.rollback()
                logger.exception("Processing crashed", extra=log_context)
                self._retry_or_fail(
                    session, job_id, attempt, "internal_error", "Processing stopped unexpectedly."
                )
            else:
                logger.info("Processing finished", extra=log_context)

    def recover_lost_jobs(self, queue_is_empty: bool) -> int:
        """Bring back jobs whose worker died or whose queue message was lost."""
        recovered = 0
        with self._sessions() as session:
            stale = session.execute(
                select(ProcessingJob.id, ProcessingJob.attempts).where(
                    ProcessingJob.status == JobStatus.RUNNING,
                    ProcessingJob.heartbeat_at < func.now() - self._stale_after,
                )
            ).all()
            for job_id, attempt in stale:
                self._retry_or_fail(
                    session, job_id, attempt, "worker_lost", "The worker stopped before finishing."
                )
                recovered += 1

            # While messages remain in the queue, waiting jobs are only waiting their turn.
            if queue_is_empty:
                orphaned = session.scalars(
                    update(ProcessingJob)
                    .where(
                        ProcessingJob.status == JobStatus.QUEUED,
                        ProcessingJob.heartbeat_at < func.now() - _ORPHAN_AFTER,
                    )
                    .values(heartbeat_at=func.now())
                    .returning(ProcessingJob.id)
                ).all()
                session.commit()
                for job_id in orphaned:
                    self._enqueue(job_id, 0)
                    recovered += 1
        if recovered:
            logger.warning("Recovered lost jobs", extra={"count": recovered})
        return recovered

    def _claim(self, session: Session, job_id: uuid.UUID) -> ProcessingJob | None:
        """Take the job if it is still waiting. Only one worker can succeed."""
        job = session.scalar(
            update(ProcessingJob)
            .where(ProcessingJob.id == job_id, ProcessingJob.status == JobStatus.QUEUED)
            .values(
                status=JobStatus.RUNNING,
                attempts=ProcessingJob.attempts + 1,
                started_at=func.now(),
                heartbeat_at=func.now(),
                error_code=None,
                error_message=None,
            )
            .returning(ProcessingJob)
        )
        if job is None:
            return None
        if job.job_type != JobType.SEARCH_INDEXING:
            self._update_document(session, job, status=DocumentStatus.PROCESSING)
            self._add_event(session, job, "processing_started", f"Attempt {job.attempts} started.")
        session.commit()
        return job

    def _extract(
        self, session: Session, job: ProcessingJob, attempt: int, document: Document
    ) -> None:
        # Pages stored by an earlier attempt are kept, so a long document resumes where it stopped.
        stored = set(
            session.scalars(
                select(DocumentPage.page_number).where(DocumentPage.document_id == document.id)
            )
        )
        path = self._storage.path_for(document.storage_key)
        with open_reader(path, self._options) as reader:
            self._record_progress(session, job.id, attempt, len(stored), reader.page_count)
            session.commit()
            for count, page in enumerate(reader.pages(stored), start=len(stored) + 1):
                self._store_page(session, document.id, page)
                self._record_progress(session, job.id, attempt, count, reader.page_count)
                session.commit()
            self._finish(session, job, attempt, document, reader)

    def _store_page(self, session: Session, document_id: uuid.UUID, page: PageResult) -> None:
        session.execute(
            insert(DocumentPage)
            .values(
                document_id=document_id,
                page_number=page.page_number,
                text_source=page.text_source,
                content=page.content,
                ocr_confidence=page.ocr_confidence,
                sheet_name=page.sheet_name,
                table_rows=page.table_rows,
                warnings=[warning.as_dict() for warning in page.warnings],
                requires_review=page.requires_review,
            )
            .on_conflict_do_nothing(index_elements=["document_id", "page_number"])
        )

    def _record_progress(
        self, session: Session, job_id: uuid.UUID, attempt: int, current: int, total: int | None
    ) -> None:
        self._update_owned_job(
            session, job_id, attempt, progress_current=current, progress_total=total
        )

    def _finish(
        self,
        session: Session,
        job: ProcessingJob,
        attempt: int,
        document: Document,
        reader: Reader,
    ) -> None:
        unreadable = DocumentPage.warnings.contains([{"code": "page_unreadable"}])
        page_count, unreadable_count, review_count, sources = session.execute(
            select(
                func.count(),
                func.count().filter(unreadable),
                func.sum(DocumentPage.requires_review.cast(Integer)),
                func.array_agg(DocumentPage.text_source.distinct()),
            ).where(DocumentPage.document_id == document.id)
        ).one()
        if unreadable_count == page_count:
            raise DocumentError("unreadable_file", "None of the pages could be read.")

        document.text_requires_review = bool(review_count) or any(
            w.requires_review for w in reader.warnings
        )
        self._update_owned_job(
            session,
            job.id,
            attempt,
            status=JobStatus.SUCCEEDED,
            progress_current=page_count,
            progress_total=page_count,
            finished_at=func.now(),
        )
        document.page_count = page_count
        document.file_metadata = {**reader.metadata, "text_sources": sorted(sources)}
        document.warnings = [warning.as_dict() for warning in reader.warnings]
        self._add_event(
            session,
            job,
            "processing_finished",
            f"Text was read from {page_count:,} page(s); {review_count or 0:,} need a check.",
            {"page_count": page_count, "pages_to_review": review_count or 0},
        )
        if self._invoice_extraction is None:
            _complete(document, needs_review=document.text_requires_review)
            session.commit()
            return
        self._commit_and_continue_with(session, document, JobType.INVOICE_EXTRACTION, page_count)

    def _find_invoices(
        self, session: Session, job: ProcessingJob, attempt: int, document: Document
    ) -> None:
        if self._invoice_extraction is None:
            raise LlmError(
                "llm_not_configured", "No language model is set up. Add its key to the .env file."
            )
        page_count = document.page_count

        def report_progress(pages_read: int) -> None:
            self._record_progress(session, job.id, attempt, pages_read, page_count)
            session.commit()

        summary = self._invoice_extraction.run(session, document.id, report_progress)
        self._update_owned_job(
            session,
            job.id,
            attempt,
            status=JobStatus.SUCCEEDED,
            progress_current=page_count,
            progress_total=page_count,
            finished_at=func.now(),
        )
        document.warnings = [w for w in document.warnings if w["code"] != _NO_INVOICE["code"]]
        if summary.invoice_count == 0:
            document.warnings = [*document.warnings, _NO_INVOICE]
        self._add_event(
            session,
            job,
            "invoices_extracted",
            f"{summary.invoice_count:,} invoice(s) found; {summary.review_count:,} need a check.",
            {
                "invoice_count": summary.invoice_count,
                "invoices_to_review": summary.review_count,
            },
        )
        # Also without invoices: comparisons with those of an earlier run have to go.
        self._commit_and_continue_with(session, document, JobType.VALIDATION, summary.invoice_count)

    def _validate(
        self, session: Session, job: ProcessingJob, attempt: int, document: Document
    ) -> None:
        def report_progress(checked: int, invoice_count: int) -> None:
            self._record_progress(session, job.id, attempt, checked, invoice_count)
            session.commit()

        summary = self._validation.run(session, document.id, report_progress)
        # The comparison can take long, and now() is when its transaction began.
        self._update_owned_job(
            session,
            job.id,
            attempt,
            status=JobStatus.SUCCEEDED,
            finished_at=func.clock_timestamp(),
        )
        _complete(document, needs_review=document_needs_review(session, document))
        self._add_event(
            session,
            job,
            "invoices_validated",
            f"{summary.invoice_count:,} invoice(s) checked; {summary.review_count:,} need a check. "
            f"{summary.match_count:,} match(es) with other invoices.",
            {
                "invoice_count": summary.invoice_count,
                "by_status": {status.value: count for status, count in summary.counts.items()},
                "match_count": summary.match_count,
            },
        )
        session.commit()

    def _index(self, session: Session, job: ProcessingJob, attempt: int) -> None:
        def report_progress(pages_done: int) -> None:
            self._record_progress(session, job.id, attempt, pages_done, None)
            session.commit()

        summary = self._search_index.run(session, job.document_id, report_progress)
        self._update_owned_job(
            session, job.id, attempt, status=JobStatus.SUCCEEDED, finished_at=func.now()
        )
        if summary.page_count:
            self._add_event(
                session,
                job,
                "indexed_for_search",
                f"{summary.page_count:,} page(s) can now be found by meaning.",
                {"page_count": summary.page_count, "passage_count": summary.passage_count},
            )
        session.commit()

    def _commit_and_continue_with(
        self, session: Session, document: Document, job_type: JobType, progress_total: int
    ) -> None:
        """The document stays in processing until the last job is done."""
        job = ProcessingJob(
            document_id=document.id, job_type=job_type, progress_total=progress_total
        )
        session.add(job)
        session.commit()
        self._enqueue(job.id, 0)

    def _retry_or_fail(
        self,
        session: Session,
        job_id: uuid.UUID,
        attempt: int,
        code: str,
        message: str,
        wait_seconds: int = 0,
    ) -> None:
        if attempt >= self._max_attempts:
            self._fail(session, job_id, attempt, code, message)
            return
        delay = min(max(_RETRY_DELAY_SECONDS * attempt, wait_seconds), _LONGEST_RETRY_DELAY_SECONDS)
        try:
            job = self._update_owned_job(
                session,
                job_id,
                attempt,
                status=JobStatus.QUEUED,
                # Counted from the planned start, or the job would look lost while it waits.
                heartbeat_at=func.now() + timedelta(seconds=delay),
                error_code=code,
                error_message=message,
            )
        except _JobTakenOverError:
            session.rollback()
            return
        self._update_document(session, job, status=DocumentStatus.QUEUED)
        self._add_event(
            session, job, "retry_scheduled", f"{message} Attempt {attempt + 1} will follow."
        )
        session.commit()
        self._enqueue(job_id, delay)

    def _fail(
        self, session: Session, job_id: uuid.UUID, attempt: int, code: str, message: str
    ) -> None:
        try:
            job = self._update_owned_job(
                session,
                job_id,
                attempt,
                status=JobStatus.FAILED,
                error_code=code,
                error_message=message,
                finished_at=func.now(),
            )
        except _JobTakenOverError:
            session.rollback()
            return
        self._update_document(
            session,
            job,
            status=DocumentStatus.FAILED,
            error_code=code,
            error_message=message,
            processed_at=func.now(),
        )
        is_indexing = job.job_type == JobType.SEARCH_INDEXING
        event_type = "search_indexing_failed" if is_indexing else "processing_failed"
        self._add_event(session, job, event_type, message, {"error_code": code})
        session.commit()

    def _update_document(self, session: Session, job: ProcessingJob, **values: Any) -> None:
        """Indexing leaves the document alone: it is finished, or another job works on it."""
        if job.job_type != JobType.SEARCH_INDEXING:
            session.execute(update(Document).where(Document.id == job.document_id).values(**values))

    def _update_owned_job(
        self, session: Session, job_id: uuid.UUID, attempt: int, **values: Any
    ) -> ProcessingJob:
        """Change the job only while this attempt still owns it."""
        job = session.scalar(
            update(ProcessingJob)
            .where(
                ProcessingJob.id == job_id,
                ProcessingJob.attempts == attempt,
                ProcessingJob.status == JobStatus.RUNNING,
            )
            .values({"heartbeat_at": func.now(), **values})
            .returning(ProcessingJob)
        )
        if job is None:
            raise _JobTakenOverError
        return job

    def _add_event(
        self,
        session: Session,
        job: ProcessingJob,
        event_type: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        session.add(
            ProcessingEvent(
                document_id=job.document_id,
                job_id=job.id,
                event_type=event_type,
                message=message,
                details=details,
            )
        )


def _complete(document: Document, needs_review: bool) -> None:
    document.status = DocumentStatus.NEEDS_REVIEW if needs_review else DocumentStatus.COMPLETED
    document.processed_at = func.clock_timestamp()
