"""Translates between stored rows and the plain records that the checks work on."""

import uuid
from collections.abc import Iterator, Sequence
from typing import Any

from app.extraction.types import HEADER_FIELDS, LINE_FIELDS
from app.models import Invoice, LineItem
from app.models.enums import FieldState
from app.validation.types import FieldRecord, Finding, InvoiceRecord


def to_record(invoice: Invoice) -> InvoiceRecord:
    return InvoiceRecord(
        fields={name: _field(invoice, name) for name in HEADER_FIELDS},
        line_items=[
            {name: _field(item, name) for name in LINE_FIELDS} for item in invoice.line_items
        ],
    )


def _field(row: Invoice | LineItem, name: str) -> FieldRecord:
    details = row.field_details[name]
    return FieldRecord(
        value=getattr(row, name),
        state=FieldState(details["state"]),
        text=details["text"],
        reason=details["reason"],
        source=details["source"],
    )


def finding_rows(
    invoice_id: uuid.UUID,
    findings: Sequence[Finding],
    verification_id: uuid.UUID | None = None,
) -> Iterator[dict[str, Any]]:
    for position, finding in enumerate(findings, start=1):
        yield {
            "invoice_id": invoice_id,
            "verification_id": verification_id,
            "position": position,
            "rule": finding.rule,
            "severity": finding.severity,
            "field": finding.field,
            "line_item": finding.line_item,
            "description": finding.description,
            "expected_value": finding.expected,
            "actual_value": finding.actual,
            "source_references": finding.sources,
            "requires_review": finding.requires_review,
        }
