"""The measuring itself has to be right, or its numbers mean nothing."""

from decimal import Decimal

import pytest

from app.extraction.llm import Completion
from app.extraction.types import HEADER_FIELDS, LINE_FIELDS, Prompt
from evaluation.labels import (
    DATASET,
    Dataset,
    LabelledDocument,
    LabelledInvoice,
    LabelledPair,
    Value,
    load_dataset,
)
from evaluation.models import RecordingClient
from evaluation.report import render
from evaluation.scoring import (
    Outcome,
    ReadDocument,
    ReadInvoice,
    ReadPair,
    ReadValue,
    is_same,
    score,
)

RIGHT = {
    "invoice_number": "INV-1",
    "invoice_date": "2026-11-03",
    "supplier_name": "Northwind Ltd",
    "customer_name": None,
    "currency": "USD",
    "subtotal": "100.00",
    "tax": "15.00",
    "total": "115.00",
}
ITEM = {
    "description": "Desk",
    "quantity": "1",
    "unit_price": "100.00",
    "tax": None,
    "line_total": "100.00",
}


def label(problems=(), items=(ITEM,), **changes):
    def values(source):
        return {name: Value(value=value, text=value) for name, value in source.items()}

    return LabelledInvoice(
        fields=values(RIGHT | changes),
        line_items=None if items is None else [values(item) for item in items],
        problems=list(problems),
    )


def read(rules=(), items=(ITEM,), status="valid", uncertain=(), **changes):
    def values(source, names):
        return {
            name: ReadValue(source[name], "uncertain" if name in uncertain else "found")
            for name in names
        }

    return ReadInvoice(
        values(RIGHT | changes, HEADER_FIELDS),
        [values(item, LINE_FIELDS) for item in items],
        status,
        set(rules),
    )


def scored(labels, invoices, pairs=(), expected_pairs=(), error=None, **document):
    dataset = Dataset(
        documents=[
            LabelledDocument(file="a.pdf", group="digital", about="", invoices=labels, error=error)
        ],
        pairs=list(expected_pairs),
    )
    result = ReadDocument("a.pdf", **({"status": "completed"} | document), invoices=invoices)
    return score(dataset, [result], pairs)


def outcomes(result):
    return {cell.field: cell.outcome for cell in result.fields if cell.outcome != Outcome.CORRECT}


def test_perfect_result():
    result = scored([label()], [read()])
    assert not outcomes(result)
    [invoice] = result.invoices
    assert invoice.header_correct and invoice.items_correct and invoice.is_valid
    assert len(result.fields) == 8
    assert len(result.item_fields) == 5


def test_missed_wrong_and_invented_values_are_different():
    changes = {"tax": None, "total": "1150.00", "customer_name": "Nobody"}
    result = scored([label()], [read(uncertain=["total"], **changes)])
    assert outcomes(result) == {
        "tax": Outcome.MISSED,
        "total": Outcome.WRONG,
        "customer_name": Outcome.WRONG,
    }
    assert [cell.field for cell in result.fields if cell.is_flagged] == ["total"]
    assert "called valid, so that nobody would look: **1**" in render(result, "m", "today")


def test_guessing_an_unclear_value_is_a_mistake():
    unclear = label()
    unclear.fields["invoice_date"] = Value(value=None, text="03/11/2026")
    assert not outcomes(scored([unclear], [read(invoice_date=None)]))
    assert outcomes(scored([unclear], [read()])) == {"invoice_date": Outcome.WRONG}


def test_invoices_are_paired_by_what_they_say():
    labels = [label(), label(invoice_number="INV-2", total="230.00")]
    result = scored(
        labels,
        [
            read(invoice_number="INV-9", supplier_name="Other", currency="EUR", total="9.00"),
            read(invoice_number="INV-2", total="230.00"),
            read(),
        ],
    )
    assert not outcomes(result)
    assert result.invented == {"a.pdf": 1}


def test_missing_invoice_counts_in_every_field():
    result = scored([label()], [])
    assert not result.invoices[0].is_found
    # The customer is not shown, and nothing was claimed about it.
    assert len(outcomes(result)) == 7
    assert sum(cell.outcome == Outcome.MISSED for cell in result.item_fields) == 4


def test_line_items():
    second = ITEM | {"description": "Chair", "line_total": "40.00"}
    result = scored([label(items=[ITEM, second])], [read(items=[second, ITEM])])
    assert result.invoices[0].items_correct  # Another order is no mistake.
    result = scored([label()], [read(items=[ITEM, second])])
    assert not result.invoices[0].items_correct
    assert result.invented_items == {"a.pdf": 1}
    assert scored([label(items=None)], [read()]).invoices[0].items_correct is None


def test_problems_and_doubts():
    result = scored(
        [label(problems=["total_mismatch"])],
        [read(rules=["unconfirmed_field", "tax_mismatch"], status="invalid")],
    )
    [invoice] = result.invoices
    assert invoice.expected_problems == {"total_mismatch"}
    assert invoice.reported_problems == {"tax_mismatch"}


def test_pairs():
    places = ("a.pdf", 1), ("a.pdf", 2)
    labels = [label(), label(invoice_number="INV-2")]
    expected = LabelledPair(
        first=places[0], second=places[1], status="matched", differences=["total"]
    )
    # The system gave the two invoices in the other order.
    invoices = [read(invoice_number="INV-2"), read()]
    good = ReadPair(places[0], places[1], "matched", ("total",))
    result = scored(labels, invoices, [good], [expected])
    assert (len(result.pairs_found), result.pairs_missed, result.pairs_false) == (1, [], [])

    other = ReadPair(places[0], places[1], "matched", ())
    result = scored(labels, invoices, [other], [expected])
    assert (result.pairs_found, len(result.pairs_missed), len(result.pairs_false)) == ([], 1, 1)


@pytest.mark.parametrize(
    ("kind", "expected", "actual", "same"),
    [
        ("money", "115.00", "115", True),
        ("money", "115.00", "115.01", False),
        ("name", "Northwind Ltd.", "NORTHWIND  LTD", True),
        ("name", "Northwind Ltd", "Northwind", False),
        ("identifier", "INV-1", "INV-01", False),
        ("identifier", "0012", "12", False),
        ("date", None, "2026-11-03", False),
        ("date", None, None, True),
    ],
)
def test_equal_values(kind, expected, actual, same):
    assert is_same(kind, expected, actual) == same


class CountingModel:
    model = "real"

    def __init__(self):
        self.asked = []

    def complete(self, prompt, schema):
        self.asked.append(prompt.user)
        return Completion(f"answer to {prompt.user}", 10, 5)


def test_answers_are_saved_and_requests_spread_out(tmp_path):
    now, waits = [0.0], []

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    def client(model):
        return RecordingClient(model, tmp_path / "a" / "answers.json", 6, lambda: now[0], sleep)

    first = CountingModel()
    recorder = client(first)
    for text in ("one", "two", "one"):
        assert recorder.complete(Prompt("s", text), {}).content == f"answer to {text}"
    assert first.asked == ["one", "two"]
    assert waits == [10]

    second = CountingModel()
    again = client(second)
    assert again.complete(Prompt("s", "two"), {}).content == "answer to two"
    assert again.complete(Prompt("other instructions", "two"), {}).content == "answer to two"
    assert second.asked == ["two"]
    assert again.new_requests == 1


def test_dataset_is_complete_and_adds_up():
    dataset = load_dataset()
    names = [document.file for document in dataset.documents]
    assert sorted(names) == sorted(path.name for path in (DATASET / "files").iterdir())
    for document in dataset.documents:
        for invoice in document.invoices:
            assert invoice.fields.keys() == HEADER_FIELDS.keys()
            amounts = [invoice.fields[name].value for name in ("subtotal", "tax", "total")]
            # The discount is the one correct invoice whose sums need another line.
            if None in amounts or document.file == "catering-discount.pdf":
                continue
            subtotal, tax, total = map(Decimal, amounts)
            assert (subtotal + tax != total) == ("total_mismatch" in invoice.problems), document
