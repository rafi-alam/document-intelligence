"""Turns a comparison into findings for each of the two invoices."""

from collections.abc import Sequence

from app.models.enums import (
    ComparisonStatus,
    MatchStatus,
    Severity,
    ValidationRule,
    VerificationKind,
)
from app.validation.types import Finding
from app.verification.comparison import FieldComparison


def findings_for(
    *,
    is_a: bool,
    kind: VerificationKind,
    match_status: MatchStatus,
    comparisons: Sequence[FieldComparison],
    other: str,
) -> list[Finding]:
    """other names the second invoice for a person, such as "invoice 2 in bills.pdf"."""
    is_copy = kind != VerificationKind.DOCUMENT_TO_SPREADSHEET
    differing = [
        comparison.field
        for comparison in comparisons
        # "line_items" already stands for every line_items[n] value.
        if comparison.requires_review and not comparison.field.startswith("line_items[")
    ]
    if match_status == MatchStatus.POSSIBLE:
        return [
            Finding(
                ValidationRule.POSSIBLE_DUPLICATE if is_copy else ValidationRule.UNCERTAIN_MATCH,
                Severity.WARNING,
                f"This may be the same invoice as {other}, but not everything agrees.",
                field="invoice_number",
            )
        ]
    if is_copy and not differing:
        return [
            Finding(
                ValidationRule.DUPLICATE_INVOICE,
                Severity.ERROR,
                f"This is the same invoice as {other}.",
                field="invoice_number",
            )
        ]
    if is_copy:
        return [
            Finding(
                ValidationRule.DUPLICATE_INVOICE_NUMBER,
                Severity.ERROR,
                f"The supplier and invoice number are the same as in {other}, but these differ: "
                f"{', '.join(differing)}.",
                field="invoice_number",
            )
        ]
    return [
        _mismatch(comparison, is_a, other)
        for comparison in comparisons
        if comparison.requires_review
    ]


def _mismatch(comparison: FieldComparison, is_a: bool, other: str) -> Finding:
    here, there = comparison.document_a_value, comparison.document_b_value
    if not is_a:
        here, there = there, here
    is_similar = comparison.status == ComparisonStatus.SIMILAR
    return Finding(
        ValidationRule.CROSS_DOCUMENT_MISMATCH,
        Severity.WARNING if is_similar else Severity.ERROR,
        f"{comparison.field} is {here or 'not shown'} here and {there or 'not shown'} in {other}.",
        field=comparison.field,
        # Which of the two is right is not known, so there is no expected value.
        actual=here,
    )
