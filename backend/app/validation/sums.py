"""Checks that the amounts of an invoice add up.

Invoices follow different habits: line totals with or without tax, or a subtotal that already
holds the tax. A sum is accepted when it works out in one of the usual ways. Whatever does not is
reported, never corrected.
"""

import re
from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum

from app.models.enums import Severity, ValidationRule
from app.validation.fields import sources_of
from app.validation.money import agree, printed_precision, rounding_per_amount, tolerance_for
from app.validation.types import Finding, InvoiceRecord, ValidationOptions, display


class CheckResult(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    # The invoice does not show what the check needs. Not the same as passed.
    NOT_CHECKED = "not_checked"


type SumCheck = Callable[[InvoiceRecord, ValidationOptions], tuple[CheckResult, list[Finding]]]

_NOT_CHECKED: tuple[CheckResult, list[Finding]] = (CheckResult.NOT_CHECKED, [])
_PASSED: tuple[CheckResult, list[Finding]] = (CheckResult.PASSED, [])
_PERCENTAGE = re.compile(r"(\d{1,2}(?:[.,]\d{1,3})?)\s*%")


def check_line_totals(
    invoice: InvoiceRecord, options: ValidationOptions
) -> tuple[CheckResult, list[Finding]]:
    """Quantity times unit price is the line total, with or without the tax of the line."""
    tolerance = _tolerance(invoice, options)
    findings = []
    result = CheckResult.NOT_CHECKED
    for position, item in enumerate(invoice.line_items, start=1):
        quantity, price = item["quantity"].amount, item["unit_price"].amount
        line_total, tax = item["line_total"].amount, item["tax"].amount or Decimal(0)
        if quantity is None or price is None or line_total is None:
            continue
        if result == CheckResult.NOT_CHECKED:
            result = CheckResult.PASSED
        product = quantity * price
        gap = min(abs(product - line_total), abs(product + tax - line_total))
        if gap <= tolerance:
            continue
        # A price printed as 0.33 may really be 0.3333, which matters for 1,000 pieces.
        rounding = abs(quantity) * printed_precision(price) + abs(price) * printed_precision(
            quantity
        )
        explained = gap <= tolerance + rounding
        if not explained:
            result = CheckResult.FAILED
        findings.append(
            Finding(
                ValidationRule.LINE_TOTAL_MISMATCH,
                Severity.INFO if explained else Severity.ERROR,
                f"Line item {position}: {display(quantity)} x {display(price)} is "
                f"{display(product)}, not {display(line_total)}."
                + (
                    " Rounding of the printed unit price or quantity can explain this."
                    if explained
                    else ""
                ),
                field="line_total",
                line_item=position,
                expected=display(product),
                actual=display(line_total),
                sources=sources_of([item["line_total"]]),
            )
        )
    return result, findings


def check_subtotal(
    invoice: InvoiceRecord, options: ValidationOptions
) -> tuple[CheckResult, list[Finding]]:
    """The line items add up to the subtotal, or to the total when there is no subtotal."""
    totals = [item["line_total"].amount for item in invoice.line_items]
    known = [amount for amount in totals if amount is not None]
    subtotal, total = invoice.amount("subtotal"), invoice.amount("total")
    if not known or (subtotal is None and total is None):
        return _NOT_CHECKED
    line_sum = sum(known, Decimal(0))
    line_tax = sum((item["tax"].amount or Decimal(0) for item in invoice.line_items), Decimal(0))
    tax = invoice.amount("tax") or Decimal(0)
    # Each line was rounded by itself, so many lines may drift a little.
    tolerance = _tolerance(invoice, options) + len(known) * rounding_per_amount(
        invoice.text("currency")
    )
    if subtotal is not None:
        name, compared = "subtotal", subtotal
        works = agree(line_sum, subtotal, tolerance) or (
            # Line totals that include tax.
            bool(line_tax) and agree(line_sum - line_tax, subtotal, tolerance)
        )
        if not works and tax and total is not None:
            works = agree(line_sum, total, tolerance) and agree(line_sum - tax, subtotal, tolerance)
    else:
        assert total is not None  # noqa: S101  (checked above)
        name, compared = "total", total
        works = any(
            agree(line_sum + extra, total, tolerance) for extra in (Decimal(0), tax, line_tax)
        )
    if works:
        return _PASSED
    if len(known) < len(totals):
        return _NOT_CHECKED
    return CheckResult.FAILED, [
        Finding(
            ValidationRule.SUBTOTAL_MISMATCH,
            Severity.ERROR,
            f"The {len(known)} line item(s) add up to {display(line_sum)}, but the {name} is "
            f"{display(compared)}. A discount, a charge or a missed line item can cause this.",
            field=name,
            expected=display(line_sum),
            actual=display(compared),
            sources=sources_of(
                [invoice.fields[name], *(item["line_total"] for item in invoice.line_items)]
            ),
        )
    ]


def check_tax(
    invoice: InvoiceRecord, options: ValidationOptions
) -> tuple[CheckResult, list[Finding]]:
    """The tax agrees with the tax of the line items and with the rate printed beside it."""
    tax = invoice.amount("tax")
    if tax is None:
        return _NOT_CHECKED
    field = invoice.fields["tax"]
    tolerance = _tolerance(invoice, options)
    result = CheckResult.NOT_CHECKED
    findings = []

    line_taxes = [item["tax"].amount for item in invoice.line_items]
    known = [amount for amount in line_taxes if amount is not None]
    if known and len(known) == len(line_taxes):
        result = CheckResult.PASSED
        line_sum = sum(known, Decimal(0))
        rounding = len(known) * rounding_per_amount(invoice.text("currency"))
        if not agree(line_sum, tax, tolerance + rounding):
            findings.append(
                Finding(
                    ValidationRule.TAX_MISMATCH,
                    Severity.ERROR,
                    f"The tax of the line items adds up to {display(line_sum)}, but the tax is "
                    f"{display(tax)}.",
                    field="tax",
                    expected=display(line_sum),
                    actual=display(tax),
                    sources=sources_of([field, *(item["tax"] for item in invoice.line_items)]),
                )
            )

    subtotal, total = invoice.amount("subtotal"), invoice.amount("total")
    rate = _printed_rate(field.source)
    if rate is not None and (subtotal is not None or total is not None):
        if result == CheckResult.NOT_CHECKED:
            result = CheckResult.PASSED
        expected = []
        if subtotal is not None:
            expected.append(subtotal * rate)
        if total is not None:
            expected.append(total * rate / (1 + rate))
        if not any(agree(amount, tax, tolerance) for amount in expected):
            shown = expected[0].quantize(2 * rounding_per_amount(invoice.text("currency")))
            findings.append(
                Finding(
                    ValidationRule.TAX_MISMATCH,
                    # Only part of the invoice may be taxed, so this is no proof of an error.
                    Severity.WARNING,
                    f"The printed rate of {display((rate * 100).normalize())}% gives a tax of "
                    f"{display(shown)}, but the tax is {display(tax)}.",
                    field="tax",
                    expected=display(shown),
                    actual=display(tax),
                    sources=sources_of([field, invoice.fields["subtotal"]]),
                )
            )
    if subtotal and tax / subtotal > options.max_tax_rate:
        findings.append(
            Finding(
                ValidationRule.TAX_RATE_UNUSUAL,
                Severity.WARNING,
                f"The tax is {tax / subtotal:.0%} of the subtotal, which is unusually high.",
                field="tax",
                actual=display(tax),
                sources=sources_of([field, invoice.fields["subtotal"]]),
            )
        )
    return (CheckResult.FAILED if findings else result), findings


def check_total(
    invoice: InvoiceRecord, options: ValidationOptions
) -> tuple[CheckResult, list[Finding]]:
    """Subtotal and tax make the total."""
    subtotal, tax, total = (invoice.amount(name) for name in ("subtotal", "tax", "total"))
    if subtotal is None or total is None:
        return _NOT_CHECKED
    tolerance = _tolerance(invoice, options)
    expected = subtotal + (tax or Decimal(0))
    if agree(expected, total, tolerance):
        return _PASSED
    severity = Severity.ERROR
    if tax is None:
        severity = Severity.WARNING
        description = (
            f"The total is {display(total)} and the subtotal {display(subtotal)}, "
            "but no tax was found that explains the difference."
        )
    elif agree(subtotal, total, tolerance):
        severity = Severity.WARNING
        description = (
            f"The total equals the subtotal although there is a tax of {display(tax)}. "
            "The tax may already be included."
        )
    else:
        description = (
            f"Subtotal {display(subtotal)} plus tax {display(tax)} is {display(expected)}, "
            f"but the total is {display(total)}. A discount or a charge can cause this."
        )
    return CheckResult.FAILED, [
        Finding(
            ValidationRule.TOTAL_MISMATCH,
            severity,
            description,
            field="total",
            expected=display(expected),
            actual=display(total),
            sources=sources_of(invoice.fields[name] for name in ("subtotal", "tax", "total")),
        )
    ]


SUM_CHECKS: dict[str, SumCheck] = {
    "line_totals": check_line_totals,
    "subtotal": check_subtotal,
    "tax": check_tax,
    "total": check_total,
}


def _tolerance(invoice: InvoiceRecord, options: ValidationOptions) -> Decimal:
    return tolerance_for(invoice.text("currency"), options.amount_tolerance)


def _printed_rate(source: dict[str, object] | None) -> Decimal | None:
    """The rate in a line such as "VAT 15%   187.50"."""
    # A spreadsheet row may hold percentages that have nothing to do with tax.
    if source is None or source.get("sheet_name"):
        return None
    rates = _PERCENTAGE.findall(str(source.get("quote") or ""))
    if len(rates) != 1:
        return None
    return Decimal(rates[0].replace(",", ".")) / 100
