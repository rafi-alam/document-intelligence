"""Decides whether two invoices are the same one.

Only what the invoices say counts. The name of a file is never looked at. Where the evidence is
incomplete the answer is "possible", and a person decides.
"""

from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum

from app.models.enums import MatchStatus
from app.validation.types import InvoiceRecord
from app.verification.keys import name_key, number_key, plain_number

_SIMILAR_NAMES = 0.85
# "417" at the end of INV-20417 proves little; "20417" is worth a look.
SHORTEST_SHARED_ENDING = 4


class Likeness(StrEnum):
    SAME = "same"
    SIMILAR = "similar"
    DIFFERENT = "different"
    UNKNOWN = "unknown"  # At least one side does not show it.


@dataclass(frozen=True)
class Match:
    status: MatchStatus
    # How each criterion compared, such as {"invoice_number": "same", "total": "different"}.
    criteria: dict[str, Likeness]


def match_invoices(first: InvoiceRecord, second: InvoiceRecord) -> Match | None:
    """None when these are different invoices."""
    number = compare_numbers(first.text("invoice_number"), second.text("invoice_number"))
    supplier = compare_names(first.text("supplier_name"), second.text("supplier_name"))
    date = _compare_values(first, second, "invoice_date")
    total = _compare_values(first, second, "total")
    status = _decide(number, supplier, date, total)
    if status is None:
        return None
    return Match(
        status,
        {"invoice_number": number, "supplier_name": supplier, "invoice_date": date, "total": total},
    )


def _decide(
    number: Likeness, supplier: Likeness, date: Likeness, total: Likeness
) -> MatchStatus | None:
    same = Likeness.SAME
    if number == Likeness.DIFFERENT:
        return None
    if number == same:
        if supplier == same:
            return MatchStatus.MATCHED
        if supplier == Likeness.SIMILAR:
            return MatchStatus.MATCHED if same in (date, total) else MatchStatus.POSSIBLE
        # Different suppliers may well use the same number.
        if date == total == same:
            return MatchStatus.POSSIBLE
        if supplier == Likeness.UNKNOWN and Likeness.DIFFERENT not in (date, total):
            return MatchStatus.POSSIBLE
        return None
    # The number is missing on one side or only looks alike, so everything else has to agree.
    if supplier in (same, Likeness.SIMILAR) and date == total == same:
        return MatchStatus.POSSIBLE
    return None


def compare_numbers(first: str | None, second: str | None) -> Likeness:
    plain_first, plain_second = plain_number(first), plain_number(second)
    key_first, key_second = number_key(first), number_key(second)
    if key_first is None or key_second is None:
        return Likeness.UNKNOWN
    if plain_first == plain_second:
        return Likeness.SAME
    if key_first == key_second:
        return Likeness.SIMILAR
    shorter, longer = sorted((key_first, key_second), key=len)
    if len(shorter) >= SHORTEST_SHARED_ENDING and longer.endswith(shorter):
        return Likeness.SIMILAR  # A list may leave out the prefix: 20417 for INV-20417.
    return Likeness.DIFFERENT


def compare_names(first: str | None, second: str | None) -> Likeness:
    key_first, key_second = name_key(first), name_key(second)
    if key_first is None or key_second is None:
        return Likeness.UNKNOWN
    if key_first == key_second:
        return Likeness.SAME
    words_first, words_second = set(key_first.split()), set(key_second.split())
    if words_first <= words_second or words_second <= words_first:
        return Likeness.SIMILAR
    ratio = SequenceMatcher(None, key_first, key_second).ratio()
    return Likeness.SIMILAR if ratio >= _SIMILAR_NAMES else Likeness.DIFFERENT


def _compare_values(first: InvoiceRecord, second: InvoiceRecord, name: str) -> Likeness:
    value_first, value_second = first.fields[name].value, second.fields[name].value
    if value_first is None or value_second is None:
        return Likeness.UNKNOWN
    return Likeness.SAME if value_first == value_second else Likeness.DIFFERENT
