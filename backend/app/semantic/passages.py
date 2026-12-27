"""Cuts the text of a page into passages that each get their own vector.

An invoice mixes addresses, items and payment terms. One vector for a whole page blurs them, and
short passages found clearly more in a comparison (see docs/search.md).
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

_LONGEST = 400
# A blank line only ends a passage of at least this length, so headings stay with their text.
_SHORTEST = 80


@dataclass(frozen=True, slots=True)
class Passage:
    """content[start:end] is the text."""

    start: int
    end: int


def split_into_passages(content: str) -> list[Passage]:
    """In the order of the text. Together they hold everything except blank space."""
    passages: list[Passage] = []
    start = end = 0  # Of the passage being built. Empty when both are the same.
    after_blank_line = False
    for piece_start, piece_end in _pieces(content):
        if piece_start == piece_end:
            after_blank_line = True
            continue
        is_full = piece_end - start > _LONGEST
        if end > start and (is_full or (after_blank_line and end - start >= _SHORTEST)):
            passages.append(Passage(start, end))
            start = end
        if end == start:
            start = piece_start
        end = piece_end
        after_blank_line = False
    if end > start:
        passages.append(Passage(start, end))
    return passages


def _pieces(content: str) -> Iterator[tuple[int, int]]:
    """Lines without the space around them; a blank one is empty. Long ones are cut at a space."""
    for line in re.finditer(r"[^\n]+|(?<=\n)(?=\n)", content):
        text = line.group()
        start = line.start() + len(text) - len(text.lstrip())
        end = line.start() + len(text.rstrip())
        if end <= start:
            yield line.start(), line.start()
            continue
        while end - start > _LONGEST:
            space = max(content.rfind(mark, start + 1, start + _LONGEST + 1) for mark in " \t")
            cut = space if space > start else start + _LONGEST
            yield start, start + len(content[start:cut].rstrip())
            start = cut
            while content[start].isspace():
                start += 1
        yield start, end
