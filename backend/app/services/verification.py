"""Finds the same invoice in other documents and stores how the two compare."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from itertools import batched
from typing import Any

from sqlalchemy import and_, delete, exists, func, insert, or_, select, true
from sqlalchemy.orm import Session, aliased, selectinload

from app.models import (
    Document,
    Extraction,
    Invoice,
    InvoiceValidation,
    ValidationFinding,
    Verification,
)
from app.models.enums import FileType, VerificationKind
from app.services.validation_records import finding_rows, to_record
from app.verification.comparison import compare_invoices
from app.verification.findings import findings_for
from app.verification.matching import SHORTEST_SHARED_ENDING, match_invoices

# Any number, but the same everywhere this lock is used.
_LOCK_ID = 7_305_001
# Enough for real copies. It stops a column of equal values from pairing every row with every row.
_MAX_CANDIDATES_PER_INVOICE = 20
_PAIRS_PER_BATCH = 200


@dataclass(frozen=True)
class ComparisonSummary:
    match_count: int
    # Invoices in this and other documents whose findings changed.
    affected_invoice_ids: set[uuid.UUID]


@dataclass(frozen=True)
class _Origin:
    """Where an invoice comes from, for ordering a pair and for naming it to a person."""

    document_id: uuid.UUID
    filename: str
    is_spreadsheet: bool
    order: tuple[Any, ...]


def lock_comparisons(session: Session) -> None:
    """Wait until no other job compares documents. Released when the transaction ends."""
    session.execute(select(func.pg_advisory_xact_lock(_LOCK_ID)))


class VerificationService:
    def __init__(self, amount_tolerance: Decimal) -> None:
        self._amount_tolerance = amount_tolerance

    def compare_with_others(self, session: Session, document_id: uuid.UUID) -> ComparisonSummary:
        """Replace every comparison of this document. Needs lock_comparisons."""
        affected = _remove_comparisons(session, document_id)
        match_count = 0
        for pairs in batched(
            _find_candidates(session, document_id), _PAIRS_PER_BATCH, strict=False
        ):
            matched = self._compare(session, pairs)
            match_count += len(matched)
            for pair in matched:
                affected.update(pair)
        return ComparisonSummary(match_count, affected)

    def _compare(
        self, session: Session, pairs: Iterable[tuple[uuid.UUID, uuid.UUID]]
    ) -> list[tuple[uuid.UUID, uuid.UUID]]:
        pairs = list(pairs)
        invoices, origins = _load(session, {invoice_id for pair in pairs for invoice_id in pair})
        records = {invoice_id: to_record(invoice) for invoice_id, invoice in invoices.items()}
        verifications: list[dict[str, Any]] = []
        findings: list[dict[str, Any]] = []
        for pair in pairs:
            id_a, id_b = sorted(pair, key=lambda invoice_id: origins[invoice_id].order)
            match = match_invoices(records[id_a], records[id_b])
            if match is None:
                continue
            kind = _kind(origins[id_a], origins[id_b])
            comparisons = compare_invoices(records[id_a], records[id_b], self._amount_tolerance)
            verification_id = uuid.uuid4()
            found_a, found_b = (
                findings_for(
                    is_a=is_a,
                    kind=kind,
                    match_status=match.status,
                    comparisons=comparisons,
                    other=f"invoice {invoices[other].position} in {origins[other].filename}",
                )
                for is_a, other in ((True, id_b), (False, id_a))
            )
            verifications.append(
                {
                    "id": verification_id,
                    "kind": kind,
                    "invoice_a_id": id_a,
                    "invoice_b_id": id_b,
                    "match_status": match.status,
                    "match_criteria": match.criteria,
                    "comparisons": [comparison.as_dict() for comparison in comparisons],
                    "requires_review": any(f.requires_review for f in (*found_a, *found_b)),
                }
            )
            findings.extend(finding_rows(id_a, found_a, verification_id))
            findings.extend(finding_rows(id_b, found_b, verification_id))
        if verifications:
            session.execute(insert(Verification), verifications)
        if findings:
            session.execute(insert(ValidationFinding), findings)
        return [(row["invoice_a_id"], row["invoice_b_id"]) for row in verifications]


def _remove_comparisons(session: Session, document_id: uuid.UUID) -> set[uuid.UUID]:
    """Also those of earlier extractions. Returns the invoices that lose findings by it."""
    in_document = select(Invoice.id).where(Invoice.document_id == document_id)
    removed = session.execute(
        delete(Verification)
        .where(
            or_(
                Verification.invoice_a_id.in_(in_document),
                Verification.invoice_b_id.in_(in_document),
            )
        )
        .returning(Verification.invoice_a_id, Verification.invoice_b_id)
        .execution_options(synchronize_session=False)
    )
    return {invoice_id for pair in removed for invoice_id in pair}


def _find_candidates(session: Session, document_id: uuid.UUID) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Pairs that are worth a closer look, each pair once. The database does this quickly."""
    invoice, own = aliased(Invoice), aliased(InvoiceValidation)
    other_invoice, other = aliased(Invoice), aliased(InvoiceValidation)
    is_current = exists().where(Extraction.id == other_invoice.extraction_id, Extraction.is_current)
    own_invoices = (
        select(invoice.id)
        .join(own, own.invoice_id == invoice.id)
        .join(Extraction, Extraction.id == invoice.extraction_id)
        .where(Extraction.document_id == document_id, Extraction.is_current)
    )
    others = (
        select(other_invoice.id)
        .join(other, other.invoice_id == other_invoice.id)
        .where(other_invoice.id != invoice.id, is_current)
        .limit(_MAX_CANDIDATES_PER_INVOICE)
    )
    same_number = (
        others.where(other.number_key == own.number_key)
        # Many suppliers use a number such as 1001. The likely ones come first.
        .order_by((other.supplier_key == own.supplier_key).desc().nulls_last(), other_invoice.id)
        .lateral()
    )
    # The number is missing on one side, or is longer on one side: 20417 and INV-20417.
    length = func.least(func.length(own.number_key), func.length(other.number_key))
    same_date_and_total = (
        others.where(
            other_invoice.invoice_date == invoice.invoice_date,
            other_invoice.total == invoice.total,
            or_(
                own.number_key.is_(None),
                other.number_key.is_(None),
                and_(
                    own.number_key != other.number_key,
                    length >= SHORTEST_SHARED_ENDING,
                    func.right(own.number_key, length) == func.right(other.number_key, length),
                ),
            ),
        )
        .order_by((other.supplier_key == own.supplier_key).desc().nulls_last(), other_invoice.id)
        .lateral()
    )
    pairs: dict[tuple[uuid.UUID, ...], None] = {}
    for candidates in (same_number, same_date_and_total):
        query = own_invoices.add_columns(candidates.c.id).join(candidates, true())
        for first, second in session.execute(query.order_by(invoice.position)):
            pairs[tuple(sorted((first, second)))] = None
    return [(first, second) for first, second in pairs]


def _load(
    session: Session, invoice_ids: set[uuid.UUID]
) -> tuple[dict[uuid.UUID, Invoice], dict[uuid.UUID, _Origin]]:
    invoices: dict[uuid.UUID, Invoice] = {}
    origins: dict[uuid.UUID, _Origin] = {}
    rows = session.execute(
        select(Invoice, Document.original_filename, Document.file_type, Document.created_at)
        .join(Document, Document.id == Invoice.document_id)
        .where(Invoice.id.in_(invoice_ids))
        .options(selectinload(Invoice.line_items))
    )
    for invoice, filename, file_type, created_at in rows:
        session.expunge(invoice)
        is_spreadsheet = file_type in (FileType.SPREADSHEET, FileType.CSV)
        invoices[invoice.id] = invoice
        origins[invoice.id] = _Origin(
            document_id=invoice.document_id,
            filename=filename,
            is_spreadsheet=is_spreadsheet,
            # A is the PDF when the other one is a spreadsheet, and otherwise the older one.
            order=(is_spreadsheet, created_at, invoice.document_id, invoice.position),
        )
    return invoices, origins


def _kind(a: _Origin, b: _Origin) -> VerificationKind:
    if a.is_spreadsheet and b.is_spreadsheet:
        return VerificationKind.SPREADSHEET_TO_SPREADSHEET
    if a.is_spreadsheet or b.is_spreadsheet:
        return VerificationKind.DOCUMENT_TO_SPREADSHEET
    return VerificationKind.DOCUMENT_TO_DOCUMENT
