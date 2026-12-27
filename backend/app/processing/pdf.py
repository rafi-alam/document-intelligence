"""PDF reader. Decides page by page between the text in the file and OCR."""

import logging
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf

from app.models.enums import TextSource
from app.processing import ocr
from app.processing.parallel import run_in_order
from app.processing.text import Word, clean_text, words_to_text
from app.processing.types import BLANK_PAGE, DocumentError, PageResult, ReaderOptions, ReadWarning

logger = logging.getLogger(__name__)

# Damaged files are common input here; the warnings go in the results, not on the console.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

_POINTS_PER_INCH = 72
_MAX_RENDER_PIXELS = 40_000_000
# A page with an image over at least this share of its area may be a scan.
_SCAN_COVERAGE = 0.5
# On such a page, less text than this is a stamp or footer, not the content.
_MIN_TEXT_OVER_SCAN = 200
_INVISIBLE_TEXT = 3


class PdfReader:
    def __init__(self, document: pymupdf.Document, options: ReaderOptions) -> None:
        self._document = document
        self._options = options
        self.page_count: int | None = document.page_count
        self.metadata: dict[str, Any] = {
            key: clean_text(value) for key, value in (document.metadata or {}).items() if value
        }
        self.warnings: list[ReadWarning] = []
        if document.is_repaired:
            self.warnings.append(
                ReadWarning(
                    "file_repaired",
                    "The PDF is damaged and was repaired for reading. Some content may be missing.",
                )
            )

    def pages(self, skip: Collection[int]) -> Iterator[PageResult]:
        wanted = (n for n in range(1, self._document.page_count + 1) if n not in skip)
        yield from run_in_order(map(self._prepare, wanted), self._options.ocr_threads)

    def _prepare(self, page_number: int) -> Callable[[], PageResult]:
        """Do the PyMuPDF part, which must stay on one thread, and return the rest as a task."""
        try:
            page = self._document[page_number - 1]
            result = _read_digital_text(page, page_number)
            if result is not None:
                return lambda: result
            image = _render(page, self._options.ocr_dpi)
        except Exception:  # MuPDF raises many types for damaged pages.
            logger.warning("PDF page failed", extra={"page_number": page_number}, exc_info=True)
            result = ocr.failed_page(page_number, "This page is damaged and could not be opened.")
            return lambda: result
        return partial(ocr.read_page, image, page_number, self._options)


def _read_digital_text(page: pymupdf.Page, page_number: int) -> PageResult | None:
    """The page's own text, or None when the page needs OCR."""
    matrix = page.rotation_matrix
    words = [
        Word(*(pymupdf.Rect(word[:4]) * matrix), text=word[4]) for word in page.get_text("words")
    ]
    text = "".join(word.text for word in words)
    source = TextSource.DIGITAL

    if not text:
        has_content = bool(page.get_images() or page.get_drawings() or page.first_annot)
        if has_content:
            return None
        return PageResult(
            page_number=page_number,
            text_source=source,
            content="",
            warnings=[BLANK_PAGE],
        )
    if _is_garbled(text):
        return None
    if _image_coverage(page) >= _SCAN_COVERAGE:
        if len(text) < _MIN_TEXT_OVER_SCAN:
            return None
        if _is_mostly_invisible(page):
            source = TextSource.EMBEDDED_OCR
    return PageResult(page_number=page_number, text_source=source, content=words_to_text(words))


def _is_garbled(text: str) -> bool:
    """True when fonts lack a character map, so the text is symbols instead of letters."""
    bad = sum(1 for c in text if c == "\ufffd" or "\ue000" <= c <= "\uf8ff" or ord(c) < 32)
    return bad / len(text) > 0.2


def _image_coverage(page: pymupdf.Page) -> float:
    page_area = abs(page.rect)
    if not page_area:
        return 0.0
    # Some scanners cut a page into strips, so add the images up.
    covered = sum(abs(pymupdf.Rect(image["bbox"]) & page.rect) for image in page.get_image_info())
    return min(covered / page_area, 1.0)


def _is_mostly_invisible(page: pymupdf.Page) -> bool:
    spans = page.get_texttrace()
    total = sum(len(span["chars"]) for span in spans)
    invisible = sum(len(span["chars"]) for span in spans if span["type"] == _INVISIBLE_TEXT)
    return total > 0 and invisible / total > 0.5


def _render(page: pymupdf.Page, dpi: int) -> np.ndarray:
    """Draw the page in grayscale, with fewer pixels when the page size is extreme."""
    scale = dpi / _POINTS_PER_INCH
    pixels = page.rect.width * page.rect.height * scale**2
    if pixels > _MAX_RENDER_PIXELS:
        scale *= (_MAX_RENDER_PIXELS / pixels) ** 0.5
    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False
    )
    return (
        np.frombuffer(pixmap.samples, dtype=np.uint8)
        .reshape(pixmap.height, pixmap.stride)[:, : pixmap.width]
        .copy()
    )


@contextmanager
def open_pdf(path: Path, options: ReaderOptions) -> Iterator[PdfReader]:
    try:
        document = pymupdf.open(path, filetype="pdf")
    except Exception as error:
        raise DocumentError("corrupted_file", "The PDF is damaged and cannot be opened.") from error
    with document:
        if document.needs_pass:
            raise DocumentError(
                "password_protected",
                "The PDF needs a password. Remove the password and upload it again.",
            )
        if document.page_count == 0:
            raise DocumentError("corrupted_file", "The PDF has no readable pages.")
        if document.page_count > options.max_pages:
            raise DocumentError(
                "too_many_pages",
                f"The PDF has {document.page_count:,} pages. The limit is {options.max_pages:,}.",
            )
        yield PdfReader(document, options)
