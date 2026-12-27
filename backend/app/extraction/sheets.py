"""Finds invoices in spreadsheets.

A list of invoices can have many thousands of rows. The model only says which column is which,
from the first rows; the code then reads every row itself. That is fast, costs one request for a
whole sheet, and cannot change a value.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from itertools import chain, islice

from app.extraction.answers import SheetAnswer
from app.extraction.documents import extract_from_text
from app.extraction.evidence import SourceLine, to_lines
from app.extraction.fields import accept, from_cell, uncertain
from app.extraction.prompts import sheet_prompt
from app.extraction.types import (
    CURRENCY,
    HEADER_FIELDS,
    LINE_FIELDS,
    MISSING,
    MONEY,
    QUANTITY,
    Ask,
    ExtractedField,
    ExtractedInvoice,
    SourcePage,
)
from app.extraction.values import UnclearValueError, detect_decimal_mark, parse_currency
from app.models.enums import FieldState

_PREVIEW_ROWS = 25
_PREVIEW_CELL_CHARACTERS = 60
# The tax column of a line item list has its own name, apart from the tax of the invoice.
_LINE_COLUMNS = {name: "line_tax" if name == "tax" else name for name in LINE_FIELDS}
_SUM_ROW = re.compile(r"(sub|grand\s*)?\s*totals?|sum", re.IGNORECASE)


def extract_from_sheet(
    pages: Iterable[SourcePage], ask: Ask, part_characters: int
) -> Iterator[ExtractedInvoice]:
    """pages are the blocks of rows of one sheet, in order."""
    pages = iter(pages)
    first = next(pages)
    pages = chain([first], pages)
    preview = list(islice(to_lines(first), _PREVIEW_ROWS))
    layout = ask(sheet_prompt("\n".join(_preview(line) for line in preview)), SheetAnswer)
    if layout.layout == "not_invoices":
        return
    table = _Table.from_answer(layout, preview)
    if table is None:
        yield from extract_from_text(pages, ask, part_characters)
    else:
        yield from table.invoices(pages)


def _preview(line: SourceLine) -> str:
    cells = " | ".join(
        f"{column}={' '.join(str(value).split())[:_PREVIEW_CELL_CHARACTERS]}"
        for column, value in (line.cells or {}).items()
    )
    return f"row {line.row}: {cells}"


class _Table:
    def __init__(
        self, columns: dict[str, str], header: SourceLine | None, has_line_items: bool
    ) -> None:
        self._columns = columns
        self._header = header
        self._has_line_items = has_line_items
        self._currency = self._currency_in_titles()

    @classmethod
    def from_answer(cls, answer: SheetAnswer, preview: Sequence[SourceLine]) -> "_Table | None":
        """None when the columns do not make a usable list of invoices."""
        if answer.layout not in ("one_row_per_invoice", "one_row_per_line_item"):
            return None
        header = next((line for line in preview if line.row == answer.header_row), None)
        # A column that the rows do not have was made up.
        known = {column for line in preview for column in (line.cells or {})}
        columns = {
            name: letter.strip().upper()
            for name, letter in answer.columns.model_dump().items()
            if letter and letter.strip().upper() in known
        }
        has_line_items = answer.layout == "one_row_per_line_item"
        if has_line_items:
            usable = "invoice_number" in columns and any(
                column in columns for column in _LINE_COLUMNS.values()
            )
        else:
            usable = bool({"invoice_number", "total"} & columns.keys())
        return cls(columns, header, has_line_items) if usable else None

    def invoices(self, pages: Iterable[SourcePage]) -> Iterator[ExtractedInvoice]:
        current: ExtractedInvoice | None = None
        finished: set[object] = set()
        for page in pages:
            lines = [line for line in to_lines(page) if self._is_data(line)]
            decimal_mark = self._decimal_mark(lines)
            for line in lines:
                header = self._header_fields(line, decimal_mark)
                item = self._line_item(line, decimal_mark) if self._has_line_items else None
                number = header["invoice_number"].value
                if item is not None and current is not None:
                    # Some lists write the invoice columns only on the first row of each invoice.
                    is_blank = all(
                        header[name].text is None for name in HEADER_FIELDS if name != "currency"
                    )
                    current_number = current.fields["invoice_number"].value
                    if is_blank or (number is not None and number == current_number):
                        _add_row(current, header, item)
                        continue
                if current is not None:
                    yield current
                    finished.add(current.fields["invoice_number"].value)
                current = ExtractedInvoice(header, [item] if item else [])
                if self._has_line_items and number is not None and number in finished:
                    # Rows of one invoice that lie apart, or two invoices with one number.
                    field = header["invoice_number"]
                    header["invoice_number"] = ExtractedField(
                        field.value,
                        FieldState.UNCERTAIN,
                        field.text,
                        "rows_of_invoice_not_together",
                        field.source,
                    )
        if current is not None:
            yield current

    def _is_data(self, line: SourceLine) -> bool:
        cells = line.cells or {}
        if self._header and (
            (line.row or 0) <= (self._header.row or 0) or cells == self._header.cells
        ):
            return False
        if not any(column in cells for column in self._columns.values()):
            return False
        # "Total" under the list sums the rows above it and is not an invoice.
        first = str(next(iter(cells.values()))).strip(" :")
        number = cells.get(self._columns.get("invoice_number", ""))
        return not (
            _SUM_ROW.fullmatch(first) and (number is None or str(number).strip(" :") == first)
        )

    def _decimal_mark(self, lines: Sequence[SourceLine]) -> str | None:
        kinds = {**HEADER_FIELDS, **{_LINE_COLUMNS[n]: kind for n, kind in LINE_FIELDS.items()}}
        amounts = [
            letter for name, letter in self._columns.items() if kinds[name] in (MONEY, QUANTITY)
        ]
        return detect_decimal_mark(
            value
            for line in lines
            for letter in amounts
            if isinstance(value := (line.cells or {}).get(letter), str)
        )

    def _header_fields(
        self, line: SourceLine, decimal_mark: str | None
    ) -> dict[str, ExtractedField]:
        fields = {
            name: self._field(kind, line, name, decimal_mark)
            for name, kind in HEADER_FIELDS.items()
        }
        if "currency" not in self._columns:
            fields["currency"] = self._currency or self._currency_in_amount(line)
        return fields

    def _line_item(
        self, line: SourceLine, decimal_mark: str | None
    ) -> dict[str, ExtractedField] | None:
        fields = {
            name: self._field(kind, line, _LINE_COLUMNS[name], decimal_mark)
            for name, kind in LINE_FIELDS.items()
        }
        return fields if any(field.text for field in fields.values()) else None

    def _field(
        self, kind: str, line: SourceLine, column_name: str, decimal_mark: str | None
    ) -> ExtractedField:
        letter = self._columns.get(column_name)
        return from_cell(kind, line, letter, decimal_mark) if letter else MISSING

    def _currency_in_titles(self) -> ExtractedField | None:
        """From a column title such as "Total (USD)"."""
        if self._header is None or self._header.cells is None:
            return None
        found: dict[object, ExtractedField] = {}
        for name in ("total", "subtotal", "tax", "line_total", "unit_price"):
            letter = self._columns.get(name, "")
            title = str(self._header.cells.get(letter, ""))
            for text in (*re.findall(r"[(\[]([^)\]]+)[)\]]", title), *re.findall(r"\S+$", title)):
                try:
                    code = parse_currency(text)
                except UnclearValueError:
                    continue
                found.setdefault(
                    code,
                    accept(
                        CURRENCY,
                        text,
                        self._header.source(letter),
                        is_doubtful=False,
                        decimal_mark=None,
                    ),
                )
        if len(found) > 1:
            return uncertain("several_currencies")
        return next(iter(found.values()), None)

    def _currency_in_amount(self, line: SourceLine) -> ExtractedField:
        """From the amount itself, such as "$1,250.00"."""
        for name in ("total", "subtotal", "line_total", "unit_price"):
            letter = self._columns.get(name, "")
            value = (line.cells or {}).get(letter)
            if isinstance(value, str) and (text := re.sub(r"[\d\s.,()+\-−/=]", "", value)):
                return accept(
                    CURRENCY,
                    text,
                    line.source(letter),
                    is_doubtful=False,
                    decimal_mark=None,
                )
        return MISSING


def _add_row(
    invoice: ExtractedInvoice, header: dict[str, ExtractedField], item: dict[str, ExtractedField]
) -> None:
    """Add a line item. Its invoice columns should repeat what the first row says."""
    invoice.line_items.append(item)
    for name, new in header.items():
        old = invoice.fields[name]
        if new.text is None or new.value == old.value:
            continue
        if old.text is None:
            invoice.fields[name] = new
        elif old.reason != "rows_disagree":
            invoice.fields[name] = ExtractedField(
                old.value, FieldState.UNCERTAIN, old.text, "rows_disagree", old.source
            )
