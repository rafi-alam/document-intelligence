"""Text helpers shared by the PDF and OCR readers."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import median
from typing import Any

# PostgreSQL cannot store NUL, and other control characters are only noise. So are invisible
# spaces and soft hyphens, which would break searches for the words that contain them. The
# zero-width joiners (200c, 200d) stay: Bengali and other scripts need them. A language model can
# return one of \x80 to \x9f in place of a printed sign such as the pound.
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u200b\u2060\ufeff]")
# Unpaired surrogates cannot be encoded as UTF-8.
_SURROGATES = re.compile(r"[\ud800-\udfff]")


def clean_text(value: str) -> str:
    return _SURROGATES.sub("\ufffd", _CONTROL_CHARACTERS.sub("", value))


def clean_json(value: Any) -> Any:
    """Apply clean_text to every string inside a JSON value."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, dict):
        return {clean_text(str(key)): clean_json(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [clean_json(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def middle(self) -> float:
        return (self.y0 + self.y1) / 2


def words_to_text(words: Iterable[Word]) -> str:
    """Rebuild text row by row, as a person reads an invoice.

    PDF and OCR engines group text into blocks, which separates a label from the amount printed
    at the other end of the same row. Here words at the same height share a line, and a wide gap
    becomes a tab, so "Total" and "1,500.00" stay together.
    """
    remaining = sorted((word for word in words if word.text.strip()), key=lambda w: w.middle)
    if not remaining:
        return ""

    rows: list[list[Word]] = []
    row_middle = 0.0
    for word in remaining:
        if rows:
            row_height = median(w.height for w in rows[-1])
            if abs(word.middle - row_middle) <= 0.5 * min(row_height, word.height):
                rows[-1].append(word)
                row_middle += (word.middle - row_middle) / len(rows[-1])
                continue
        rows.append([word])
        row_middle = word.middle

    lines: list[str] = []
    typical_height = median(word.height for word in remaining)
    previous_bottom: float | None = None
    for row in rows:
        row.sort(key=lambda w: w.x0)
        if previous_bottom is not None and min(w.y0 for w in row) - previous_bottom > (
            1.2 * typical_height
        ):
            lines.append("")
        parts = [row[0].text]
        for left, right in zip(row, row[1:], strict=False):
            wide_gap = right.x0 - left.x1 > 1.2 * max(left.height, right.height)
            parts.append("\t" if wide_gap else " ")
            parts.append(right.text)
        lines.append("".join(parts))
        previous_bottom = max(w.y1 for w in row)
    return clean_text("\n".join(lines))
