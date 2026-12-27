"""Compares two invoices field by field and reports where they differ."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.extraction.types import HEADER_FIELDS, LINE_FIELDS, MONEY, NAME
from app.models.enums import ComparisonStatus
from app.validation.money import agree, tolerance_for
from app.validation.types import FieldRecord, InvoiceRecord, display
from app.verification.keys import name_key, plain_number
from app.verification.matching import Likeness, compare_names

type _LineItem = dict[str, FieldRecord]

_TO_REVIEW = (ComparisonStatus.MISMATCH, ComparisonStatus.SIMILAR)


@dataclass(frozen=True, slots=True)
class FieldComparison:
    field: str
    document_a_value: str | None
    document_b_value: str | None
    status: ComparisonStatus
    # Amounts only.
    difference: str | None = None

    @property
    def requires_review(self) -> bool:
        return self.status in _TO_REVIEW

    def as_dict(self) -> dict[str, str | bool | None]:
        return {
            "field": self.field,
            "document_a_value": self.document_a_value,
            "document_b_value": self.document_b_value,
            "status": self.status.value,
            "difference": self.difference,
            "requires_review": self.requires_review,
        }


def compare_invoices(
    a: InvoiceRecord, b: InvoiceRecord, amount_tolerance: Decimal
) -> list[FieldComparison]:
    tolerance = tolerance_for(a.text("currency") or b.text("currency"), amount_tolerance)
    comparisons = [
        _compare(name, kind, a.fields[name], b.fields[name], tolerance)
        for name, kind in HEADER_FIELDS.items()
    ]
    comparisons.extend(_compare_line_items(a.line_items, b.line_items, tolerance))
    return comparisons


def _compare(
    name: str, kind: str, a: FieldRecord, b: FieldRecord, tolerance: Decimal
) -> FieldComparison:
    value_a, value_b = display(a.value), display(b.value)
    if a.value is None or b.value is None:
        if a.value is None and b.value is None:
            status = ComparisonStatus.MISSING_IN_BOTH
        elif a.value is None:
            status = ComparisonStatus.MISSING_IN_A
        else:
            status = ComparisonStatus.MISSING_IN_B
        return FieldComparison(name, value_a, value_b, status)
    if a.amount is not None and b.amount is not None:
        # Only money is rounded. A quantity of 1.99 is not 2.
        allowed = tolerance if kind == MONEY else Decimal(0)
        status = _match_if(agree(a.amount, b.amount, allowed))
        return FieldComparison(name, value_a, value_b, status, display(abs(a.amount - b.amount)))
    if kind == NAME:
        likeness = compare_names(value_a, value_b)
        if likeness == Likeness.SIMILAR:
            return FieldComparison(name, value_a, value_b, ComparisonStatus.SIMILAR)
        # Names of only punctuation have no key; then the text itself has to be equal.
        is_same = likeness == Likeness.SAME or value_a == value_b
    elif name == "invoice_number":
        is_same = plain_number(value_a) == plain_number(value_b)
    else:
        is_same = a.value == b.value
    return FieldComparison(name, value_a, value_b, _match_if(is_same))


def _match_if(is_same: bool) -> ComparisonStatus:
    return ComparisonStatus.MATCH if is_same else ComparisonStatus.MISMATCH


def _compare_line_items(
    a: Sequence[_LineItem], b: Sequence[_LineItem], tolerance: Decimal
) -> Iterator[FieldComparison]:
    """One summary, followed by only the values that differ."""
    if not a or not b:
        if a or b:
            status = ComparisonStatus.MISSING_IN_B if a else ComparisonStatus.MISSING_IN_A
        else:
            status = ComparisonStatus.MISSING_IN_BOTH
        yield FieldComparison("line_items", _count(a), _count(b), status)
        return
    pairs, only_a, only_b = _pair_up(a, b)
    problems = []
    for index_a, index_b in pairs:
        for name, kind in LINE_FIELDS.items():
            result = _compare(
                f"line_items[{index_a + 1}].{name}",
                kind,
                a[index_a][name],
                b[index_b][name],
                tolerance,
            )
            # Descriptions are often shortened, so a different wording alone is not a problem.
            if result.requires_review and name != "description":
                problems.append(result)
    problems += [
        FieldComparison(
            f"line_items[{index + 1}]", _describe(a[index]), None, ComparisonStatus.MISMATCH
        )
        for index in only_a
    ]
    problems += [
        FieldComparison(
            f"line_items[{index + 1}]", None, _describe(b[index]), ComparisonStatus.MISMATCH
        )
        for index in only_b
    ]
    yield FieldComparison("line_items", _count(a), _count(b), _match_if(not problems))
    yield from problems


def _pair_up(
    a: Sequence[_LineItem], b: Sequence[_LineItem]
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Pair equal descriptions first, then equal amounts, then what is left in its order."""
    left_a, left_b = list(range(len(a))), list(range(len(b)))
    pairs = []
    for key in (_description_key, _amounts_key):
        waiting: dict[object, list[int]] = {}
        for index in left_b:
            waiting.setdefault(key(b[index]), []).append(index)
        for index in list(left_a):
            found = key(a[index])
            if found is not None and waiting.get(found):
                other = waiting[found].pop(0)
                pairs.append((index, other))
                left_a.remove(index)
                left_b.remove(other)
    if len(left_a) == len(left_b):
        pairs += zip(left_a, left_b, strict=True)
        left_a, left_b = [], []
    return sorted(pairs), left_a, left_b


def _description_key(item: _LineItem) -> object:
    value = item["description"].value
    return name_key(value) if isinstance(value, str) else None


def _amounts_key(item: _LineItem) -> object:
    line_total = item["line_total"].amount
    return None if line_total is None else (item["quantity"].amount, line_total)


def _count(items: Sequence[_LineItem]) -> str | None:
    return f"{len(items)} line item(s)" if items else None


def _describe(item: _LineItem) -> str:
    shown = (display(item[name].value) for name in ("description", "quantity", "line_total"))
    return ", ".join(value for value in shown if value) or "(empty)"
