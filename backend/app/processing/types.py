"""Shapes shared by all readers.

A reader opens one file and yields its pages. It knows nothing about the database or the job
queue, so each one can be tested with a file alone.
"""

from collections.abc import Collection, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from app.models.enums import TextSource


class DocumentError(Exception):
    """The file itself is the problem, so trying again would not help."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ReadWarning:
    code: str
    message: str
    requires_review: bool = True

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


BLANK_PAGE = ReadWarning("blank_page", "This page is blank.", requires_review=False)


@dataclass
class PageResult:
    page_number: int
    text_source: TextSource
    content: str
    ocr_confidence: float | None = None
    sheet_name: str | None = None
    table_rows: list[dict[str, Any]] | None = None
    warnings: list[ReadWarning] = field(default_factory=list)

    @property
    def requires_review(self) -> bool:
        return any(warning.requires_review for warning in self.warnings)


class Reader(Protocol):
    """An open document. page_count is None when it is only known at the end."""

    page_count: int | None
    metadata: dict[str, Any]
    warnings: list[ReadWarning]

    def pages(self, skip: Collection[int]) -> Iterator[PageResult]:
        """Yield pages in order, leaving out the numbers in skip (already stored)."""
        ...


@dataclass(frozen=True)
class ReaderOptions:
    ocr_languages: str = "eng"
    ocr_threads: int = 4
    ocr_dpi: int = 300
    ocr_page_timeout_seconds: int = 60
    ocr_review_confidence: float = 0.75
    max_pages: int = 5000
    max_spreadsheet_rows: int = 500_000


class OpenReader(Protocol):
    def __call__(self, path: Path, options: ReaderOptions) -> AbstractContextManager[Reader]: ...
