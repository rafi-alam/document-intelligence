"""Readers for XLSX, XLS and CSV.

These use openpyxl, xlrd and the csv module directly instead of pandas. pandas guesses column
types, which turns invoice number "00123" into 123, and it drops cell positions, which later
steps need as source references.
"""

import csv
import math
from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import openpyxl
import xlrd
from openpyxl.utils import get_column_letter

from app.models.enums import TextSource
from app.processing.text import clean_json
from app.processing.types import DocumentError, PageResult, ReaderOptions, ReadWarning

# One stored "page" holds this many rows, so a large sheet is never one huge database value.
ROWS_PER_PAGE = 500

type CellValue = str | int | float | bool | None
# Sheet name (None for CSV), row number as shown in Excel, and the values from column A on.
type SheetRow = tuple[str | None, int, list[CellValue]]


class SpreadsheetReader:
    """Groups rows into pages. Subclasses supply the rows."""

    def __init__(self, options: ReaderOptions) -> None:
        self._options = options
        self.page_count: int | None = None
        self.metadata: dict[str, Any] = {}
        self.warnings: list[ReadWarning] = []

    def _rows(self) -> Iterator[SheetRow]:
        raise NotImplementedError

    def _guarded_rows(self) -> Iterator[SheetRow]:
        """Report damage found halfway through a file like damage found at the start."""
        with _report_damage():
            yield from self._rows()

    def pages(self, skip: Collection[int]) -> Iterator[PageResult]:
        page_number = 0
        row_count = 0
        block: list[dict[str, Any]] = []
        block_sheet: str | None = None

        def finish_block() -> Iterator[PageResult]:
            nonlocal page_number, block
            if block:
                page_number += 1
                if page_number not in skip:
                    yield _to_page(page_number, block_sheet, block)
                block = []

        for sheet_name, row_number, values in self._guarded_rows():
            cells = {
                get_column_letter(index): value
                for index, value in enumerate(values, start=1)
                if value is not None and value != ""
            }
            if not cells:
                continue
            row_count += 1
            if row_count > self._options.max_spreadsheet_rows:
                raise DocumentError(
                    "too_many_rows",
                    f"The file has more than {self._options.max_spreadsheet_rows:,} rows.",
                )
            if sheet_name != block_sheet or len(block) >= ROWS_PER_PAGE:
                yield from finish_block()
                block_sheet = sheet_name
            block.append({"row": row_number, "cells": clean_json(cells)})
        yield from finish_block()

        self.page_count = page_number
        self.metadata["row_count"] = row_count
        if row_count == 0:
            raise DocumentError("empty_file", "The file has no data in it.")


def _to_page(page_number: int, sheet_name: str | None, rows: list[dict[str, Any]]) -> PageResult:
    errors = [
        f"{column}{row['row']}"
        for row in rows
        for column, value in row["cells"].items()
        if isinstance(value, str) and value in _EXCEL_ERRORS
    ]
    page = PageResult(
        page_number=page_number,
        text_source=TextSource.SPREADSHEET,
        content="\n".join(
            "\t".join(_display(value) for value in row["cells"].values()) for row in rows
        ),
        sheet_name=sheet_name,
        table_rows=rows,
    )
    if errors:
        page.warnings.append(
            ReadWarning("cell_errors", f"These cells show an Excel error: {_shorten(errors)}.")
        )
    return page


_EXCEL_ERRORS = {"#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!"}


def _shorten(cells: list[str], limit: int = 10) -> str:
    extra = f" and {len(cells) - limit} more" if len(cells) > limit else ""
    return ", ".join(cells[:limit]) + extra


def _display(value: CellValue) -> str:
    return " ".join(str(value).split())


def _to_json_value(value: Any) -> CellValue:
    match value:
        case None | bool() | int() | str():
            return value
        case float():
            if not math.isfinite(value):
                return str(value)
            return int(value) if value.is_integer() and abs(value) < 2**53 else value
        case datetime():
            midnight = value.time() == time()
            return value.date().isoformat() if midnight else value.isoformat()
        case date() | time():
            return value.isoformat()
        case timedelta():
            return str(value)
        case _:
            return str(value)


class XlsxReader(SpreadsheetReader):
    """Reads saved results of formulas, with a second pass to spot formulas that have none."""

    def __init__(self, path: Path, options: ReaderOptions) -> None:
        super().__init__(options)
        self._values = openpyxl.load_workbook(path, read_only=True, data_only=True)
        self._formulas = openpyxl.load_workbook(path, read_only=True, data_only=False)
        sheets = self._values.worksheets
        self.metadata["sheets"] = [sheet.title for sheet in sheets]
        hidden = [sheet.title for sheet in sheets if sheet.sheet_state != "visible"]
        if hidden:
            self.metadata["hidden_sheets"] = hidden

    def close(self) -> None:
        self._values.close()
        self._formulas.close()

    def _rows(self) -> Iterator[SheetRow]:
        not_calculated: list[str] = []
        for sheet in self._values.worksheets:
            formula_sheet = self._formulas[sheet.title]
            # Some programs write a wrong sheet size, which would cut rows off.
            sheet.reset_dimensions()
            formula_sheet.reset_dimensions()
            rows = zip(
                sheet.iter_rows(values_only=True),
                formula_sheet.iter_rows(values_only=True),
                strict=False,
            )
            for row_number, (values, formulas) in enumerate(rows, start=1):
                for index, formula in enumerate(formulas, start=1):
                    if (
                        isinstance(formula, str)
                        and formula.startswith("=")
                        and (index > len(values) or values[index - 1] is None)
                    ):
                        not_calculated.append(
                            f"{sheet.title}!{get_column_letter(index)}{row_number}"
                        )
                yield sheet.title, row_number, [_to_json_value(value) for value in values]
        if not_calculated:
            self.warnings.append(
                ReadWarning(
                    "formulas_not_calculated",
                    "These cells hold a formula with no saved result, so their values are "
                    f"missing: {_shorten(not_calculated)}. Open and save the file in Excel, "
                    "then upload it again.",
                )
            )


class XlsReader(SpreadsheetReader):
    def __init__(self, path: Path, options: ReaderOptions) -> None:
        super().__init__(options)
        # xlrd prints about damaged files to stdout unless given another place.
        self._book = xlrd.open_workbook(path, on_demand=True, logfile=_Discard())
        self.metadata["sheets"] = self._book.sheet_names()

    def close(self) -> None:
        self._book.release_resources()

    def _rows(self) -> Iterator[SheetRow]:
        for name in self._book.sheet_names():
            sheet = self._book.sheet_by_name(name)
            for index in range(sheet.nrows):
                yield name, index + 1, [self._value(cell) for cell in sheet.row(index)]
            self._book.unload_sheet(name)

    def _value(self, cell: xlrd.sheet.Cell) -> CellValue:
        match cell.ctype:
            case xlrd.XL_CELL_EMPTY | xlrd.XL_CELL_BLANK:
                return None
            case xlrd.XL_CELL_BOOLEAN:
                return bool(cell.value)
            case xlrd.XL_CELL_ERROR:
                return xlrd.error_text_from_code.get(cell.value, "#VALUE!")
            case xlrd.XL_CELL_DATE:
                try:
                    value = xlrd.xldate_as_datetime(cell.value, self._book.datemode)
                except (ValueError, OverflowError):
                    return _to_json_value(cell.value)
                # Values below 1 are a time of day with no date.
                return _to_json_value(value.time() if cell.value < 1 else value)
            case _:
                return _to_json_value(cell.value)


class _Discard:
    def write(self, _: str) -> int:
        return 0

    def flush(self) -> None:
        pass


class CsvReader(SpreadsheetReader):
    """Keeps every value as text, exactly as written in the file."""

    def __init__(self, path: Path, options: ReaderOptions) -> None:
        super().__init__(options)
        self._path = path
        self._encoding, certain = _detect_encoding(path)
        self._delimiter = _detect_delimiter(path, self._encoding)
        self.metadata.update(encoding=self._encoding, delimiter=self._delimiter)
        if not certain:
            self.warnings.append(
                ReadWarning(
                    "encoding_guessed",
                    "The file does not say how its letters are stored. It was read as Western "
                    "European text, so check accented letters and currency signs.",
                    requires_review=False,
                )
            )

    def _rows(self) -> Iterator[SheetRow]:
        with self._path.open(encoding=self._encoding, newline="") as file:
            for row_number, row in enumerate(csv.reader(file, delimiter=self._delimiter), start=1):
                yield None, row_number, [value.strip() for value in row]


def _detect_encoding(path: Path) -> tuple[str, bool]:
    """The encoding, and whether it is certain rather than a guess."""
    with path.open("rb") as file:
        start = file.read(4)
    if start.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", True
    if start.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16", True
    try:
        with path.open(encoding="utf-8") as file:
            while file.read(1024 * 1024):
                pass
        return "utf-8", True
    except UnicodeDecodeError:
        # cp1252 is what Excel on Windows writes. latin-1 accepts the few bytes cp1252 lacks.
        try:
            with path.open(encoding="cp1252") as file:
                while file.read(1024 * 1024):
                    pass
            return "cp1252", False
        except UnicodeDecodeError:
            return "latin-1", False


def _detect_delimiter(path: Path, encoding: str) -> str:
    """The separator that splits the first rows into the most consistent columns."""
    with path.open(encoding=encoding, newline="") as file:
        lines = [line for _, line in zip(range(50), file, strict=False)]

    def score(delimiter: str) -> tuple[float, int]:
        widths = [len(row) for row in _safe_rows(lines, delimiter) if row]
        common = max(set(widths), key=widths.count, default=1)
        if common == 1:
            return (0.0, 1)
        return (widths.count(common) / len(widths), common)

    return max((",", ";", "\t", "|"), key=score)


def _safe_rows(lines: Iterable[str], delimiter: str) -> list[list[str]]:
    try:
        return list(csv.reader(lines, delimiter=delimiter))
    except csv.Error:
        return []


@contextmanager
def _report_damage() -> Iterator[None]:
    """Turn the parsers' many exception types into one clear error."""
    try:
        yield
    except (DocumentError, MemoryError):
        raise
    except Exception as error:
        raise DocumentError("corrupted_file", "The file is damaged and cannot be read.") from error


@contextmanager
def open_xlsx(path: Path, options: ReaderOptions) -> Iterator[XlsxReader]:
    with _report_damage():
        reader = XlsxReader(path, options)
    try:
        yield reader
    finally:
        reader.close()


@contextmanager
def open_xls(path: Path, options: ReaderOptions) -> Iterator[XlsReader]:
    with path.open("rb") as file:
        content = file.read()
    # Excel stores an encrypted workbook in the same container, under this stream name.
    if "EncryptedPackage".encode("utf-16-le") in content:
        raise _password_error()
    del content
    try:
        with _report_damage():
            reader = XlsReader(path, options)
    except DocumentError as error:
        if isinstance(error.__cause__, xlrd.XLRDError) and "encrypted" in str(error.__cause__):
            raise _password_error() from error
        raise
    try:
        yield reader
    finally:
        reader.close()


def _password_error() -> DocumentError:
    return DocumentError(
        "password_protected",
        "The workbook needs a password. Remove the password and upload it again.",
    )


@contextmanager
def open_csv(path: Path, options: ReaderOptions) -> Iterator[CsvReader]:
    with _report_damage():
        reader = CsvReader(path, options)
    yield reader
