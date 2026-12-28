"""Request and response shapes for manual corrections."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.extraction.values import CURRENCY_CODES
from app.models import Correction
from app.models.enums import DocumentStatus
from app.processing.text import clean_text
from app.schemas.invoices import InvoiceOut
from app.services.corrections import Change


def _clean(value: object) -> object:
    return clean_text(value).strip() if isinstance(value, str) else value


def _known_currency(value: str) -> str:
    if value.upper() not in CURRENCY_CODES:
        raise ValueError("use a currency code such as USD, EUR or BDT")
    return value.upper()


# Null, and not an empty text, says that there is no value.
_Number = Annotated[str, BeforeValidator(_clean), Field(min_length=1, max_length=128)]
_Name = Annotated[str, BeforeValidator(_clean), Field(min_length=1, max_length=2000)]
_Currency = Annotated[str, BeforeValidator(_clean), AfterValidator(_known_currency)]
_Amount = Annotated[Decimal, Field(max_digits=24, decimal_places=8, allow_inf_nan=False)]
_Day = Annotated[date, Field(ge=date(1970, 1, 1), le=date(2100, 12, 31))]


class _Changes(BaseModel):
    """Only the fields that are given change. Null means that the document does not show it."""

    model_config = ConfigDict(extra="forbid")

    def as_changes(self, line_item: int | None = None) -> list[Change]:
        return [
            Change(name, getattr(self, name), line_item)
            for name in type(self).model_fields
            if name in self.model_fields_set and name != "position"
        ]


class InvoiceChanges(_Changes):
    invoice_number: _Number | None = None
    invoice_date: _Day | None = None
    supplier_name: _Name | None = None
    customer_name: _Name | None = None
    currency: _Currency | None = None
    subtotal: _Amount | None = None
    tax: _Amount | None = None
    total: _Amount | None = None


class LineItemChanges(_Changes):
    position: int = Field(ge=1, description="Which line item, as shown with the invoice")
    description: _Name | None = None
    quantity: _Amount | None = None
    unit_price: _Amount | None = None
    tax: _Amount | None = None
    line_total: _Amount | None = None


class CorrectionIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"fields": {"total": "1437.50"}, "reason": "The scan was misread."}]
        },
    )

    fields: InvoiceChanges = InvoiceChanges()
    line_items: list[LineItemChanges] = Field(default=[], max_length=1000)
    reason: Annotated[str, BeforeValidator(_clean), Field(max_length=1000)] | None = None

    @model_validator(mode="after")
    def _check_changes(self) -> Self:
        positions = [item.position for item in self.line_items]
        if len(positions) != len(set(positions)):
            raise ValueError("name each line item only once")
        if not self.changes():
            raise ValueError("give at least one field to correct")
        return self

    def changes(self) -> list[Change]:
        changes = self.fields.as_changes()
        for item in self.line_items:
            changes.extend(item.as_changes(item.position))
        return changes


class CorrectionResult(BaseModel):
    document_status: DocumentStatus = Field(
        description="queued: the invoice is being checked again with the new values"
    )
    invoice: InvoiceOut


class CorrectionOut(BaseModel):
    id: uuid.UUID
    field: str
    line_item: int | None = Field(description="Position of the line item, if it is about one")
    previous_value: str | None
    corrected_value: str | None
    reason: str | None
    corrected_by: str | None
    corrected_at: datetime
    is_current: bool = Field(description="False once a later correction replaced it")

    @classmethod
    def from_row(cls, row: Correction, line_item: int | None) -> Self:
        return cls(
            id=row.id,
            field=row.field,
            line_item=line_item,
            previous_value=row.previous_value,
            corrected_value=row.corrected_value,
            reason=row.reason,
            corrected_by=row.username,
            corrected_at=row.created_at,
            is_current=row.is_current,
        )


class DocumentCorrectionOut(CorrectionOut):
    invoice_position: int = Field(description="Order of the invoice in its document")

    @classmethod
    def from_document_row(
        cls, row: Correction, line_item: int | None, invoice_position: int
    ) -> Self:
        correction = CorrectionOut.from_row(row, line_item)
        return cls(**correction.model_dump(), invoice_position=invoice_position)
