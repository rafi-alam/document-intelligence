"""Finds invoices in text: PDFs, images, and sheets laid out like a printed invoice.

Long documents are sent in parts. An invoice that runs over the end of a part is put together
again from its pieces.
"""

from collections.abc import Iterable, Iterator

from app.extraction.answers import InvoiceAnswer, InvoicesAnswer
from app.extraction.errors import LlmTooLongError
from app.extraction.evidence import EvidenceFinder, SourceLine, to_lines
from app.extraction.fields import from_answer
from app.extraction.prompts import invoices_prompt
from app.extraction.types import (
    HEADER_FIELDS,
    LINE_FIELDS,
    MONEY,
    Ask,
    ExtractedField,
    ExtractedInvoice,
    SourcePage,
)
from app.extraction.values import detect_decimal_mark
from app.models.enums import FieldState

# Below this, splitting a refused part again would not help.
_FEWEST_LINES = 8


def extract_from_text(
    pages: Iterable[SourcePage], ask: Ask, part_characters: int
) -> Iterator[ExtractedInvoice]:
    reader = _PartReader(ask)
    for part in _parts(pages, part_characters):
        yield from reader.read(part)
    if reader.unfinished:
        yield reader.unfinished


def _parts(pages: Iterable[SourcePage], limit: int) -> Iterator[list[SourceLine]]:
    """Group whole pages up to the limit. Only a page over the limit by itself is cut."""
    part: list[SourceLine] = []
    size = 0
    for page in pages:
        lines = list(to_lines(page))
        page_size = sum(len(line.text) for line in lines)
        if part and size + page_size > limit:
            yield part
            part, size = [], 0
        for line in lines:
            if part and size + len(line.text) > limit:
                yield part
                part, size = [], 0
            part.append(line)
            size += len(line.text)
    if part:
        yield part


def _number_lines(lines: list[SourceLine]) -> str:
    output: list[str] = []
    page_number = None
    for number, line in enumerate(lines, start=1):
        if line.page_number != page_number:
            page_number = line.page_number
            sheet = f", sheet {line.sheet_name}" if line.sheet_name else ""
            output.append(f"--- Page {page_number}{sheet} ---")
        output.append(f"{number}| {line.text}")
    return "\n".join(output)


class _PartReader:
    """Reads parts in order. unfinished is the last invoice, which the next part may continue."""

    def __init__(self, ask: Ask) -> None:
        self._ask = ask
        self.unfinished: ExtractedInvoice | None = None

    def read(self, lines: list[SourceLine]) -> Iterator[ExtractedInvoice]:
        prompt = invoices_prompt(_number_lines(lines), _describe(self.unfinished))
        try:
            answer = self._ask(prompt, InvoicesAnswer)
        except LlmTooLongError:
            if len(lines) < _FEWEST_LINES:
                raise
            middle = len(lines) // 2
            yield from self.read(lines[:middle])
            yield from self.read(lines[middle:])
            return

        finder = EvidenceFinder(lines)
        decimal_mark = detect_decimal_mark(line.text for line in lines)
        has_doubtful_lines = any(line.is_doubtful for line in lines)
        for index, invoice_answer in enumerate(answer.invoices):
            invoice = _check(invoice_answer, finder, decimal_mark, has_doubtful_lines)
            if self.unfinished is None:
                self.unfinished = invoice
            elif index == 0 and _continues(self.unfinished, invoice, invoice_answer):
                self.unfinished = _join(self.unfinished, invoice)
            else:
                yield self.unfinished
                self.unfinished = invoice


def _describe(invoice: ExtractedInvoice | None) -> str | None:
    if invoice is None:
        return None
    number = invoice.fields["invoice_number"].value
    supplier = invoice.fields["supplier_name"].value
    return f"invoice number {number or 'unknown'} from {supplier or 'an unknown supplier'}"


def _check(
    answer: InvoiceAnswer,
    finder: EvidenceFinder,
    decimal_mark: str | None,
    has_doubtful_lines: bool,
) -> ExtractedInvoice:
    header: dict[str, ExtractedField] = {}
    for name, kind in HEADER_FIELDS.items():
        field = getattr(answer, name)
        header[name] = from_answer(
            kind,
            field.status,
            field.text,
            field.line,
            finder,
            set(),
            decimal_mark=decimal_mark,
            has_doubtful_lines=has_doubtful_lines,
        )
    items = []
    for item in answer.line_items:
        used: set[tuple[int, str]] = set()
        fields = {
            name: from_answer(
                kind,
                _item_status(getattr(item, name), item.is_uncertain),
                getattr(item, name),
                item.line,
                finder,
                used,
                decimal_mark=decimal_mark,
                has_doubtful_lines=False,  # Whether a column is missing is clear from others.
            )
            for name, kind in LINE_FIELDS.items()
        }
        if any(field.text for field in fields.values()):
            items.append(fields)
    return ExtractedInvoice(header, items)


def _item_status(text: str | None, is_uncertain: bool) -> str:
    if text is None or not text.strip():
        return "missing"
    return "uncertain" if is_uncertain else "found"


def _continues(
    previous: ExtractedInvoice, invoice: ExtractedInvoice, answer: InvoiceAnswer
) -> bool:
    """Whether the first invoice of a part is the rest of the one before it."""
    old, new = previous.fields["invoice_number"].value, invoice.fields["invoice_number"].value
    if old is not None and new is not None:
        same_number = str(old).casefold() == str(new).casefold()
        # A second copy of a finished invoice stays separate, so that it is seen as a duplicate.
        is_open = previous.fields["total"].value is None
        return same_number and (answer.continues_previous or is_open)
    return answer.continues_previous


_RANK = {
    FieldState.FOUND: 3,
    FieldState.UNCERTAIN: 2,
    FieldState.UNREADABLE: 1,
    FieldState.MISSING: 0,
}


def _join(first: ExtractedInvoice, second: ExtractedInvoice) -> ExtractedInvoice:
    return ExtractedInvoice(
        {
            name: _join_field(kind, first.fields[name], second.fields[name])
            for name, kind in HEADER_FIELDS.items()
        },
        first.line_items + second.line_items,
    )


def _join_field(kind: str, first: ExtractedField, second: ExtractedField) -> ExtractedField:
    if first.value is not None and second.value is not None:
        if first.value == second.value:
            return first if first.state == FieldState.FOUND else second
        # Amounts are final on the last page; names and dates are printed on the first.
        kept = second if kind == MONEY else first
        return ExtractedField(
            kept.value, FieldState.UNCERTAIN, kept.text, "different_values_in_parts", kept.source
        )
    return max(first, second, key=lambda f: (f.value is not None, _RANK[f.state]))
