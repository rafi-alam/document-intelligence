"""Checks an uploaded file by its contents, not only by its name."""

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.models.enums import FileType

MAX_FILENAME_LENGTH = 255
# An XLSX is a zip. A small one can unpack to gigabytes, so check before opening it.
_MAX_UNPACKED_BYTES = 1024 * 1024 * 1024
_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}

SUPPORTED_EXTENSIONS = (
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".xlsx",
    ".xls",
    ".csv",
)


class InvalidFileError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class FileKind:
    file_type: FileType
    mime_type: str
    extension: str


PDF = FileKind(FileType.PDF, "application/pdf", ".pdf")
JPEG = FileKind(FileType.IMAGE, "image/jpeg", ".jpg")
PNG = FileKind(FileType.IMAGE, "image/png", ".png")
TIFF = FileKind(FileType.IMAGE, "image/tiff", ".tiff")
XLSX = FileKind(
    FileType.SPREADSHEET,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xlsx",
)
XLS = FileKind(FileType.SPREADSHEET, "application/vnd.ms-excel", ".xls")
CSV = FileKind(FileType.CSV, "text/csv", ".csv")


def clean_filename(name: str | None) -> str:
    """The name to show people. It is never used as a path on disk."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = "".join(character for character in base if character.isprintable()).strip()
    if len(base) > MAX_FILENAME_LENGTH:
        suffix = Path(base).suffix[:16]
        base = base[: MAX_FILENAME_LENGTH - len(suffix)] + suffix
    return base or "unnamed"


def check_extension(filename: str) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise InvalidFileError(
            "unsupported_type",
            "This file type is not supported. Use PDF, JPG, PNG, TIFF, XLSX, XLS or CSV.",
        )
    return extension


def identify_file(path: Path, extension: str) -> FileKind:
    """Return what the file really is, or raise when it does not match its extension."""
    with path.open("rb") as file:
        head = file.read(64 * 1024)
    if not head.strip():
        raise InvalidFileError("empty_file", "The file is empty.")

    kind = _kind_from_signature(head)
    # Pictures are often saved under another picture type's name, which does no harm.
    if extension in _IMAGE_EXTENSIONS and kind in (JPEG, PNG, TIFF):
        return kind
    if extension == ".pdf" and kind == PDF:
        return PDF
    if extension == ".xls" and kind == XLS:
        return XLS
    if extension == ".xlsx":
        if kind == XLS:
            raise InvalidFileError(
                "password_protected",
                "The workbook needs a password, or is an old .xls file with the wrong name. "
                "Save it as a normal .xlsx file and upload it again.",
            )
        if head.startswith(b"PK"):
            _check_xlsx(path)
            return XLSX
    if extension == ".csv" and kind is None and not head.startswith(b"PK") and _is_text(head):
        return CSV
    raise InvalidFileError(
        "content_mismatch",
        f"The contents are not a valid {extension} file. It may be damaged or renamed.",
    )


def _kind_from_signature(head: bytes) -> FileKind | None:
    # The PDF format allows other bytes before the header.
    if b"%PDF-" in head[:1024]:
        return PDF
    if head.startswith(b"\xff\xd8\xff"):
        return JPEG
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if head.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")):
        return TIFF
    if head.startswith(_OLE_SIGNATURE):
        return XLS
    return None


def _check_xlsx(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            unpacked = sum(entry.file_size for entry in archive.infolist())
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError) as error:
        raise InvalidFileError(
            "corrupted_file", "The workbook is damaged and cannot be opened."
        ) from error
    if "[Content_Types].xml" not in names or not any(name.startswith("xl/") for name in names):
        raise InvalidFileError("content_mismatch", "The file is not an Excel workbook.")
    if unpacked > _MAX_UNPACKED_BYTES:
        raise InvalidFileError("file_too_large", "The workbook is too large once unpacked.")


def _is_text(head: bytes) -> bool:
    has_utf16_mark = head.startswith((b"\xff\xfe", b"\xfe\xff"))
    return has_utf16_mark or b"\x00" not in head
