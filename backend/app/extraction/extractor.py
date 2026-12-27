"""Entry point: turns the pages of a document into invoices."""

from collections.abc import Iterable, Iterator
from itertools import groupby

from app.extraction.documents import extract_from_text
from app.extraction.sheets import extract_from_sheet
from app.extraction.types import Ask, ExtractedInvoice, SourcePage


def extract_invoices(
    pages: Iterable[SourcePage], ask: Ask, part_characters: int
) -> Iterator[ExtractedInvoice]:
    """Yields each invoice once it is complete, so a long document never has to fit in memory."""
    groups = groupby(pages, key=lambda page: (page.table_rows is not None, page.sheet_name))
    for (is_sheet, _), group in groups:
        extract = extract_from_sheet if is_sheet else extract_from_text
        yield from extract(group, ask, part_characters)
