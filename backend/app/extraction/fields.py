"""Builds one checked field from printed text. The only place where a value is accepted."""

import re
from decimal import Decimal

from app.extraction.evidence import EvidenceFinder, SourceLine
from app.extraction.types import (
    CURRENCY,
    DATE,
    IDENTIFIER,
    MISSING,
    MONEY,
    QUANTITY,
    ExtractedField,
    FieldValue,
    Source,
)
from app.extraction.values import UnclearValueError, parse_amount, parse_currency, parse_date
from app.models.enums import FieldState
from app.processing.text import clean_text

_MAX_TEXT = 2000
_MAX_IDENTIFIER = 128
_CELL_ERROR = re.compile(r"#(DIV/0|N/A|NAME|NULL|NUM|REF|VALUE)[!?]?")


def uncertain(reason: str, text: str | None = None, source: Source | None = None) -> ExtractedField:
    return ExtractedField(None, FieldState.UNCERTAIN, text, reason, source)


def accept(
    kind: str,
    text: str,
    source: Source,
    *,
    is_doubtful: bool,
    decimal_mark: str | None,
    number: int | float | None = None,
    doubt: str | None = None,
) -> ExtractedField:
    """Read text that is known to be in the document. doubt says why it may still be wrong."""
    text = " ".join(text.split())
    if len(text) > _MAX_TEXT:
        return uncertain("text_too_long", text[:_MAX_TEXT], source)
    if _CELL_ERROR.fullmatch(text):
        return ExtractedField(None, FieldState.UNREADABLE, text, "cell_error", source)
    try:
        value = _parse(kind, text, number, decimal_mark)
    except UnclearValueError as error:
        return uncertain(error.reason, text, source)
    reason = doubt or ("page_hard_to_read" if is_doubtful else None)
    state = FieldState.UNCERTAIN if reason else FieldState.FOUND
    return ExtractedField(value, state, text, reason, source)


def _parse(
    kind: str, text: str, number: int | float | None, decimal_mark: str | None
) -> FieldValue:
    if kind in (MONEY, QUANTITY):
        if number is not None:
            return Decimal(str(number))
        return parse_amount(text, decimal_mark, allow_unit=kind == QUANTITY)
    if kind == DATE:
        return parse_date(text)
    if kind == CURRENCY:
        return parse_currency(text)
    if kind == IDENTIFIER and len(text) > _MAX_IDENTIFIER:
        raise UnclearValueError("text_too_long")
    return text


def from_answer(
    kind: str,
    status: str,
    text: str | None,
    line_number: int | None,
    finder: EvidenceFinder,
    used: set[tuple[int, str]],
    *,
    decimal_mark: str | None,
    has_doubtful_lines: bool,
) -> ExtractedField:
    """Turn the model's answer for one field into a field that can be trusted."""
    # The stored pages were cleaned the same way. PostgreSQL refuses some of these characters.
    text = clean_text(text or "")
    if not text.strip():
        if status == "missing":
            # On a badly read page, "not there" may only mean "not readable".
            return uncertain("page_hard_to_read") if has_doubtful_lines else MISSING
        if status == "unreadable":
            return ExtractedField(None, FieldState.UNREADABLE, reason="value_not_readable")
        return uncertain("model_not_sure" if status == "uncertain" else "no_value_given")
    evidence = finder.find(text, line_number, kind, used)
    if evidence is None:
        return uncertain("not_in_document", text[:_MAX_TEXT])
    return accept(
        kind,
        text,
        evidence.source,
        is_doubtful=evidence.line.is_doubtful,
        decimal_mark=decimal_mark,
        number=evidence.number,
        doubt=None if status == "found" else "model_not_sure",
    )


def from_cell(kind: str, line: SourceLine, column: str, decimal_mark: str | None) -> ExtractedField:
    """Read a cell whose column is known."""
    value = (line.cells or {}).get(column)
    if value is None or not str(value).strip():
        return MISSING
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    return accept(
        kind,
        str(value),
        line.source(column),
        is_doubtful=line.is_doubtful,
        decimal_mark=decimal_mark,
        number=value if is_number else None,
    )
