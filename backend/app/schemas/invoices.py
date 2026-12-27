"""Response shapes for extracted invoices. Amounts are strings, so that no digit is lost."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, Field

from app.models import Document, Invoice, LineItem
from app.models.enums import DocumentStatus, FieldState, ValidationStatus


class SourceOut(BaseModel):
    page_number: int
    quote: str = Field(description="The line of the document that holds the value")
    ocr_confidence: float | None = Field(
        description="0 to 1, how sure OCR was of the page. Null when no OCR was needed"
    )
    sheet_name: str | None
    cell: str | None


class FieldCorrectionOut[Value](BaseModel):
    """The value of the field is the corrected one. This is what it replaced."""

    extracted_value: Value | None
    extracted_state: FieldState
    reason: str | None
    corrected_by: str | None
    corrected_at: datetime


class FieldOut[Value](BaseModel):
    value: Value | None
    state: FieldState
    text: str | None = Field(description="As printed, or as the model gave it")
    reason: str | None = Field(description="Why the field needs a check")
    source: SourceOut | None
    correction: FieldCorrectionOut[Value] | None


def _field(invoice: Invoice, name: str, item: LineItem | None = None) -> dict[str, Any]:
    row = item or invoice
    details = row.field_details[name]
    correction = invoice.correction_of(name, item)
    if correction is None:
        return {"value": getattr(row, name), **details, "correction": None}
    return {
        **details,
        "value": invoice.current_value(name, item),
        "state": FieldState.CORRECTED,
        "correction": {
            "extracted_value": getattr(row, name),
            "extracted_state": details["state"],
            "reason": correction.reason,
            "corrected_by": correction.username,
            "corrected_at": correction.created_at,
        },
    }


class LineItemOut(BaseModel):
    position: int
    description: FieldOut[str]
    quantity: FieldOut[Decimal]
    unit_price: FieldOut[Decimal]
    tax: FieldOut[Decimal]
    line_total: FieldOut[Decimal]

    @classmethod
    def from_row(cls, invoice: Invoice, row: LineItem) -> Self:
        fields = {name: _field(invoice, name, row) for name in row.field_details}
        return cls.model_validate({"position": row.position, **fields})


class InvoiceOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    position: int
    requires_review: bool
    validation_status: ValidationStatus | None = Field(
        description="Outcome of the checks. Null while they have not run. See /validations"
    )
    invoice_number: FieldOut[str]
    invoice_date: FieldOut[date]
    supplier_name: FieldOut[str]
    customer_name: FieldOut[str]
    currency: FieldOut[str]
    subtotal: FieldOut[Decimal]
    tax: FieldOut[Decimal]
    total: FieldOut[Decimal]
    line_items: list[LineItemOut]

    @classmethod
    def from_row(cls, row: Invoice, document: Document) -> Self:
        # While the document is processed, the last outcome is about to be replaced.
        is_busy = document.status in (DocumentStatus.QUEUED, DocumentStatus.PROCESSING)
        status = row.validation.status if row.validation and not is_busy else None
        needs_review = row.requires_review if status is None else status != ValidationStatus.VALID
        return cls.model_validate(
            {
                "id": row.id,
                "document_id": row.document_id,
                "filename": document.original_filename,
                "position": row.position,
                "requires_review": needs_review,
                "validation_status": status,
                **{name: _field(row, name) for name in row.field_details},
                "line_items": [LineItemOut.from_row(row, item) for item in row.line_items],
            }
        )
