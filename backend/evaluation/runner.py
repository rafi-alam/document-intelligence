"""Puts the dataset through the same code that the API and the worker use.

It works in its own database, so documents that people uploaded are neither changed nor compared
with. Documents go one after the other; waiting in the queue is therefore not measured.
"""

import os
import tempfile
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.extraction.types import HEADER_FIELDS, LINE_FIELDS
from app.models import Document, Extraction, Invoice, InvoiceValidation, ProcessingJob, Verification
from app.models.enums import JobType
from app.processing.types import ReaderOptions
from app.services.documents import DocumentService
from app.services.invoice_extraction import InvoiceExtractionService
from app.services.processing import ProcessingService
from app.services.search_index import SearchIndexService
from app.services.storage import FileStorage
from app.services.validation import ValidationService
from app.validation.types import ValidationOptions, display
from evaluation.labels import DATASET, Dataset, LabelledDocument
from evaluation.models import RecordingClient, StandIn
from evaluation.scoring import ReadDocument, ReadInvoice, ReadPair, ReadValue

# The model cannot be used at all, so going on would only count documents as failed.
_STOP_CODES = {
    "llm_daily_limit_reached", "llm_key_refused", "llm_model_not_found", "llm_unavailable",
}  # fmt: skip


class EvaluationStoppedError(Exception):
    """The run could not be finished. The answers so far are kept."""


@contextmanager
def separate_database() -> Iterator[None]:
    """A fresh database next to the one of the application. It stays there to look at."""
    settings = get_settings()
    name = f"{settings.postgres_db}_evaluation"
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    previous = os.environ.get("POSTGRES_DB")
    os.environ["POSTGRES_DB"] = name
    _forget_connections()
    try:
        command.upgrade(Config("alembic.ini"), "head")
        yield
    finally:
        get_engine().dispose()
        if previous is None:
            del os.environ["POSTGRES_DB"]
        else:
            os.environ["POSTGRES_DB"] = previous
        _forget_connections()


def _forget_connections() -> None:
    for cached in (get_settings, get_engine, get_session_factory):
        cached.cache_clear()


def run(
    dataset: Dataset,
    client: RecordingClient | StandIn,
    folder: Path = DATASET,
    report: Callable[[str], None] = lambda _: None,
) -> tuple[list[ReadDocument], list[ReadPair]]:
    """Needs separate_database."""
    with tempfile.TemporaryDirectory() as storage:
        pipeline = _Pipeline(client, FileStorage(Path(storage)))
        for number, document in enumerate(dataset.documents, start=1):
            pipeline.process(document, folder / "files" / document.file)
            measured = pipeline.measured[document.file]
            report(
                f"{number:3}/{len(dataset.documents)}  {document.file:32} {measured.status:13}"
                f"{measured.seconds:6.1f} s"
            )
    with get_session_factory()() as session:
        return pipeline.results(session)


class _Pipeline:
    def __init__(self, client: RecordingClient | StandIn, storage: FileStorage) -> None:
        settings = get_settings()
        self._client = client
        self._storage = storage
        self._jobs: deque[tuple[uuid.UUID, int]] = deque()
        self._processing = ProcessingService(
            sessions=get_session_factory(),
            storage=storage,
            enqueue=lambda job_id, delay: self._jobs.append((job_id, delay)),
            options=ReaderOptions(
                ocr_languages=settings.ocr_languages,
                ocr_threads=settings.ocr_threads,
                ocr_dpi=settings.ocr_dpi,
                ocr_page_timeout_seconds=settings.ocr_page_timeout_seconds,
                ocr_review_confidence=settings.ocr_review_confidence,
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
            search_index=SearchIndexService(_no_embedder),
            invoice_extraction=InvoiceExtractionService(client, settings.llm_part_characters),
        )
        self.measured: dict[str, ReadDocument] = {}
        self._files: dict[uuid.UUID, str] = {}

    def process(self, label: LabelledDocument, path: Path) -> None:
        if isinstance(self._client, StandIn):
            self._client.document = label
        requests, answers = self._client.new_requests, self._client.answer_seconds
        started = time.perf_counter()
        with get_session_factory()() as session, path.open("rb") as file:
            service = DocumentService(
                session,
                self._storage,
                lambda job_id: self._jobs.append((job_id, 0)),
                max_file_size_bytes=get_settings().max_file_size_bytes,
                llm_enabled=True,
            )
            outcome = service.upload(label.file, file)
            document_id = outcome.document.id if outcome.document else None
        seconds = {"read": 0.0, "other": time.perf_counter() - started}
        if outcome.error:
            self.measured[label.file] = ReadDocument(
                label.file, "rejected", outcome.error.code, other_seconds=seconds["other"]
            )
            return
        assert document_id is not None and not outcome.is_duplicate  # noqa: S101
        self._files[document_id] = label.file
        while self._jobs:
            job_id, delay = self._jobs.popleft()
            time.sleep(delay)
            self._run(job_id, seconds)
        with get_session_factory()() as session:
            document = session.get_one(Document, document_id)
            if document.error_code in _STOP_CODES:
                raise EvaluationStoppedError(f"{label.file}: {document.error_message}")
            self.measured[label.file] = ReadDocument(
                file=label.file,
                status=document.status.value,
                error=document.error_code,
                page_count=document.page_count,
                requests=self._client.new_requests - requests,
                read_seconds=round(seconds["read"], 3),
                model_seconds=round(self._client.answer_seconds - answers, 3),
                other_seconds=round(seconds["other"], 3),
            )

    def _run(self, job_id: uuid.UUID, seconds: dict[str, float]) -> None:
        with get_session_factory()() as session:
            job_type = session.get_one(ProcessingJob, job_id).job_type
        in_model = self._client.seconds_here
        started = time.perf_counter()
        self._processing.run(job_id)
        needed = time.perf_counter() - started - (self._client.seconds_here - in_model)
        seconds["read" if job_type == JobType.TEXT_EXTRACTION else "other"] += needed

    def results(self, session: Session) -> tuple[list[ReadDocument], list[ReadPair]]:
        """Read at the end, because a later document can change the result of an earlier one."""
        invoices = session.scalars(
            select(Invoice)
            .join(Extraction, Extraction.id == Invoice.extraction_id)
            .where(Extraction.is_current)
            .options(
                selectinload(Invoice.line_items),
                selectinload(Invoice.validation).selectinload(InvoiceValidation.findings),
            )
            .order_by(Invoice.position)
        ).all()
        found: dict[str, list[ReadInvoice]] = {file: [] for file in self.measured}
        places: dict[uuid.UUID, tuple[str, int]] = {}
        for invoice in invoices:
            file = self._files[invoice.document_id]
            found[file].append(_read(invoice))
            places[invoice.id] = (file, len(found[file]))
        documents = []
        for file, measured in self.measured.items():
            values = {**vars(measured), "invoices": found[file]}
            if file in self._files.values():
                document = session.scalars(
                    select(Document).where(Document.original_filename == file)
                ).one()
                values["status"] = document.status.value
            documents.append(ReadDocument(**values))
        pairs = [
            ReadPair(
                places[pair.invoice_a_id],
                places[pair.invoice_b_id],
                pair.match_status.value,
                tuple(
                    comparison["field"]
                    for comparison in pair.comparisons
                    if comparison["requires_review"]
                    and not comparison["field"].startswith("line_items[")
                ),
            )
            for pair in session.scalars(select(Verification))
        ]
        return documents, pairs


def _read(invoice: Invoice) -> ReadInvoice:
    def values(row, names) -> dict[str, ReadValue]:
        return {
            name: ReadValue(display(getattr(row, name)), row.field_details[name]["state"])
            for name in names
        }

    assert invoice.validation is not None  # noqa: S101
    return ReadInvoice(
        fields=values(invoice, HEADER_FIELDS),
        line_items=[values(item, LINE_FIELDS) for item in invoice.line_items],
        status=invoice.validation.status.value,
        rules={f.rule.value for f in invoice.validation.findings if f.requires_review},
    )


def _no_embedder():
    raise AssertionError("The evaluation does not index documents for search.")
