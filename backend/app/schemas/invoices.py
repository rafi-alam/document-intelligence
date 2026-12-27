"""Response shapes for extracted invoices. Amounts are strings, so that no digit is lost."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, Field

from app.models import Invoice, LineItem
from app.models.enums import FieldState, ValidationStatus


class SourceOut(BaseModel):
    page_number: int
    quote: str = Field(description="The line of the document that holds the value")
    ocr_confidence: float | None = Field(
        description="0 to 1, how sure OCR was of the page. Null when no OCR was needed"
    )
    sheet_name: str | None
    cell: str | None


class FieldOut[Value](BaseModel):
    value: Value | None
    state: FieldState
    text: str | None = Field(description="As printed, or as the model gave it")
    reason: str | None = Field(description="Why the field needs a check")
    source: SourceOut | None


def _field(row: Invoice | LineItem, name: str) -> dict[str, Any]:
    return {"value": getattr(row, name), **row.field_details[name]}


class LineItemOut(BaseModel):
    position: int
    description: FieldOut[str]
    quantity: FieldOut[Decimal]
    unit_price: FieldOut[Decimal]
    tax: FieldOut[Decimal]
    line_total: FieldOut[Decimal]

    @classmethod
    def from_row(cls, row: LineItem) -> Self:
        return cls.model_validate(
            {"position": row.position, **{name: _field(row, name) for name in row.field_details}}
        )


class InvoiceOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    position: int
    requires_review: bool
    validation_status: ValidationStatus | None = Field(
        description="Outcome of the checks. Null until they have run. See /validations"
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
    def from_row(cls, row: Invoice) -> Self:
        status = row.validation.status if row.validation else None
        needs_review = row.requires_review if status is None else status != ValidationStatus.VALID
        return cls.model_validate(
            {
                "id": row.id,
                "document_id": row.document_id,
                "position": row.position,
                "requires_review": needs_review,
                "validation_status": status,
                **{name: _field(row, name) for name in row.field_details},
                "line_items": [LineItemOut.from_row(item) for item in row.line_items],
            }
        )
