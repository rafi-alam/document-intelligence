"""What a list of documents says about the invoices in each one."""

import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Self

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.models import Document, Extraction, Invoice, InvoiceValidation, ValidationFinding
from app.models.enums import DocumentStatus, Severity, ValidationStatus
from app.services.validation import is_accepted

_WORST_FIRST = (ValidationStatus.INVALID, ValidationStatus.NEEDS_REVIEW, ValidationStatus.VALID)


@dataclass(frozen=True)
class InvoiceBrief:
    """Values in force, corrections included."""

    invoice_number: str | None
    invoice_date: date | None
    supplier_name: str | None
    total: Decimal | None
    currency: str | None

    @classmethod
    def from_row(cls, invoice: Invoice) -> Self:
        return cls(**{name: invoice.current_value(name) for name in cls.__dataclass_fields__})


@dataclass(frozen=True)
class InvoicesOverview:
    count: int = 0
    # The worst among the invoices. None while they have not all been checked.
    validation_status: ValidationStatus | None = None
    # The most serious finding that nobody accepted.
    problem: str | None = None
    # Set when the document holds exactly one invoice.
    only: InvoiceBrief | None = None


def summarize_invoices(
    session: Session, document_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, InvoicesOverview]:
    """Has an entry for every document. The number of queries does not depend on their number."""
    of_these = (Extraction.document_id.in_(document_ids), Extraction.is_current)
    # While a document is processed, the last outcome is about to be replaced.
    is_settled = Document.status.in_((DocumentStatus.COMPLETED, DocumentStatus.NEEDS_REVIEW))
    counts: dict[uuid.UUID, dict[ValidationStatus | None, int]] = defaultdict(dict)
    for document_id, status, count in session.execute(
        select(Extraction.document_id, InvoiceValidation.status, func.count())
        .join(Invoice, Invoice.extraction_id == Extraction.id)
        .join(Document, Document.id == Extraction.document_id)
        .outerjoin(InvoiceValidation, (InvoiceValidation.invoice_id == Invoice.id) & is_settled)
        .where(*of_these)
        .group_by(Extraction.document_id, InvoiceValidation.status)
    ):
        counts[document_id][status] = count

    problems = {
        document_id: description
        for document_id, description in session.execute(
            select(Extraction.document_id, ValidationFinding.description)
            .ext(distinct_on(Extraction.document_id))
            .join(Invoice, Invoice.extraction_id == Extraction.id)
            .join(Document, Document.id == Extraction.document_id)
            .join(ValidationFinding, ValidationFinding.invoice_id == Invoice.id)
            .where(*of_these, is_settled, ValidationFinding.requires_review, ~is_accepted())
            .order_by(
                Extraction.document_id,
                (ValidationFinding.severity == Severity.ERROR).desc(),
                Invoice.position,
                ValidationFinding.verification_id.is_not(None),
                ValidationFinding.position,
            )
        )
    }

    single = [document_id for document_id, found in counts.items() if sum(found.values()) == 1]
    briefs = {
        invoice.document_id: InvoiceBrief.from_row(invoice)
        for invoice in session.scalars(
            select(Invoice)
            .join(Extraction, Extraction.id == Invoice.extraction_id)
            .where(Extraction.document_id.in_(single), Extraction.is_current)
        )
    }
    return {
        document_id: InvoicesOverview(
            count=sum(counts[document_id].values()),
            validation_status=_worst(counts[document_id]),
            problem=problems.get(document_id),
            only=briefs.get(document_id),
        )
        for document_id in document_ids
    }


def _worst(counts: dict[ValidationStatus | None, int]) -> ValidationStatus | None:
    if None in counts:
        return None
    return next((status for status in _WORST_FIRST if status in counts), None)
