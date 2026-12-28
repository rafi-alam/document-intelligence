"""Checks the invoices of a document and stores what is wrong with them.

First every invoice is checked by itself. Then the document is compared with all others, which can
also change the outcome for invoices in those: a second copy makes the first one a duplicate too.
"""

import uuid
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ARRAY, Uuid, any_, bindparam, case, delete, func, insert, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Document,
    Extraction,
    FindingAcceptance,
    Invoice,
    InvoiceValidation,
    ProcessingEvent,
    ValidationFinding,
)
from app.models.acceptance import FINDING_IDENTITY
from app.models.enums import DocumentStatus, Severity, ValidationStatus
from app.services.validation_records import finding_rows, to_record
from app.services.verification import VerificationService, lock_comparisons
from app.validation.engine import validate
from app.validation.types import ValidationOptions
from app.verification.keys import name_key, number_key

_INVOICES_PER_BATCH = 200

# Called with the number of invoices checked and the number in all. Commits, and raises if the job
# was taken away.
type ReportProgress = Callable[[int, int], None]


@dataclass(frozen=True)
class ValidationSummary:
    invoice_count: int
    counts: dict[ValidationStatus, int]
    match_count: int

    @property
    def review_count(self) -> int:
        return self.invoice_count - self.counts.get(ValidationStatus.VALID, 0)


class ValidationService:
    def __init__(self, options: ValidationOptions) -> None:
        self._options = options
        self._verification = VerificationService(options.amount_tolerance)

    def run(
        self, session: Session, document_id: uuid.UUID, report_progress: ReportProgress
    ) -> ValidationSummary:
        """The caller commits the end, together with the job."""
        # The lock keeps a job that compares with this document from being in the way.
        lock_comparisons(session)
        session.execute(
            delete(InvoiceValidation).where(
                InvoiceValidation.invoice_id.in_(
                    select(Invoice.id).where(Invoice.document_id == document_id)
                )
            )
        )
        session.commit()

        invoice_count = session.scalar(
            select(func.count())
            .select_from(Invoice)
            .join(Extraction, Extraction.id == Invoice.extraction_id)
            .where(Extraction.document_id == document_id, Extraction.is_current)
        )
        assert invoice_count is not None  # noqa: S101  (count always gives a row)
        report_progress(0, invoice_count)
        checked = 0
        for batch in _load_invoices(session, document_id):
            self._check(session, batch)
            checked += len(batch)
            report_progress(checked, invoice_count)

        # From here to the commit only one document is compared at a time. Two copies that are
        # checked at the same moment would otherwise not see each other.
        lock_comparisons(session)
        comparison = self._verification.compare_with_others(session, document_id)
        _update_status(session, document_id, comparison.affected_invoice_ids)
        _update_other_documents(session, document_id, comparison.affected_invoice_ids)
        counts = session.execute(
            select(InvoiceValidation.status, func.count())
            .join(Invoice, Invoice.id == InvoiceValidation.invoice_id)
            .where(Invoice.document_id == document_id)
            .group_by(InvoiceValidation.status)
        )
        return ValidationSummary(
            invoice_count, {status: count for status, count in counts}, comparison.match_count
        )

    def _check(self, session: Session, invoices: Sequence[Invoice]) -> None:
        today = datetime.now(UTC).date()
        validations: list[dict[str, Any]] = []
        findings: list[dict[str, Any]] = []
        for invoice in invoices:
            record = to_record(invoice)
            report = validate(record, self._options, today)
            validations.append(
                {
                    "invoice_id": invoice.id,
                    "checks": report.checks,
                    "number_key": number_key(record.text("invoice_number")),
                    "supplier_key": name_key(record.text("supplier_name")),
                    "invoice_date": record.fields["invoice_date"].value,
                    "total": record.amount("total"),
                }
            )
            findings.extend(finding_rows(invoice.id, report.findings))
        session.execute(insert(InvoiceValidation), validations)
        if findings:
            session.execute(insert(ValidationFinding), findings)


def is_accepted() -> Any:
    """Condition for a ValidationFinding: a person accepted it as it is."""
    same = (
        getattr(FindingAcceptance, name).is_not_distinct_from(getattr(ValidationFinding, name))
        for name in FINDING_IDENTITY
    )
    return (
        select(FindingAcceptance.id)
        .where(FindingAcceptance.is_current, *same)
        .correlate(ValidationFinding)
        .exists()
    )


def refresh_status(session: Session, document: Document) -> None:
    """Decide again whether a document needs review, after a person accepted something in it.

    Needs lock_comparisons, and a document that is not being processed.
    """
    _update_status(session, document.id, ())
    needs_review = document_needs_review(session, document)
    document.status = DocumentStatus.NEEDS_REVIEW if needs_review else DocumentStatus.COMPLETED


def document_needs_review(session: Session, document: Document) -> bool:
    """True for doubtful text, no invoice at all, or an invoice that is not valid."""
    if document.text_requires_review:
        return True
    invoice_count, valid_count = session.execute(
        select(
            func.count(),
            func.count().filter(InvoiceValidation.status == ValidationStatus.VALID),
        )
        .select_from(Invoice)
        .join(Extraction, Extraction.id == Invoice.extraction_id)
        .outerjoin(InvoiceValidation, InvoiceValidation.invoice_id == Invoice.id)
        .where(Extraction.document_id == document.id, Extraction.is_current)
    ).one()
    return invoice_count == 0 or valid_count < invoice_count


def _load_invoices(session: Session, document_id: uuid.UUID) -> Iterator[Sequence[Invoice]]:
    last = 0
    while True:
        batch = session.scalars(
            select(Invoice)
            .join(Extraction, Extraction.id == Invoice.extraction_id)
            .where(
                Extraction.document_id == document_id,
                Extraction.is_current,
                Invoice.position > last,
            )
            .options(selectinload(Invoice.line_items))
            .order_by(Invoice.position)
            .limit(_INVOICES_PER_BATCH)
        ).all()
        if not batch:
            return
        last = batch[-1].position
        yield batch
        # Keeps memory flat for lists with many thousands of invoices.
        for invoice in batch:
            session.expunge(invoice)


def _is_any_of(column: Any, ids: Collection[uuid.UUID]) -> Any:
    """Like IN, without its limit on the number of values."""
    return column == any_(bindparam(None, list(ids), ARRAY(Uuid)))


def _update_status(session: Session, document_id: uuid.UUID, others: Collection[uuid.UUID]) -> None:
    """The one place that decides the status: it follows from the findings that nobody accepted."""
    findings = select(ValidationFinding.id).where(
        ValidationFinding.invoice_id == InvoiceValidation.invoice_id, ~is_accepted()
    )
    status = case(
        (
            findings.where(ValidationFinding.severity == Severity.ERROR).exists(),
            ValidationStatus.INVALID.value,
        ),
        (
            findings.where(ValidationFinding.requires_review).exists(),
            ValidationStatus.NEEDS_REVIEW.value,
        ),
        else_=ValidationStatus.VALID.value,
    )
    in_document = select(Invoice.id).where(Invoice.document_id == document_id)
    session.execute(
        update(InvoiceValidation)
        .where(
            or_(
                InvoiceValidation.invoice_id.in_(in_document),
                _is_any_of(InvoiceValidation.invoice_id, others),
            )
        )
        .values(status=status)
        .execution_options(synchronize_session=False)
    )


def _update_other_documents(
    session: Session, document_id: uuid.UUID, invoice_ids: Collection[uuid.UUID]
) -> None:
    if not invoice_ids:
        return
    # Documents that are being processed get their status when that ends.
    settled = (DocumentStatus.COMPLETED, DocumentStatus.NEEDS_REVIEW)
    documents = session.scalars(
        select(Document)
        .where(
            Document.id != document_id,
            Document.status.in_(settled),
            Document.id.in_(select(Invoice.document_id).where(_is_any_of(Invoice.id, invoice_ids))),
        )
        .execution_options(populate_existing=True)
    ).all()
    for document in documents:
        needs_review = document_needs_review(session, document)
        status = DocumentStatus.NEEDS_REVIEW if needs_review else DocumentStatus.COMPLETED
        if status == document.status:
            continue
        changed = session.scalar(
            update(Document)
            .where(Document.id == document.id, Document.status.in_(settled))
            .values(status=status)
            .returning(Document.id)
            .execution_options(synchronize_session=False)
        )
        if changed:
            session.add(
                ProcessingEvent(
                    document_id=document.id,
                    event_type="review_status_changed",
                    message="Comparing its invoices with another document changed the status to "
                    f"{status.value}.",
                    details={"status": status.value, "other_document_id": str(document_id)},
                )
            )
