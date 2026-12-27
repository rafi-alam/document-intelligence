"""Shapes shared by the extraction steps. Nothing here knows about the database or the network."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from pydantic import BaseModel

from app.models.enums import FieldState

type CellValue = str | int | float | bool | None
type FieldValue = str | Decimal | date | None

IDENTIFIER = "identifier"
NAME = "name"
DATE = "date"
MONEY = "money"
QUANTITY = "quantity"
CURRENCY = "currency"

HEADER_FIELDS = {
    "invoice_number": IDENTIFIER,
    "invoice_date": DATE,
    "supplier_name": NAME,
    "customer_name": NAME,
    "currency": CURRENCY,
    "subtotal": MONEY,
    "tax": MONEY,
    "total": MONEY,
}
LINE_FIELDS = {
    "description": NAME,
    "quantity": QUANTITY,
    "unit_price": MONEY,
    "tax": MONEY,
    "line_total": MONEY,
}
# An invoice without one of these goes to a person. A receipt often has no customer or tax.
_EXPECTED_FIELDS = ("invoice_number", "invoice_date", "supplier_name", "currency", "total")


@dataclass(frozen=True)
class SourcePage:
    page_number: int
    content: str
    # True when the reader was unsure of this page.
    is_doubtful: bool = False
    ocr_confidence: float | None = None
    sheet_name: str | None = None
    # Spreadsheets only: [{"row": 5, "cells": {"A": "INV-1"}}].
    table_rows: list[dict[str, Any]] | None = None


@dataclass(frozen=True, slots=True)
class Source:
    """Where a value was found."""

    page_number: int
    quote: str
    ocr_confidence: float | None = None
    sheet_name: str | None = None
    cell: str | None = None


@dataclass(frozen=True, slots=True)
class ExtractedField:
    value: FieldValue
    state: FieldState
    # The value as printed in the document, or as the model gave it when it was not found there.
    text: str | None = None
    # Why the field is not simply "found" or "missing".
    reason: str | None = None
    source: Source | None = None

    def details(self) -> dict[str, Any]:
        """Everything but the value, for storage next to it."""
        source = self.source
        return {
            "state": self.state.value,
            "text": self.text,
            "reason": self.reason,
            "source": source
            and {
                "page_number": source.page_number,
                "quote": source.quote,
                "ocr_confidence": source.ocr_confidence,
                "sheet_name": source.sheet_name,
                "cell": source.cell,
            },
        }


MISSING = ExtractedField(value=None, state=FieldState.MISSING)


@dataclass
class ExtractedInvoice:
    fields: dict[str, ExtractedField]
    line_items: list[dict[str, ExtractedField]] = field(default_factory=list)

    @property
    def requires_review(self) -> bool:
        if any(self.fields[name].state != FieldState.FOUND for name in _EXPECTED_FIELDS):
            return True
        every_field = [*self.fields.values()]
        for item in self.line_items:
            every_field.extend(item.values())
        return any(f.state in (FieldState.UNCERTAIN, FieldState.UNREADABLE) for f in every_field)


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str


class Ask(Protocol):
    """Puts a prompt to the model and returns its answer, already checked against the shape."""

    def __call__[Answer: BaseModel](self, prompt: Prompt, answer: type[Answer]) -> Answer: ...
