"""Checks on single values: missing, unconfirmed, or not plausible."""

import re
from collections.abc import Iterable, Iterator
from datetime import date, timedelta

from app.extraction.types import HEADER_FIELDS, LINE_FIELDS, MONEY
from app.extraction.values import UnclearValueError, parse_currency
from app.models.enums import FieldState, Severity, ValidationRule
from app.validation.types import FieldRecord, Finding, InvoiceRecord, display

_MAX_SOURCES = 20
_AMOUNTS = ("subtotal", "tax", "total")
_NOT_CONFIRMED = (FieldState.UNCERTAIN, FieldState.UNREADABLE)
_CONFLICTING_CURRENCIES = ("several_currencies", "different_values_in_parts", "rows_disagree")


def label(name: str) -> str:
    return name.replace("_", " ")


def sources_of(fields: Iterable[FieldRecord]) -> list[dict[str, object]]:
    return [field.source for field in fields if field.source][:_MAX_SOURCES]


def check_presence(invoice: InvoiceRecord, required: Iterable[str]) -> Iterator[Finding]:
    required = set(required)
    for name, field in invoice.fields.items():
        if field.state in _NOT_CONFIRMED:
            if name == "currency" and field.reason in _CONFLICTING_CURRENCIES:
                continue  # check_currency reports it.
            yield Finding(
                ValidationRule.UNCONFIRMED_FIELD,
                Severity.WARNING,
                f"The {label(name)} could not be read with certainty ({field.reason}).",
                field=name,
                actual=display(field.value) or field.text,
                sources=sources_of([field]),
            )
        elif field.value is None and name in required:
            yield Finding(
                ValidationRule.MISSING_FIELD,
                Severity.ERROR,
                f"The document does not show the {label(name)}.",
                field=name,
            )
    doubtful = [
        (position, field)
        for position, item in enumerate(invoice.line_items, start=1)
        for field in item.values()
        if field.state in _NOT_CONFIRMED
    ]
    if doubtful:
        # One finding for all of them. A poor scan would otherwise give hundreds.
        lines = sorted({position for position, _ in doubtful})
        shown = ", ".join(map(str, lines[:10])) + (", ..." if len(lines) > 10 else "")
        yield Finding(
            ValidationRule.UNCONFIRMED_FIELD,
            Severity.WARNING,
            f"{len(doubtful)} value(s) in line item(s) {shown} could not be read with certainty.",
            field="line_items",
            sources=sources_of(field for _, field in doubtful),
        )


def check_plausibility(invoice: InvoiceRecord, today: date) -> Iterator[Finding]:
    amounts = {name: value for name in _AMOUNTS if (value := invoice.amount(name))}
    if len({value > 0 for value in amounts.values()}) > 1:
        yield Finding(
            ValidationRule.MIXED_SIGNS,
            Severity.ERROR,
            "Some of subtotal, tax and total are negative and others are not.",
            field="total",
            actual=", ".join(f"{name} {display(value)}" for name, value in amounts.items()),
            sources=sources_of(invoice.fields[name] for name in amounts),
        )
    if invoice.amount("total") == 0:
        yield Finding(
            ValidationRule.ZERO_TOTAL,
            Severity.WARNING,
            "The total is zero.",
            field="total",
            actual=display(invoice.amount("total")),
            sources=sources_of([invoice.fields["total"]]),
        )
    issued = invoice.fields["invoice_date"]
    # One day of room, because it may already be tomorrow where the supplier is.
    if isinstance(issued.value, date) and issued.value > today + timedelta(days=1):
        yield Finding(
            ValidationRule.FUTURE_DATE,
            Severity.WARNING,
            "The invoice date lies in the future.",
            field="invoice_date",
            actual=display(issued.value),
            sources=sources_of([issued]),
        )


def check_currency(invoice: InvoiceRecord) -> Iterator[Finding]:
    """Compare the currency of the invoice with the ones printed next to its amounts."""
    currency = invoice.fields["currency"]
    if currency.state in _NOT_CONFIRMED and currency.reason in _CONFLICTING_CURRENCIES:
        yield Finding(
            ValidationRule.CURRENCY_MISMATCH,
            Severity.ERROR,
            "The document shows more than one currency for this invoice.",
            field="currency",
            actual=display(currency.value) or currency.text,
            sources=sources_of([currency]),
        )
        return
    if currency.value is None:
        return
    amounts = [invoice.fields[name] for name, kind in HEADER_FIELDS.items() if kind == MONEY]
    amounts += [
        item[name]
        for item in invoice.line_items
        for name, kind in LINE_FIELDS.items()
        if kind == MONEY
    ]
    others: dict[str, list[FieldRecord]] = {}
    for amount in amounts:
        code = _printed_currency(amount.text)
        if code and code != currency.value:
            others.setdefault(code, []).append(amount)
    for code, fields in others.items():
        yield Finding(
            ValidationRule.CURRENCY_MISMATCH,
            Severity.ERROR,
            f"The currency is {currency.value}, but {len(fields)} amount(s) are printed in {code}.",
            field="currency",
            actual=display(currency.value),
            sources=sources_of([currency, *fields]),
        )


def _printed_currency(text: str | None) -> str | None:
    mark = re.sub(r"[\d\s.,'’()+\-−–/=]", "", text or "")
    if not mark:
        return None
    try:
        return parse_currency(mark)
    except UnclearValueError:
        return None  # Such as "$", which many currencies use.
