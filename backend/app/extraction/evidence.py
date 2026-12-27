"""Checks that what the model returned is really printed in the document.

This is the guard against invented values: text that cannot be found is never stored as a value.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.extraction.types import CURRENCY, NAME, CellValue, Source, SourcePage

# How far around the cited line the parts of a wrapped name or description may be.
_LINES_BEFORE = 1
_LINES_AFTER = 5
_MAX_QUOTE = 300


@dataclass(frozen=True, slots=True)
class SourceLine:
    page_number: int
    text: str
    is_doubtful: bool = False
    ocr_confidence: float | None = None
    sheet_name: str | None = None
    row: int | None = None
    cells: dict[str, CellValue] | None = None

    def source(self, column: str | None = None) -> Source:
        return Source(
            page_number=self.page_number,
            quote=self.text[:_MAX_QUOTE],
            ocr_confidence=self.ocr_confidence,
            sheet_name=self.sheet_name,
            cell=f"{column}{self.row}" if column else None,
        )


@dataclass(frozen=True, slots=True)
class Evidence:
    line: SourceLine
    column: str | None = None
    # The cell itself when it is a number, which needs no parsing.
    number: int | float | None = None

    @property
    def source(self) -> Source:
        return self.line.source(self.column)


def to_lines(page: SourcePage) -> Iterable[SourceLine]:
    common = (page.is_doubtful, page.ocr_confidence, page.sheet_name)
    if page.table_rows is not None:
        for row in page.table_rows:
            cells = row["cells"]
            text = " | ".join(f"{column}={one_line(value)}" for column, value in cells.items())
            yield SourceLine(page.page_number, text, *common, row=row["row"], cells=cells)
        return
    lines = [line for line in page.content.splitlines() if line.strip()]
    if not lines and page.is_doubtful:
        # Keeps the gap visible, so that a missing field is not taken for a fact.
        lines = ["[This page could not be read]"]
    for line in lines:
        yield SourceLine(page.page_number, line, *common)


def one_line(value: CellValue) -> str:
    return " ".join(str(value).split())


def _simplify(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _contains(text: str, wanted: str, kind: str) -> bool:
    """Both simplified. "250.00" is not found inside "1,250.00", nor "INV-1" inside "INV-10"."""
    if kind == CURRENCY:  # Often printed against the amount, as in "USD1,250".
        before, after = r"(?<![^\W\d])", r"(?![^\W\d])"
        if not wanted[0].isalpha():
            before = ""
        if not wanted[-1].isalpha():
            after = ""
    else:
        before = r"(?<!\w)(?<!\d[.,])" if wanted[0].isalnum() else ""
        after = r"(?!\w)(?![.,]\d)" if wanted[-1].isalnum() else ""
    return re.search(before + re.escape(wanted) + after, text) is not None


class EvidenceFinder:
    """Searches the numbered lines that the model was shown. Line numbers start at 1."""

    def __init__(self, lines: Sequence[SourceLine]) -> None:
        self._lines = lines
        self._simplified = [_simplify(line.text) for line in lines]

    def find(
        self, text: str, line_number: int | None, kind: str, used: set[tuple[int, str]]
    ) -> Evidence | None:
        """Where the text is printed, nearest to the line that the model named.

        used holds the cells already taken by this line item, so that a quantity of 5 and a
        price of 5 point to different cells.
        """
        wanted = _simplify(text)
        if not wanted:
            return None
        cited = min(max(line_number or 1, 1), len(self._lines)) - 1
        for index in sorted(range(len(self._lines)), key=lambda i: abs(i - cited)):
            if _contains(self._simplified[index], wanted, kind) and (
                evidence := self._in_line(index, wanted, kind, used)
            ):
                return evidence
        if kind == NAME and line_number is not None:
            return self._wrapped(wanted, cited)
        return None

    def _in_line(
        self, index: int, wanted: str, kind: str, used: set[tuple[int, str]]
    ) -> Evidence | None:
        line = self._lines[index]
        if line.cells is None:
            return Evidence(line)
        matches = [
            (column, value)
            for column, value in line.cells.items()
            if _contains(_simplify(one_line(value)), wanted, kind)
        ]
        if not matches:
            return None  # The text only matched across the "A=" labels that we added.
        column, value = next((m for m in matches if (index, m[0]) not in used), matches[0])
        used.add((index, column))
        is_number = isinstance(value, int | float) and not isinstance(value, bool)
        return Evidence(line, column, value if is_number else None)

    def _wrapped(self, wanted: str, cited: int) -> Evidence | None:
        """A name or description that runs over several lines, with other columns in between."""
        nearby = self._simplified[max(cited - _LINES_BEFORE, 0) : cited + _LINES_AFTER + 1]
        printed = {word for line in nearby for word in line.split()}
        if all(word in printed for word in wanted.split()):
            return Evidence(self._lines[cited])
        return None
