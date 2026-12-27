from datetime import date
from decimal import Decimal

from app.extraction.extractor import extract_invoices
from app.extraction.types import SourcePage
from tests.fake_model import FakeModel, ask_with, found, invoice, invoices, sheet


def page(rows, number=1, first_row=1, name="Sheet1"):
    table = [
        {"row": index, "cells": {chr(65 + i): v for i, v in enumerate(row) if v is not None}}
        for index, row in enumerate(rows, start=first_row)
    ]
    return SourcePage(number, "", sheet_name=name, table_rows=table)


def extract(pages, *replies):
    model = FakeModel(*replies)
    return list(extract_invoices(pages, ask_with(model), 12_000)), model


REGISTER = [
    ["Invoice", "Date", "Supplier", "Net", "VAT", "Total (USD)"],
    ["00123", "2026-11-03", "Acme", 100, 15.5, 115.5],
    [456, "2026-11-04", "Bolt Co", 200, None, 200],
]
REGISTER_COLUMNS = {
    "invoice_number": "A",
    "invoice_date": "B",
    "supplier_name": "C",
    "subtotal": "D",
    "tax": "E",
    "total": "F",
}


def test_list_of_invoices_is_read_with_one_request():
    more = [[f"N-{n}", "2026-11-05", "Acme", 1, 0, 1] for n in range(500)]
    pages = [page(REGISTER), page([*more, ["Total", None, None, None, None, 815.5]], 2, 4)]
    results, model = extract(pages, sheet("one_row_per_invoice", **REGISTER_COLUMNS))
    assert len(model.prompts) == 1
    assert len(results) == 502  # The row that sums the list is not an invoice.
    first, second = results[:2]
    assert first.fields["invoice_number"].value == "00123"
    assert first.fields["invoice_date"].value == date(2026, 11, 3)
    assert first.fields["tax"].value == Decimal("15.5")
    assert first.fields["total"].source.cell == "F2"
    assert first.fields["currency"].value == "USD"
    assert first.fields["currency"].source.cell == "F1"
    assert not first.requires_review
    assert second.fields["invoice_number"].value == "456"
    assert second.fields["tax"].state == "missing"
    assert results[-1].fields["total"].source.page_number == 2


def test_rows_of_line_items_are_grouped():
    rows = [
        ["Invoice", "Item", "Qty", "Amount"],
        ["INV-1", "Bolts", 2, 10],
        ["INV-1", "Nuts", 1, 5],
        [None, "Washers", 1, 1],
        ["INV-2", "Bolts", 1, 5],
        ["INV-1", "Late row", 1, 5],
    ]
    columns = {
        "invoice_number": "A",
        "description": "B",
        "quantity": "C",
        "line_total": "D",
    }
    results, _ = extract([page(rows)], sheet("one_row_per_line_item", **columns))
    assert [len(result.line_items) for result in results] == [3, 1, 1]
    assert results[0].line_items[1]["line_total"].value == 5
    assert results[2].fields["invoice_number"].reason == "rows_of_invoice_not_together"


def test_rows_of_one_invoice_that_disagree_need_a_check():
    rows = [["No", "Supplier", "Item"], ["1", "Acme", "Bolts"], ["1", "Other", "Nuts"]]
    columns = {"invoice_number": "A", "supplier_name": "B", "description": "C"}
    [result], _ = extract([page(rows)], sheet("one_row_per_line_item", **columns))
    assert result.fields["supplier_name"].value == "Acme"
    assert result.fields["supplier_name"].reason == "rows_disagree"


def test_columns_that_do_not_exist_are_ignored():
    columns = {**REGISTER_COLUMNS, "customer_name": "Z"}
    results, _ = extract([page(REGISTER)], sheet("one_row_per_invoice", **columns))
    assert results[0].fields["customer_name"].state == "missing"


def test_excel_error_is_not_a_value():
    rows = [REGISTER[0], ["1", "2026-11-03", "#REF!", 1, 1, "#VALUE!"]]
    [result], _ = extract([page(rows)], sheet("one_row_per_invoice", **REGISTER_COLUMNS))
    assert result.fields["supplier_name"].state == "unreadable"
    assert result.fields["total"].value is None


def test_text_amounts_of_a_csv_use_the_marks_of_their_columns():
    rows = [["No", "Total"], ["1", "1.250"], ["2", "3,50"], ["3", "12,75"]]
    results, _ = extract(
        [page(rows, name=None)], sheet("one_row_per_invoice", invoice_number="A", total="B")
    )
    assert results[0].fields["total"].value == Decimal("1250")


def test_sheet_that_looks_like_a_printed_invoice():
    rows = [
        ["Acme Ltd"],
        ["Invoice", "INV-7"],
        ["Date", "2026-11-03"],
        ["Bolts", 5, 5, 25.125],
        ["Total EUR", None, None, 25.125],
    ]
    answer = invoice(
        supplier_name=found("Acme Ltd", 1),
        invoice_number=found("INV-7", 2),
        invoice_date=found("2026-11-03", 3),
        currency=found("EUR", 5),
        total=found("25.125", 5),
        line_items=[{"line": 4, "description": "Bolts", "quantity": "5", "unit_price": "5"}],
    )
    [result], model = extract([page(rows)], sheet("form", None), invoices(answer))
    assert result.fields["total"].value == Decimal("25.125")
    assert result.fields["total"].source.cell == "D5"
    [item] = result.line_items
    assert (item["quantity"].source.cell, item["unit_price"].source.cell) == ("B4", "C4")
    assert "4| A=Bolts | B=5 | C=5 | D=25.125" in model.prompts[1].user


def test_each_sheet_is_judged_on_its_own():
    pages = [page([["Notes"]], 1, name="Notes"), page(REGISTER, 2, name="Invoices")]
    results, model = extract(
        pages, sheet("not_invoices"), sheet("one_row_per_invoice", **REGISTER_COLUMNS)
    )
    assert len(results) == 2
    assert len(model.prompts) == 2
    assert results[0].fields["total"].source.sheet_name == "Invoices"
