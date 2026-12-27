"""Runs the extraction over a stored document and saves what it finds."""

import hashlib
import logging
import time
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import batched

from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.extraction.extractor import extract_invoices
from app.extraction.llm import LlmClient, ask_model, parse_answer
from app.extraction.prompts import PROMPT_VERSION
from app.extraction.types import (
    HEADER_FIELDS,
    LINE_FIELDS,
    ExtractedField,
    ExtractedInvoice,
    Prompt,
    SourcePage,
)
from app.models import DocumentPage, Extraction, ExtractionCall, Invoice, LineItem
from app.models.enums import TextSource
from app.processing.text import clean_text

logger = logging.getLogger(__name__)

_PAGES_PER_QUERY = 20
_INVOICES_PER_COMMIT = 200

# Called with the number of pages read so far. Commits, and raises if the job was taken away.
type ReportProgress = Callable[[int], None]


@dataclass(frozen=True)
class ExtractionSummary:
    invoice_count: int
    review_count: int


class InvoiceExtractionService:
    def __init__(self, client: LlmClient, part_characters: int) -> None:
        self._client = client
        self._part_characters = part_characters

    def run(
        self, session: Session, document_id: uuid.UUID, report_progress: ReportProgress
    ) -> ExtractionSummary:
        """Extract every invoice. The caller commits the end, together with the job."""
        extraction = self._open_extraction(session, document_id)
        pages_read = 0

        def pages() -> Iterator[SourcePage]:
            nonlocal pages_read
            for page in _load_pages(session, document_id):
                yield page
                pages_read += 1

        def ask[Answer: BaseModel](prompt: Prompt, answer: type[Answer]) -> Answer:
            report_progress(pages_read)
            return self._ask(session, extraction.id, prompt, answer)

        invoice_count = review_count = 0
        invoices = extract_invoices(pages(), ask, self._part_characters)
        for batch in batched(invoices, _INVOICES_PER_COMMIT, strict=False):
            _store(session, document_id, extraction.id, invoice_count, batch)
            invoice_count += len(batch)
            review_count += sum(invoice.requires_review for invoice in batch)
            report_progress(pages_read)

        session.execute(
            update(Extraction)
            .where(Extraction.document_id == document_id, Extraction.is_current)
            .values(is_current=False)
        )
        extraction.is_current = True
        extraction.invoice_count = invoice_count
        extraction.finished_at = func.now()
        session.flush()
        return ExtractionSummary(invoice_count, review_count)

    def _open_extraction(self, session: Session, document_id: uuid.UUID) -> Extraction:
        """Continue the run that did not finish, or start a new one."""
        extraction = session.scalar(
            select(Extraction)
            .where(
                Extraction.document_id == document_id,
                Extraction.finished_at.is_(None),
                Extraction.model_name == self._client.model,
                Extraction.prompt_version == PROMPT_VERSION,
            )
            .order_by(Extraction.created_at.desc())
            .limit(1)
        )
        if extraction is None:
            extraction = Extraction(
                document_id=document_id,
                model_name=self._client.model,
                prompt_version=PROMPT_VERSION,
            )
            session.add(extraction)
        else:
            # The answers are kept, and the invoices are built from them again.
            session.execute(delete(Invoice).where(Invoice.extraction_id == extraction.id))
        session.commit()
        return extraction

    def _ask[Answer: BaseModel](
        self, session: Session, extraction_id: uuid.UUID, prompt: Prompt, answer: type[Answer]
    ) -> Answer:
        key = hashlib.sha256(
            "\0".join((answer.__name__, prompt.system, prompt.user)).encode()
        ).hexdigest()
        saved = session.scalar(
            select(ExtractionCall.answer).where(
                ExtractionCall.extraction_id == extraction_id, ExtractionCall.prompt_sha256 == key
            )
        )
        # Ends the transaction, so that no database connection is held while the model thinks.
        session.commit()
        if saved is not None:
            return parse_answer(saved, answer)

        started_at = time.perf_counter()
        parsed, completion = ask_model(self._client, prompt, answer)
        duration_ms = round((time.perf_counter() - started_at) * 1000)
        session.add(
            ExtractionCall(
                extraction_id=extraction_id,
                prompt_sha256=key,
                answer=clean_text(completion.content),
                input_tokens=completion.input_tokens,
                output_tokens=completion.output_tokens,
                duration_ms=duration_ms,
            )
        )
        session.commit()
        logger.info(
            "Language model answered",
            extra={
                "extraction_id": extraction_id,
                "duration_ms": duration_ms,
                "input_tokens": completion.input_tokens,
                "output_tokens": completion.output_tokens,
            },
        )
        return parsed


def _load_pages(session: Session, document_id: uuid.UUID) -> Iterator[SourcePage]:
    last = 0
    while True:
        pages = session.scalars(
            select(DocumentPage)
            .where(DocumentPage.document_id == document_id, DocumentPage.page_number > last)
            .order_by(DocumentPage.page_number)
            .limit(_PAGES_PER_QUERY)
        ).all()
        if not pages:
            return
        last = pages[-1].page_number
        for page in pages:
            session.expunge(page)
            yield SourcePage(
                page_number=page.page_number,
                content=page.content,
                # A bad cell in a sheet says nothing about the cells around it.
                is_doubtful=page.requires_review and page.text_source != TextSource.SPREADSHEET,
                ocr_confidence=page.ocr_confidence,
                sheet_name=page.sheet_name,
                table_rows=page.table_rows,
            )


def _store(
    session: Session,
    document_id: uuid.UUID,
    extraction_id: uuid.UUID,
    already_stored: int,
    invoices: Iterable[ExtractedInvoice],
) -> None:
    invoice_rows = []
    item_rows = []
    for position, invoice in enumerate(invoices, start=already_stored + 1):
        invoice_id = uuid.uuid4()
        invoice_rows.append(
            {
                "id": invoice_id,
                "document_id": document_id,
                "extraction_id": extraction_id,
                "position": position,
                "requires_review": invoice.requires_review,
                **_columns(invoice.fields, HEADER_FIELDS),
            }
        )
        item_rows.extend(
            {
                "id": uuid.uuid4(),
                "invoice_id": invoice_id,
                "position": item_position,
                **_columns(item, LINE_FIELDS),
            }
            for item_position, item in enumerate(invoice.line_items, start=1)
        )
    session.execute(insert(Invoice), invoice_rows)
    if item_rows:
        session.execute(insert(LineItem), item_rows)


def _columns(fields: dict[str, ExtractedField], names: Iterable[str]) -> dict[str, object]:
    return {
        **{name: fields[name].value for name in names},
        "field_details": {name: fields[name].details() for name in names},
    }
