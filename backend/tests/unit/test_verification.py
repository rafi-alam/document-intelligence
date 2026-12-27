from decimal import Decimal

import pytest

from app.models.enums import MatchStatus, VerificationKind
from app.verification.comparison import compare_invoices
from app.verification.findings import findings_for
from app.verification.keys import name_key, number_key
from app.verification.matching import compare_names, compare_numbers, match_invoices
from tests.invoice_records import line, record


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("INV-20417", "inv 20417", "same"),
        ("2026-001", "2026001", "same"),
        ("00123", "123", "similar"),  # Excel drops leading zeros.
        ("INV-0012", "INV-12", "similar"),
        ("INV-2O4I7", "INV-20417", "similar"),  # OCR reads 0 as O and 1 as I.
        ("INV-20417", "20417", "similar"),
        ("INV-20417", "417", "different"),
        ("INV-20417", "INV-20418", "different"),
        ("N/A", "N/A", "unknown"),
        (None, "INV-1", "unknown"),
    ],
)
def test_numbers(first, second, expected):
    assert compare_numbers(first, second) == expected


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("Northwind Supplies Ltd.", "NORTHWIND SUPPLIES LIMITED", "same"),
        ("Café & Co", "Cafe and Co.", "same"),
        ("Acme S.A.", "ACME", "same"),
        ("Northwind Supplies", "Northwind", "similar"),
        ("Northwind Supplies", "Northwlnd Supplies", "similar"),
        ("Northwind Supplies", "Harbor Coffee", "different"),
        ("Company Ltd", "Limited", "different"),
        (None, "Acme", "unknown"),
    ],
)
def test_names(first, second, expected):
    assert compare_names(first, second) == expected


def test_keys_of_unusable_text():
    assert number_key("none") is None
    assert name_key(" - ") is None


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, "matched"),
        ({"total": "1500.00"}, "matched"),
        ({"supplier_name": "Northwind"}, "matched"),
        ({"supplier_name": "Northwind", "invoice_date": None, "total": None}, "possible"),
        # Different suppliers use the same numbers.
        ({"supplier_name": "Harbor Coffee", "total": "10.00"}, None),
        ({"supplier_name": "NWS"}, "possible"),
        ({"supplier_name": None}, "possible"),
        ({"supplier_name": None, "total": "10.00"}, None),
        ({"invoice_number": "20417"}, "possible"),
        ({"invoice_number": "20417", "total": "10.00"}, None),
        ({"invoice_number": None}, "possible"),
        ({"invoice_number": None, "supplier_name": None}, None),
        # A monthly bill of the same amount is another invoice.
        ({"invoice_number": "INV-20418"}, None),
    ],
)
def test_matching(changes, expected):
    match = match_invoices(record(), record(**changes))
    assert (match and match.status) == expected
    assert (match_invoices(record(**changes), record()) is None) == (match is None)


def compare(a, b):
    results = compare_invoices(a, b, Decimal("0.01"))
    return {result.field: result for result in results}


def test_comparison_report():
    result = compare(record(total="1500.00"), record(total="1550.00", customer_name=None))
    assert result["total"].as_dict() == {
        "field": "total",
        "document_a_value": "1500.00",
        "document_b_value": "1550.00",
        "status": "mismatch",
        "difference": "50.00",
        "requires_review": True,
    }
    assert result["subtotal"].status == "match"
    assert result["customer_name"].status == "missing_in_b"
    assert not result["customer_name"].requires_review
    assert result["line_items"].status == "missing_in_both"


def test_names_and_numbers_written_differently():
    other = record(invoice_number="inv 20417", supplier_name="Northwind", total="1437.505")
    result = compare(record(), other)
    assert result["invoice_number"].status == "match"
    assert result["supplier_name"].status == "similar"
    assert result["total"].status == "match"


BEANS = {"description": "Beans", "quantity": 10, "unit_price": "100.00", "line_total": "1000.00"}
CUPS = {"description": "Cups", "quantity": 5, "unit_price": "50.00", "line_total": "250.00"}


def test_line_items_in_another_order():
    result = compare(record(line(**BEANS), line(**CUPS)), record(line(**CUPS), line(**BEANS)))
    assert result["line_items"].status == "match"
    assert not any(name.startswith("line_items[") for name in result)


def test_line_items_that_differ():
    changed = line(**{**CUPS, "quantity": 6})
    result = compare(record(line(**BEANS), line(**CUPS)), record(line(**BEANS), changed))
    assert result["line_items"].status == "mismatch"
    assert result["line_items[2].quantity"].difference == "1"

    result = compare(record(line(**BEANS), line(**CUPS)), record(line(**BEANS)))
    assert result["line_items[2]"].document_a_value == "Cups, 5, 250.00"
    assert result["line_items[2]"].document_b_value is None


@pytest.mark.parametrize(
    ("kind", "changes", "expected"),
    [
        ("document_to_document", {}, ["duplicate_invoice"]),
        ("document_to_document", {"total": "9.00"}, ["duplicate_invoice_number"]),
        ("document_to_spreadsheet", {}, []),
        ("document_to_spreadsheet", {"total": "9.00"}, ["cross_document_mismatch"]),
    ],
)
def test_findings_of_a_match(kind, changes, expected):
    comparisons = compare_invoices(record(), record(**changes), Decimal("0.01"))
    for is_a in (True, False):
        found = findings_for(
            is_a=is_a,
            kind=VerificationKind(kind),
            match_status=MatchStatus.MATCHED,
            comparisons=comparisons,
            other="invoice 1 in b.pdf",
        )
        assert [finding.rule for finding in found] == expected
        if expected == ["cross_document_mismatch"]:
            assert found[0].actual == ("1437.50" if is_a else "9.00")
            assert found[0].expected is None
