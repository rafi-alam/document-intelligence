"""Builds invoice records for the checks, without a document or a language model."""

from datetime import date
from decimal import Decimal
from typing import Any

from app.extraction.types import DATE, HEADER_FIELDS, LINE_FIELDS, MONEY, QUANTITY
from app.models.enums import FieldState
from app.validation.types import FieldRecord, InvoiceRecord, ValidationOptions

VALIDATION_OPTIONS = ValidationOptions(
    required_fields=("invoice_number", "invoice_date", "supplier_name", "currency", "total"),
    amount_tolerance=Decimal("0.01"),
    max_tax_rate=Decimal("0.5"),
)


def field(value: Any, kind: str = "", **details: Any) -> FieldRecord:
    """Give a FieldRecord to set the state yourself, or text for a value that was found."""
    if isinstance(value, FieldRecord):
        return value
    if value is None:
        return FieldRecord()
    text = str(value)
    if kind in (MONEY, QUANTITY):
        value = Decimal(text)
    elif kind == DATE:
        value = date.fromisoformat(text)
    source = {"page_number": 1, "quote": text, "sheet_name": None, "cell": None}
    return FieldRecord(value, FieldState.FOUND, text, None, source | details)


def line(**values: Any) -> dict[str, FieldRecord]:
    return {name: field(values.get(name), kind) for name, kind in LINE_FIELDS.items()}


def record(*line_items: dict[str, FieldRecord], **changes: Any) -> InvoiceRecord:
    """A correct invoice, apart from the changes. None leaves a field out."""
    values = {
        "invoice_number": "INV-20417",
        "invoice_date": "2026-11-03",
        "supplier_name": "Northwind Supplies Ltd",
        "customer_name": "Harbor Coffee",
        "currency": "USD",
        "subtotal": "1250.00",
        "tax": "187.50",
        "total": "1437.50",
        **changes,
    }
    return InvoiceRecord(
        {name: field(values[name], kind) for name, kind in HEADER_FIELDS.items()},
        list(line_items),
    )
