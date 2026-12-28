"""Compares what the system stored with the labels. Pure functions, without a database."""

import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from app.extraction.types import (
    CURRENCY,
    DATE,
    HEADER_FIELDS,
    IDENTIFIER,
    LINE_FIELDS,
    MONEY,
    NAME,
    QUANTITY,
)
from evaluation.labels import Dataset, LabelledDocument, LabelledInvoice, LabelledPair

# Doubts about reading, not problems of the invoice itself.
_READING_DOUBTS = {"unconfirmed_field"}


@dataclass(frozen=True)
class ReadValue:
    value: str | None
    # As stored: found, missing, unreadable or uncertain.
    state: str


@dataclass(frozen=True)
class ReadInvoice:
    """An invoice as the system stored it."""

    fields: dict[str, ReadValue]
    line_items: list[dict[str, ReadValue]]
    status: str
    # Rules of the findings that need a look.
    rules: set[str]


@dataclass(frozen=True)
class ReadPair:
    first: tuple[str, int]
    second: tuple[str, int]
    status: str
    differences: tuple[str, ...]


@dataclass(frozen=True)
class ReadDocument:
    file: str
    # completed, needs_review, failed, or rejected at the upload
    status: str
    error: str | None = None
    invoices: list[ReadInvoice] = field(default_factory=list)
    page_count: int | None = None
    requests: int = 0
    # Time for reading the text, for the answers of the model, and for everything else.
    read_seconds: float = 0
    model_seconds: float = 0
    other_seconds: float = 0

    @property
    def seconds(self) -> float:
        return self.read_seconds + self.model_seconds + self.other_seconds


class Outcome(StrEnum):
    CORRECT = "correct"  # The right value, or rightly none.
    MISSED = "missed"  # The document shows it, the system gave nothing.
    WRONG = "wrong"  # The system gave another value than the right one.


@dataclass(frozen=True)
class FieldScore:
    file: str
    group: str
    invoice: int
    field: str
    outcome: Outcome
    expected: str | None
    actual: str | None
    # The system itself said that a person has to look at this value.
    is_flagged: bool
    line_item: int | None = None


@dataclass(frozen=True)
class InvoiceScore:
    file: str
    group: str
    position: int
    is_found: bool
    header_correct: bool
    # None when the labels say nothing about line items.
    items_correct: bool | None
    # The system reported it as valid, so nobody will look at it.
    is_valid: bool
    expected_problems: frozenset[str]
    reported_problems: frozenset[str]


@dataclass
class Score:
    documents: list[ReadDocument]
    groups: dict[str, str]
    expected_errors: dict[str, str | None]
    fields: list[FieldScore] = field(default_factory=list)
    item_fields: list[FieldScore] = field(default_factory=list)
    invoices: list[InvoiceScore] = field(default_factory=list)
    # Invoices that the system reported although no label describes them.
    invented: Counter[str] = field(default_factory=Counter)
    invented_items: Counter[str] = field(default_factory=Counter)
    pairs_expected: list[LabelledPair] = field(default_factory=list)
    pairs_found: list[LabelledPair] = field(default_factory=list)
    pairs_missed: list[LabelledPair] = field(default_factory=list)
    pairs_false: list[ReadPair] = field(default_factory=list)


def score(dataset: Dataset, documents: Sequence[ReadDocument], pairs: Iterable[ReadPair]) -> Score:
    read = {document.file: document for document in documents}
    result = Score(
        documents=list(documents),
        groups={document.file: document.group for document in dataset.documents},
        expected_errors={document.file: document.error for document in dataset.documents},
        pairs_expected=dataset.pairs,
    )
    # The position of an invoice in the labels, for each position that the system gave.
    places: dict[tuple[str, int], tuple[str, int]] = {}
    for labelled in dataset.documents:
        invoices = read[labelled.file].invoices
        partners = _pair_up(
            [_header_likeness(label, invoices) for label in labelled.invoices], len(invoices)
        )
        for index, label in enumerate(labelled.invoices):
            partner = partners[index]
            invoice = invoices[partner] if partner is not None else None
            if partner is not None:
                places[labelled.file, partner + 1] = (labelled.file, index + 1)
            _score_invoice(result, labelled, index + 1, label, invoice)
        if extra := len(invoices) - sum(partner is not None for partner in partners):
            result.invented[labelled.file] = extra
    _score_pairs(result, pairs, places)
    return result


def is_same(kind: str, expected: str | None, actual: str | None) -> bool:
    if expected is None or actual is None:
        return expected is actual
    if kind in (MONEY, QUANTITY):
        try:
            return Decimal(expected) == Decimal(actual)
        except InvalidOperation:
            return False
    if kind in (DATE, CURRENCY):
        return expected == actual
    return _plain(expected, kind) == _plain(actual, kind)


def _plain(text: str, kind: str) -> str:
    """Capital letters and spaces do not matter, nor a dot or comma at the end of a name."""
    text = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    if kind == IDENTIFIER:
        return text
    assert kind == NAME, kind  # noqa: S101
    return text.rstrip(".,; ")


def _outcome(kind: str, expected: str | None, actual: str | None) -> Outcome:
    if is_same(kind, expected, actual):
        return Outcome.CORRECT
    return Outcome.MISSED if actual is None else Outcome.WRONG


def _header_likeness(label: LabelledInvoice, invoices: Sequence[ReadInvoice]) -> list[float]:
    return [
        sum(
            # Two empty fields say nothing about belonging together.
            label.fields[name].value is not None
            and is_same(kind, label.fields[name].value, invoice.fields[name].value)
            for name, kind in HEADER_FIELDS.items()
        )
        for invoice in invoices
    ]


def _pair_up(likeness: Sequence[Sequence[float]], count: int) -> list[int | None]:
    """The best partner for each label. Those most alike go first; the order decides ties."""
    choices = sorted(
        (
            (-value, abs(row - column), row, column)
            for row, values in enumerate(likeness)
            for column, value in enumerate(values)
        ),
    )
    partners: list[int | None] = [None] * len(likeness)
    free = set(range(count))
    for _, _, row, column in choices:
        if partners[row] is None and column in free:
            partners[row] = column
            free.remove(column)
    return partners


def _score_invoice(
    result: Score,
    document: LabelledDocument,
    position: int,
    label: LabelledInvoice,
    invoice: ReadInvoice | None,
) -> None:
    def compare(kind: str, name: str, expected: str | None, actual: ReadValue | None, line=None):
        value = actual.value if actual else None
        return FieldScore(
            document.file,
            document.group,
            position,
            name,
            _outcome(kind, expected, value),
            expected,
            value,
            actual is not None and actual.state in ("uncertain", "unreadable"),
            line,
        )

    header = [
        compare(kind, name, label.fields[name].value, invoice.fields[name] if invoice else None)
        for name, kind in HEADER_FIELDS.items()
    ]
    result.fields.extend(header)
    items_correct = None
    if label.line_items is not None:
        items = invoice.line_items if invoice else []
        likeness = [
            [
                sum(
                    is_same(kind, expected[name].value, actual[name].value)
                    for name, kind in LINE_FIELDS.items()
                )
                for actual in items
            ]
            for expected in label.line_items
        ]
        partners = _pair_up(likeness, len(items))
        cells = [
            compare(
                kind,
                name,
                expected[name].value,
                items[partner][name] if partner is not None else None,
                line + 1,
            )
            for line, (expected, partner) in enumerate(zip(label.line_items, partners, strict=True))
            for name, kind in LINE_FIELDS.items()
        ]
        extra = max(len(items) - len(label.line_items), 0)
        result.item_fields.extend(cells)
        if extra:
            result.invented_items[document.file] += extra
        items_correct = not extra and all(cell.outcome == Outcome.CORRECT for cell in cells)
    result.invoices.append(
        InvoiceScore(
            file=document.file,
            group=document.group,
            position=position,
            is_found=invoice is not None,
            header_correct=all(cell.outcome == Outcome.CORRECT for cell in header),
            items_correct=items_correct,
            is_valid=invoice is not None and invoice.status == "valid",
            expected_problems=frozenset(label.problems),
            reported_problems=frozenset(invoice.rules - _READING_DOUBTS if invoice else ()),
        )
    )


def _score_pairs(
    result: Score,
    pairs: Iterable[ReadPair],
    places: dict[tuple[str, int], tuple[str, int]],
) -> None:
    waiting = {frozenset((pair.first, pair.second)): pair for pair in result.pairs_expected}
    for pair in pairs:
        key = frozenset((places.get(pair.first, pair.first), places.get(pair.second, pair.second)))
        expected = waiting.get(key)
        same = expected is not None and expected.status == pair.status
        if same and pair.status == "matched":
            same = set(expected.differences) == set(pair.differences)
        if expected is not None and same:
            result.pairs_found.append(waiting.pop(key))
        else:
            result.pairs_false.append(pair)
    result.pairs_missed = list(waiting.values())
