"""Finds documents and invoices by words, by field and by status. By meaning: semantic_search.py.

Only current invoices count, and for a corrected field only the corrected value.
"""

import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from functools import partial
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    Text,
    and_,
    case,
    cast,
    false,
    func,
    literal_column,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import InstrumentedAttribute, Session, joinedload, selectinload

from app.models import Correction, Document, DocumentPage, Extraction, Invoice, InvoiceValidation
from app.models.enums import DocumentStatus, FileType, ValidationStatus
from app.services.errors import InvoiceNotFoundError

_MAX_WORDS = 20
# Shorter ones have to be a whole word. Every other amount begins with a 4.
_SHORTEST_BEGINNING = 3
_PAGES_SHOWN = 3
_SNIPPET_CHARACTERS = 80
_SIMPLE = literal_column("'simple'")


@dataclass(frozen=True)
class DocumentFilters:
    words: str | None = None
    status: DocumentStatus | None = None
    file_type: FileType | None = None


@dataclass(frozen=True)
class InvoiceFilters:
    """All of them have to hold for the same invoice."""

    # Parts of a number or name, in capital or small letters.
    invoice_number: str | None = None
    supplier: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    validation_status: ValidationStatus | None = None


@dataclass(frozen=True)
class PageMatch:
    page_number: int
    sheet_name: str | None
    snippet: str | None


@dataclass(frozen=True)
class FoundDocument:
    document: Document
    # The first pages that hold all the words.
    matches: Sequence[PageMatch] = ()


class SearchService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def find_documents(
        self, page: int, page_size: int, filters: DocumentFilters, invoice_filters: InvoiceFilters
    ) -> tuple[list[FoundDocument], int]:
        """Newest first."""
        query = filter_documents(filters, invoice_filters)
        words = _split(filters.words)
        documents = self._session.scalars(
            _page(query.order_by(Document.created_at.desc(), Document.id), page, page_size)
        ).all()
        matches = self._find_pages([document.id for document in documents], words) if words else {}
        found = [FoundDocument(document, matches.get(document.id, ())) for document in documents]
        return found, self._count(query)

    def find_invoices(
        self, page: int, page_size: int, filters: InvoiceFilters
    ) -> tuple[list[tuple[Invoice, Document]], int]:
        """Those of the newest document first."""
        query = (
            _current_invoices(Invoice, Document)
            .join(Document, Document.id == Invoice.document_id)
            .where(*_invoice_conditions(filters))
        )
        rows = self._session.execute(
            _page(
                query.order_by(Document.created_at.desc(), Document.id, Invoice.position),
                page,
                page_size,
            ).options(selectinload(Invoice.line_items), joinedload(Invoice.validation))
        )
        return [(invoice, document) for invoice, document in rows], self._count(query)

    def get_invoice(self, invoice_id: uuid.UUID) -> tuple[Invoice, Document]:
        row = self._session.execute(
            _current_invoices(Invoice, Document)
            .join(Document, Document.id == Invoice.document_id)
            .where(Invoice.id == invoice_id)
            .options(selectinload(Invoice.line_items), joinedload(Invoice.validation))
            # After a correction in the same request, the corrections have to be read again.
            .execution_options(populate_existing=True)
        ).one_or_none()
        if row is None:
            raise InvoiceNotFoundError
        invoice, document = row
        return invoice, document

    def _find_pages(
        self, document_ids: list[uuid.UUID], words: list[str]
    ) -> dict[uuid.UUID, list[PageMatch]]:
        order = func.row_number().over(
            partition_by=DocumentPage.document_id, order_by=DocumentPage.page_number
        )
        ranked = (
            select(DocumentPage.id, order.label("place"))
            .where(DocumentPage.document_id.in_(document_ids), _has_words(words))
            .subquery()
        )
        rows = self._session.execute(
            select(
                DocumentPage.document_id,
                DocumentPage.page_number,
                DocumentPage.sheet_name,
                DocumentPage.content,
            )
            .join(ranked, ranked.c.id == DocumentPage.id)
            .where(ranked.c.place <= _PAGES_SHOWN)
            .order_by(DocumentPage.document_id, DocumentPage.page_number)
        )
        matches: dict[uuid.UUID, list[PageMatch]] = {}
        for document_id, page_number, sheet_name, content in rows:
            match = PageMatch(page_number, sheet_name, _snippet(content, words[0]))
            matches.setdefault(document_id, []).append(match)
        return matches

    def _count(self, query: Select[Any]) -> int:
        rows = query.with_only_columns(func.count(), maintain_column_froms=True)
        return self._session.scalar(rows) or 0


def filter_documents(
    filters: DocumentFilters, invoice_filters: InvoiceFilters
) -> Select[tuple[Document]]:
    query = select(Document)
    if filters.status is not None:
        query = query.where(Document.status == filters.status)
    if filters.file_type is not None:
        query = query.where(Document.file_type == filters.file_type)
    if conditions := _invoice_conditions(invoice_filters):
        query = query.where(
            Document.id.in_(_current_invoices(Invoice.document_id).where(*conditions))
        )
    if words := _split(filters.words):
        in_name = and_(
            *(Document.original_filename.icontains(word, autoescape=True) for word in words)
        )
        in_text = Document.id.in_(select(DocumentPage.document_id).where(_has_words(words)))
        query = query.where(or_(in_name, in_text))
    return query


def _page(query: Select[Any], page: int, page_size: int) -> Select[Any]:
    return query.limit(page_size).offset((page - 1) * page_size)


def _current_invoices(*columns: Any) -> Select[Any]:
    return (
        select(*columns)
        .select_from(Invoice)
        .join(Extraction, Extraction.id == Invoice.extraction_id)
        .where(Extraction.is_current)
    )


def _split(text: str | None) -> list[str]:
    words = [word for word in (text or "").split() if any(map(str.isalnum, word))]
    return words[:_MAX_WORDS]


def _has_words(words: list[str]) -> ColumnElement[bool]:
    """All words are on the page. The beginning of a word is enough.

    INV-204 becomes 'inv' <-> '204':*, which means inv directly followed by 204...
    """
    conditions = []
    for word in words:
        # The same treatment of punctuation as in DocumentPage.search_vector.
        parts = func.regexp_replace(word, r"[\W_]+", " ", "g")
        ending = ":*" if len(word) >= _SHORTEST_BEGINNING else ""
        phrase = func.nullif(cast(func.phraseto_tsquery(_SIMPLE, parts), Text), "")
        conditions.append(DocumentPage.search_vector.op("@@")(cast(phrase + ending, TSQUERY)))
    return and_(*conditions) if conditions else false()


def _snippet(content: str, word: str) -> str | None:
    """The text around the first place where the word stands."""
    parts = [part for part in re.split(r"[\W_]+", word) if part]
    pattern = r"(?<![^\W_])" + r"[\W_]+".join(map(re.escape, parts))
    match = re.search(pattern, content, re.IGNORECASE)
    if match is None:
        return None
    start = max(match.start() - _SNIPPET_CHARACTERS, 0)
    end = match.end() + _SNIPPET_CHARACTERS
    text = " ".join(content[start:end].split())
    return f"{'…' if start else ''}{text}{'…' if end < len(content) else ''}"


def _invoice_conditions(filters: InvoiceFilters) -> list[ColumnElement[bool]]:
    conditions = []
    for column, part in (
        (Invoice.invoice_number, (filters.invoice_number or "").strip()),
        (Invoice.supplier_name, (filters.supplier or "").strip()),
    ):
        if part:
            has_part = partial(_contains, part)
            conditions.append(_current_value(column, has_part))
    if (earliest := filters.date_from) is not None:
        conditions.append(_current_value(Invoice.invoice_date, lambda value: value >= earliest))
    if (latest := filters.date_to) is not None:
        conditions.append(_current_value(Invoice.invoice_date, lambda value: value <= latest))
    if filters.validation_status is not None:
        conditions.append(
            Invoice.id.in_(
                select(InvoiceValidation.invoice_id).where(
                    InvoiceValidation.status == filters.validation_status
                )
            )
        )
    return conditions


def _contains(part: str, value: ColumnElement[Any]) -> ColumnElement[bool]:
    return value.icontains(part, autoescape=True)


def _current_value(
    column: InstrumentedAttribute[Any],
    condition: Callable[[ColumnElement[Any]], ColumnElement[bool]],
) -> ColumnElement[bool]:
    """The condition holds for the corrected value, or for the extracted one if there is none."""
    is_this_field = and_(
        Correction.is_current, Correction.line_item_id.is_(None), Correction.field == column.key
    )
    corrected = select(Correction.invoice_id).where(is_this_field)
    # CASE, because PostgreSQL may otherwise convert the values of other fields first and fail.
    value = case((Correction.field == column.key, cast(Correction.corrected_value, column.type)))
    return or_(
        and_(condition(column), Invoice.id.not_in(corrected)),
        Invoice.id.in_(corrected.where(condition(value))),
    )
