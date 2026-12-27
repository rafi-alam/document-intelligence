"""Chooses the reader for a stored file."""

from contextlib import AbstractContextManager
from pathlib import Path

from app.processing.image import open_image
from app.processing.pdf import open_pdf
from app.processing.spreadsheet import open_csv, open_xls, open_xlsx
from app.processing.types import OpenReader, Reader, ReaderOptions

_READERS: dict[str, OpenReader] = {
    ".pdf": open_pdf,
    ".jpg": open_image,
    ".png": open_image,
    ".tiff": open_image,
    ".xlsx": open_xlsx,
    ".xls": open_xls,
    ".csv": open_csv,
}


def open_reader(path: Path, options: ReaderOptions) -> AbstractContextManager[Reader]:
    """Open a stored file. Its extension was set from the contents when it was uploaded."""
    return _READERS[path.suffix](path, options)
