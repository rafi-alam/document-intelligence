"""Reads stored validation results and comparisons. Only the current invoices count."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, aliased, contains_eager, selectinload

from app.models import Document, Extraction, Invoice, InvoiceValidation, Verification
from app.models.enums import MatchStatus, ValidationStatus, VerificationKind
from app.services.errors import DocumentNotFoundError

_MAX_UNMATCHED = 100


@dataclass(frozen=True)
class Unmatched:
    total: int
    # The first ones, each with the name of its file.
    invoices: list[tuple[Invoice, str]]


@dataclass(frozen=True)
class DocumentComparison:
    matched: int
    possible: int
    with_differences: int
    only_in_a: Unmatched
    only_in_b: Unmatched


class ValidationResultService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_validations(
        self,
        page: int,
        page_size: int,
        document_id: uuid.UUID | None = None,
        status: ValidationStatus | None = None,
    ) -> tuple[list[tuple[InvoiceValidation, str]], int]:
        """Newest first. Each result comes with the name of its file."""
        query = (
            select(InvoiceValidation, Document.original_filename)
            .join(InvoiceValidation.invoice)
            .join(Document, Document.id == Invoice.document_id)
            .join(Extraction, Extraction.id == Invoice.extraction_id)
            .where(Extraction.is_current)
        )
        if document_id is not None:
            self._check_document(document_id)
            query = query.where(Invoice.document_id == document_id)
        if status is not None:
            query = query.where(InvoiceValidation.status == status)
        rows = self._session.execute(
            _page(query, page, page_size)
            .order_by(Document.created_at.desc(), Document.id, Invoice.position)
            .options(
                contains_eager(InvoiceValidation.invoice),
                selectinload(InvoiceValidation.findings),
                selectinload(InvoiceValidation.acceptances),
            )
        )
        return [(row, filename) for row, filename in rows], self._count(query)

    def list_verifications(
        self,
        page: int,
        page_size: int,
        document_id: uuid.UUID | None = None,
        other_document_id: uuid.UUID | None = None,
        kind: VerificationKind | None = None,
        match_status: MatchStatus | None = None,
        requires_review: bool | None = None,
        invoice_id: uuid.UUID | None = None,
    ) -> tuple[list[tuple[Verification, str, str]], int]:
        """Newest first. Each comparison comes with the names of both files."""
        invoice_a, invoice_b = aliased(Invoice), aliased(Invoice)
        document_a, document_b = aliased(Document), aliased(Document)
        extraction_a, extraction_b = aliased(Extraction), aliased(Extraction)
        query = (
            select(Verification, document_a.original_filename, document_b.original_filename)
            .join(invoice_a, Verification.invoice_a)
            .join(invoice_b, Verification.invoice_b)
            .join(document_a, document_a.id == invoice_a.document_id)
            .join(document_b, document_b.id == invoice_b.document_id)
            .join(extraction_a, extraction_a.id == invoice_a.extraction_id)
            .join(extraction_b, extraction_b.id == invoice_b.extraction_id)
            .where(extraction_a.is_current, extraction_b.is_current)
        )
        for wanted in (document_id, other_document_id):
            if wanted is not None:
                self._check_document(wanted)
        if document_id is not None and other_document_id is not None:
            query = query.where(_is_between(invoice_a, invoice_b, document_id, other_document_id))
        elif either := document_id or other_document_id:
            query = query.where(
                or_(invoice_a.document_id == either, invoice_b.document_id == either)
            )
        if invoice_id is not None:
            query = query.where(
                or_(
                    Verification.invoice_a_id == invoice_id, Verification.invoice_b_id == invoice_id
                )
            )
        if kind is not None:
            query = query.where(Verification.kind == kind)
        if match_status is not None:
            query = query.where(Verification.match_status == match_status)
        if requires_review is not None:
            query = query.where(Verification.requires_review == requires_review)
        rows = self._session.execute(
            _page(query, page, page_size)
            .order_by(Verification.created_at.desc(), invoice_a.position, Verification.id)
            .options(
                contains_eager(Verification.invoice_a.of_type(invoice_a)),
                contains_eager(Verification.invoice_b.of_type(invoice_b)),
            )
        )
        return [(row, name_a, name_b) for row, name_a, name_b in rows], self._count(query)

    def compare_documents(self, a: uuid.UUID, b: uuid.UUID) -> DocumentComparison:
        self._check_document(a)
        self._check_document(b)
        invoice_a, invoice_b = aliased(Invoice), aliased(Invoice)
        is_matched = Verification.match_status == MatchStatus.MATCHED
        matched, possible, with_differences = self._session.execute(
            select(
                func.count().filter(is_matched),
                func.count().filter(Verification.match_status == MatchStatus.POSSIBLE),
                func.count().filter(
                    is_matched, Verification.comparisons.contains([{"requires_review": True}])
                ),
            )
            .join(invoice_a, Verification.invoice_a)
            .join(invoice_b, Verification.invoice_b)
            .where(
                _is_between(invoice_a, invoice_b, a, b),
                _is_current(invoice_a),
                _is_current(invoice_b),
            )
        ).one()
        return DocumentComparison(
            matched, possible, with_differences, self._unmatched(a, b), self._unmatched(b, a)
        )

    def _unmatched(self, document_id: uuid.UUID, other_document_id: uuid.UUID) -> Unmatched:
        other = aliased(Invoice)
        partner = (
            select(Verification.id)
            .join(
                other,
                or_(
                    and_(
                        Verification.invoice_a_id == Invoice.id,
                        Verification.invoice_b_id == other.id,
                    ),
                    and_(
                        Verification.invoice_b_id == Invoice.id,
                        Verification.invoice_a_id == other.id,
                    ),
                ),
            )
            .where(other.document_id == other_document_id, _is_current(other))
            .correlate(Invoice)
        )
        query = (
            select(Invoice, Document.original_filename)
            .join(Document, Document.id == Invoice.document_id)
            .where(Invoice.document_id == document_id, _is_current(Invoice), ~partner.exists())
        )
        rows = self._session.execute(query.order_by(Invoice.position).limit(_MAX_UNMATCHED))
        return Unmatched(self._count(query), [(invoice, filename) for invoice, filename in rows])

    def _check_document(self, document_id: uuid.UUID) -> None:
        if self._session.get(Document, document_id) is None:
            raise DocumentNotFoundError

    def _count(self, query: Select[Any]) -> int:
        rows = query.with_only_columns(func.count(), maintain_column_froms=True)
        return self._session.scalar(rows) or 0


def _page(query: Select[Any], page: int, page_size: int) -> Select[Any]:
    return query.limit(page_size).offset((page - 1) * page_size)


def _is_current(invoice: Any) -> Any:
    return (
        select(Extraction.id)
        .where(Extraction.id == invoice.extraction_id, Extraction.is_current)
        .correlate(invoice)
        .exists()
    )


def _is_between(invoice_a: Any, invoice_b: Any, first: uuid.UUID, second: uuid.UUID) -> Any:
    """The pair is stored in one order only, so look for both."""
    return or_(
        and_(invoice_a.document_id == first, invoice_b.document_id == second),
        and_(invoice_a.document_id == second, invoice_b.document_id == first),
    )
