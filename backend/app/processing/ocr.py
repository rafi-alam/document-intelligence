"""Optical character recognition: image clean-up with OpenCV, reading with Tesseract."""

import logging
import os
import subprocess
from dataclasses import dataclass

import cv2
import numpy as np

from app.models.enums import TextSource
from app.processing.text import Word, words_to_text
from app.processing.types import BLANK_PAGE, PageResult, ReaderOptions, ReadWarning

logger = logging.getLogger(__name__)

# Tesseract reads best when capital letters are 20 to 40 pixels tall, which is about 300 DPI.
_TARGET_LONG_SIDE = 3300
_MIN_LONG_SIDE = 2000
_MAX_UPSCALE = 3.0
# At or above this confidence the first reading is kept without trying a clean-up.
_GOOD_CONFIDENCE = 0.85
_MAX_SKEW_DEGREES = 10.0
# Share of the letters on the page that may stay unread before a reading counts as incomplete.
_MAX_UNREAD_SHARE = 0.1


class OcrError(Exception):
    """Tesseract could not read this page."""


@dataclass(frozen=True)
class OcrReading:
    text: str
    confidence: float
    words: tuple[Word, ...] = ()

    @property
    def word_count(self) -> int:
        return len(self.words)

    @property
    def score(self) -> float:
        """Rewards sure readings and complete ones, so a cleaned image cannot win by losing text."""
        return self.confidence * self.word_count


EMPTY_READING = OcrReading(text="", confidence=0.0)


def _run_tesseract(image: np.ndarray, options: ReaderOptions, *arguments: str) -> str:
    # BMP is uncompressed: PNG encoding a full page costs far more than it saves here.
    encoded, buffer = cv2.imencode(".bmp", image)
    if not encoded:
        raise OcrError("The page image could not be prepared for OCR.")
    try:
        result = subprocess.run(  # noqa: S603  (fixed program, no shell, no user text)
            ["tesseract", "stdin", "stdout", "--dpi", "300", *arguments],  # noqa: S607
            input=buffer.tobytes(),
            capture_output=True,
            timeout=options.ocr_page_timeout_seconds,
            # Pages already run side by side, so one thread for each process is fastest.
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise OcrError("Reading this page took too long.") from error
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip()
        logger.warning("Tesseract failed", extra={"stderr": message[-500:]})
        raise OcrError("The OCR engine could not read this page.")
    return result.stdout.decode("utf-8", errors="replace")


def _read(image: np.ndarray, options: ReaderOptions, page_mode: int = 3) -> OcrReading:
    output = _run_tesseract(
        image, options, "-l", options.ocr_languages, "--psm", str(page_mode), "tsv"
    )
    words: list[Word] = []
    weighted_confidence = 0.0
    characters = 0
    for line in output.splitlines()[1:]:
        columns = line.split("\t", 11)
        if len(columns) != 12 or columns[0] != "5" or not columns[11].strip():
            continue
        left, top, width, height = map(float, columns[6:10])
        text = columns[11].strip()
        words.append(Word(left, top, left + width, top + height, text))
        weighted_confidence += max(float(columns[10]), 0.0) * len(text)
        characters += len(text)
    if not words:
        return EMPTY_READING
    return OcrReading(
        text=words_to_text(words),
        confidence=round(weighted_confidence / characters / 100, 4),
        words=tuple(words),
    )


def _to_gray(image: np.ndarray) -> np.ndarray:
    return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)


def _upscale(gray: np.ndarray) -> np.ndarray:
    long_side = max(gray.shape)
    if long_side >= _MIN_LONG_SIDE:
        return gray
    factor = min(_TARGET_LONG_SIDE / long_side, _MAX_UPSCALE)
    return cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)


def _is_blank(gray: np.ndarray) -> bool:
    """True for an empty sheet, allowing for scanner noise and a few specks."""
    smooth = cv2.medianBlur(gray, 5)
    paper = float(np.median(smooth))
    marked = np.count_nonzero(np.abs(smooth.astype(np.int16) - paper) > 25)
    return marked / smooth.size < 0.0002


def _find_skew(gray: np.ndarray) -> float:
    """Angle, in degrees, that makes text rows most level. Zero when unclear."""
    scale = 800 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(
        small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15
    )

    def sharpness(angle: float) -> float:
        # Level text gives alternating full and empty rows, so neighbouring sums differ most.
        sums = _rotate(ink, angle, background=0).sum(axis=1, dtype=np.float64)
        return float(np.square(np.diff(sums)).sum())

    level = sharpness(0.0)
    coarse = max(np.arange(-_MAX_SKEW_DEGREES, _MAX_SKEW_DEGREES + 0.5, 1.0), key=sharpness)
    best = max(np.arange(coarse - 0.8, coarse + 0.9, 0.2), key=sharpness)
    if abs(best) < 0.3 or sharpness(best) < 1.1 * level:
        return 0.0
    return float(best)


def _rotate(image: np.ndarray, angle: float, background: int = 255) -> np.ndarray:
    height, width = image.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=background,
    )


def _clean_up(gray: np.ndarray) -> np.ndarray:
    """Remove speckle, shadows and uneven lighting, then stretch the contrast."""
    smooth = cv2.medianBlur(gray, 3)
    # The paper without the ink: grow the bright areas, then blur at low resolution.
    small = cv2.resize(smooth, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    paper = cv2.medianBlur(cv2.dilate(small, np.ones((9, 9), np.uint8)), 21)
    paper = cv2.resize(paper, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
    flat = cv2.divide(smooth, paper, scale=255)
    return cv2.normalize(flat, None, 0, 255, cv2.NORM_MINMAX)


def _unread_share(cleaned: np.ndarray, words: tuple[Word, ...]) -> float:
    """Share of letter-sized marks that lie outside every word that was read.

    Confidence only covers the words Tesseract found. A shadow can hide a whole column of
    amounts while the rest reads perfectly, so what was missed has to be checked separately.
    """
    if not words:
        return 1.0
    letter_height = float(np.median([word.height for word in words]))
    ink = (cleaned < 128).astype(np.uint8)
    _, _, stats, centers = cv2.connectedComponentsWithStats(ink, connectivity=8)
    heights = stats[1:, cv2.CC_STAT_HEIGHT]
    widths = stats[1:, cv2.CC_STAT_WIDTH]
    is_letter = (
        (heights > 0.5 * letter_height)
        & (heights < 2.0 * letter_height)
        & (widths > 0.1 * letter_height)
        & (widths < 3.0 * letter_height)
    )
    letters = centers[1:][is_letter].astype(int)
    if not len(letters):
        return 0.0
    covered = np.zeros(cleaned.shape, dtype=bool)
    margin = int(letter_height * 0.25)
    for word in words:
        top, left = max(int(word.y0) - margin, 0), max(int(word.x0) - margin, 0)
        covered[top : int(word.y1) + margin, left : int(word.x1) + margin] = True
    return float(1 - covered[letters[:, 1], letters[:, 0]].mean())


def _find_quarter_turn(gray: np.ndarray, options: ReaderOptions) -> int:
    """Clockwise turn (0, 90, 180 or 270) that puts the page upright. Zero when unclear."""
    try:
        output = _run_tesseract(gray, options, "--psm", "0")
    except OcrError:
        return 0  # Too little text to tell.
    values = dict(line.split(":", 1) for line in output.splitlines() if ":" in line)
    try:
        if float(values["Orientation confidence"]) < 1.0:
            return 0
        return int(values["Rotate"]) % 360
    except (KeyError, ValueError):
        return 0


def _is_sideways(words: tuple[Word, ...]) -> bool:
    """Tesseract can read text that runs up or down the page, but the rows are then lost.

    Words of three or more letters are wider than tall, unless they stand on their side.
    """
    long_words = [word for word in words if len(word.text) >= 3]
    upright = sum(word.x1 - word.x0 >= word.height for word in long_words)
    return len(long_words) >= 5 and upright < len(long_words) / 2


_TURNS = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


def read_image(image: np.ndarray, options: ReaderOptions) -> tuple[OcrReading, float]:
    """Read an RGB or grayscale page image. Returns the reading and the share left unread.

    Clean pages take one pass. Only a poor or incomplete reading pays for the slower repairs,
    and the best reading wins.
    """
    gray = _level(_upscale(_to_gray(image)))
    cleaned = _clean_up(gray)
    best = _read(gray, options)
    is_sideways = _is_sideways(best.words)
    if not is_sideways and _is_good(best, unread := _unread_share(cleaned, best.words)):
        return best, unread

    turn = _find_quarter_turn(gray, options)
    if turn or is_sideways:
        # The first reading was of sideways or upside-down text, so it is not worth keeping.
        # Where the direction is unclear, both ways are tried.
        turned = [_level(cv2.rotate(gray, _TURNS[t])) for t in ([turn] if turn else [90, 270])]
        readings = [_read(image, options) for image in turned]
        best = max(readings, key=lambda reading: reading.score)
        gray = turned[readings.index(best)]
        cleaned = _clean_up(gray)
        if _is_good(best, unread := _unread_share(cleaned, best.words)):
            return best, unread

    best = max(best, _read(cleaned, options), key=lambda reading: reading.score)
    unread = _unread_share(cleaned, best.words)
    if best.confidence < options.ocr_review_confidence or unread > _MAX_UNREAD_SHARE:
        # Sparse mode finds scattered text that page layout analysis gave up on.
        best = max(best, _read(cleaned, options, page_mode=11), key=lambda reading: reading.score)
        unread = _unread_share(cleaned, best.words)
    return best, unread


def _is_good(reading: OcrReading, unread: float) -> bool:
    return reading.confidence >= _GOOD_CONFIDENCE and unread <= _MAX_UNREAD_SHARE


def _level(gray: np.ndarray) -> np.ndarray:
    skew = _find_skew(gray)
    return _rotate(gray, skew) if skew else gray


def read_page(image: np.ndarray, page_number: int, options: ReaderOptions) -> PageResult:
    """OCR one page. A page that fails is reported, not raised, so the others still count."""
    try:
        if _is_blank(_to_gray(image)):
            return PageResult(page_number, TextSource.OCR, content="", warnings=[BLANK_PAGE])
        reading, unread = read_image(image, options)
    except (OcrError, cv2.error) as error:
        message = str(error) if isinstance(error, OcrError) else "The page image is damaged."
        return failed_page(page_number, message)

    result = PageResult(
        page_number=page_number,
        text_source=TextSource.OCR,
        content=reading.text,
        ocr_confidence=reading.confidence if reading.word_count else None,
    )
    if not reading.word_count:
        result.warnings.append(ReadWarning("no_text_found", "No text was found on this page."))
        return result
    if reading.confidence < options.ocr_review_confidence:
        result.warnings.append(
            ReadWarning(
                "low_ocr_confidence",
                f"The text is uncertain (confidence {reading.confidence:.0%}). Check it by eye.",
            )
        )
    if unread > _MAX_UNREAD_SHARE:
        result.warnings.append(
            ReadWarning(
                "text_may_be_missing",
                f"About {unread:.0%} of the marks on this page could not be read as text.",
            )
        )
    return result


def failed_page(page_number: int, message: str) -> PageResult:
    return PageResult(
        page_number=page_number,
        text_source=TextSource.OCR,
        content="",
        warnings=[ReadWarning("page_unreadable", message)],
    )
