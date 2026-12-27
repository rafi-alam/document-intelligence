"""Shapes shared by validation and verification. Nothing here knows about the database."""

import dataclasses
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.extraction.types import FieldValue
from app.models.enums import FieldState, Severity, ValidationRule


@dataclass(frozen=True, slots=True)
class FieldRecord:
    """One extracted or corrected field. The checks read it and never change it."""

    value: FieldValue = None
    state: FieldState = FieldState.MISSING
    text: str | None = None
    reason: str | None = None
    source: dict[str, Any] | None = None

    @property
    def amount(self) -> Decimal | None:
        return self.value if isinstance(self.value, Decimal) else None


@dataclass(frozen=True, slots=True)
class InvoiceRecord:
    fields: dict[str, FieldRecord]
    line_items: list[dict[str, FieldRecord]] = dataclasses.field(default_factory=list)

    def amount(self, name: str) -> Decimal | None:
        return self.fields[name].amount

    def text(self, name: str) -> str | None:
        value = self.fields[name].value
        return value if isinstance(value, str) else None


@dataclass(frozen=True, slots=True)
class Finding:
    """One problem. It says what is wrong and never which value is right."""

    rule: ValidationRule
    severity: Severity
    description: str
    field: str | None = None
    # Position of the line item, when the problem is in one.
    line_item: int | None = None
    expected: str | None = None
    actual: str | None = None
    sources: list[dict[str, Any]] = dataclasses.field(default_factory=list)

    @property
    def requires_review(self) -> bool:
        return self.severity != Severity.INFO


@dataclass(frozen=True)
class ValidationOptions:
    # Fields that every invoice must have.
    required_fields: tuple[str, ...]
    # Largest difference that still counts as rounding, for a currency with two decimals.
    amount_tolerance: Decimal
    # Tax above this share of the subtotal is questioned. 0.5 means 50%.
    max_tax_rate: Decimal


def display(value: FieldValue) -> str | None:
    """A value as the API shows it. Amounts are never written like 1E+3."""
    if value is None:
        return None
    return format(value, "f") if isinstance(value, Decimal) else str(value)
