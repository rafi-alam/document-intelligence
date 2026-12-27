"""Reader for JPG, PNG and TIFF. A TIFF can hold several pages."""

import logging
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.processing import ocr
from app.processing.parallel import run_in_order
from app.processing.types import DocumentError, PageResult, ReaderOptions, ReadWarning

logger = logging.getLogger(__name__)

# A small file can unpack to an enormous picture. This allows A3 at 600 DPI.
_MAX_PIXELS = 100_000_000


class ImageReader:
    def __init__(self, image: Image.Image, options: ReaderOptions) -> None:
        self._image = image
        self._options = options
        self.page_count: int | None = getattr(image, "n_frames", 1)
        self.metadata: dict[str, Any] = {
            "format": image.format,
            "width": image.width,
            "height": image.height,
        }
        self.warnings: list[ReadWarning] = []

    def pages(self, skip: Collection[int]) -> Iterator[PageResult]:
        wanted = (n for n in range(1, (self.page_count or 1) + 1) if n not in skip)
        yield from run_in_order(map(self._prepare, wanted), self._options.ocr_threads)

    def _prepare(self, page_number: int) -> Callable[[], PageResult]:
        try:
            self._image.seek(page_number - 1)
            pixels = _to_gray_array(self._image)
        except DocumentError as error:
            result = ocr.failed_page(page_number, error.message)
            return lambda: result
        except Exception:  # Pillow raises many types for damaged image data.
            logger.warning("Image page failed", extra={"page_number": page_number}, exc_info=True)
            result = ocr.failed_page(page_number, "The image is damaged and could not be read.")
            return lambda: result
        return partial(ocr.read_page, pixels, page_number, self._options)


def _to_gray_array(image: Image.Image) -> np.ndarray:
    if image.width * image.height > _MAX_PIXELS:
        raise DocumentError(
            "image_too_large", f"The image has more than {_MAX_PIXELS // 1_000_000} megapixels."
        )
    # Phones store photos sideways with a note on how to turn them.
    upright = ImageOps.exif_transpose(image)
    if upright.mode.startswith("I;16"):
        # Pillow clips 16-bit gray to white; scale it to 8 bits instead.
        return (np.asarray(upright) >> 8).astype(np.uint8)
    if upright.has_transparency_data:
        # Transparent areas mean white paper, not black.
        rgba = upright.convert("RGBA")
        paper = Image.new("RGBA", rgba.size, "white")
        upright = Image.alpha_composite(paper, rgba)
    return np.array(upright.convert("L"))


@contextmanager
def open_image(path: Path, options: ReaderOptions) -> Iterator[ImageReader]:
    try:
        image = Image.open(path, formats=("JPEG", "PNG", "TIFF"))
    except Image.DecompressionBombError as error:
        raise DocumentError("image_too_large", "The image is too large to process.") from error
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        raise DocumentError(
            "corrupted_file", "The image is damaged and cannot be opened."
        ) from error
    with image:
        reader = ImageReader(image, options)
        if (reader.page_count or 0) > options.max_pages:
            raise DocumentError(
                "too_many_pages", f"The image file has more than {options.max_pages:,} pages."
            )
        yield reader
