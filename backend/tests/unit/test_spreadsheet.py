from datetime import date

import pytest

from app.processing.spreadsheet import ROWS_PER_PAGE, open_csv, open_xls, open_xlsx
from app.processing.types import DocumentError, ReaderOptions
from tests.sample_files import old_workbook, workbook

SHEETS = {
    "Invoices": [
        ["Invoice", "Date", "Total"],
        ["00123", date(2026, 11, 3), 1437.5],
        [None, None, None],
        ["INV-9", date(2026, 11, 4), 20],
    ],
    "Suppliers": [["Name"], ["Northwind"]],
}


def read(open_file, path, **options):
    with open_file(path, ReaderOptions(**options)) as reader:
        return list(reader.pages(())), reader


@pytest.mark.parametrize(
    ("open_file", "build", "name"),
    [(open_xlsx, workbook, "a.xlsx"), (open_xls, old_workbook, "a.xls")],
)
def test_workbook_keeps_sheets_cells_and_types(tmp_path, open_file, build, name):
    pages, reader = read(open_file, build(tmp_path / name, SHEETS))
    assert [page.sheet_name for page in pages] == ["Invoices", "Suppliers"]
    assert reader.metadata["sheets"] == ["Invoices", "Suppliers"]
    assert pages[0].table_rows == [
        {"row": 1, "cells": {"A": "Invoice", "B": "Date", "C": "Total"}},
        {"row": 2, "cells": {"A": "00123", "B": "2026-11-03", "C": 1437.5}},
        {"row": 4, "cells": {"A": "INV-9", "B": "2026-11-04", "C": 20}},
    ]
    assert "00123\t2026-11-03\t1437.5" in pages[0].content


def test_formula_without_a_saved_result_is_reported(tmp_path):
    path = workbook(tmp_path / "a.xlsx", {"S": [[1, 2, "=A1+B1"]]})
    pages, reader = read(open_xlsx, path)
    assert pages[0].table_rows == [{"row": 1, "cells": {"A": 1, "B": 2}}]
    assert reader.warnings[0].code == "formulas_not_calculated"
    assert "S!C1" in reader.warnings[0].message


def test_excel_errors_need_review(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,#DIV/0!\n")
    pages, _ = read(open_csv, path)
    assert pages[0].requires_review
    assert "B2" in pages[0].warnings[0].message


def test_large_sheet_is_split_into_blocks(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("".join(f"INV-{n},{n}\n" for n in range(1, ROWS_PER_PAGE + 11)))
    pages, reader = read(open_csv, path)
    assert [len(page.table_rows) for page in pages] == [ROWS_PER_PAGE, 10]
    assert pages[1].table_rows[0]["row"] == ROWS_PER_PAGE + 1
    assert reader.page_count == 2


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_csv_delimiters(tmp_path, delimiter):
    path = tmp_path / "a.csv"
    rows = [["Invoice", "Total"], ["00123", "1.50"], ["124", "2.75"]]
    path.write_text("\n".join(delimiter.join(row) for row in rows))
    pages, reader = read(open_csv, path)
    assert reader.metadata["delimiter"] == delimiter
    assert pages[0].table_rows[1]["cells"] == {"A": "00123", "B": "1.50"}


def test_csv_quotes_keep_commas_and_line_breaks(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text('Name,Total\n"Smith, Ltd\nLondon","1,500.00"\n')
    pages, _ = read(open_csv, path)
    assert pages[0].table_rows[1]["cells"] == {"A": "Smith, Ltd\nLondon", "B": "1,500.00"}


@pytest.mark.parametrize(
    ("encoding", "warnings"),
    [("utf-8", []), ("utf-8-sig", []), ("utf-16", []), ("cp1252", ["encoding_guessed"])],
)
def test_csv_encodings(tmp_path, encoding, warnings):
    path = tmp_path / "a.csv"
    path.write_bytes("Name,Total\nCafé,€5\n".encode(encoding))
    pages, reader = read(open_csv, path)
    assert pages[0].table_rows[1]["cells"] == {"A": "Café", "B": "€5"}
    assert [warning.code for warning in reader.warnings] == warnings


def test_file_without_data(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text(",,\n,,\n")
    with pytest.raises(DocumentError) as error:
        read(open_csv, path)
    assert error.value.code == "empty_file"


def test_row_limit(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("1\n2\n3\n")
    with pytest.raises(DocumentError) as error:
        read(open_csv, path, max_spreadsheet_rows=2)
    assert error.value.code == "too_many_rows"


@pytest.mark.parametrize(("open_file", "name"), [(open_xlsx, "a.xlsx"), (open_xls, "a.xls")])
def test_corrupted_workbook(tmp_path, open_file, name):
    path = tmp_path / name
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"broken" * 200)
    with pytest.raises(DocumentError) as error:
        read(open_file, path)
    assert error.value.code == "corrupted_file"
