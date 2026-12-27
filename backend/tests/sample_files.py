"""Builds small test documents on the fly, so the repository holds no binary files."""

import io
from pathlib import Path

import cv2
import numpy as np
import openpyxl
import pymupdf
import xlwt
from PIL import Image

INVOICE_ROWS = [
    ("Northwind Supplies Ltd", "INVOICE"),
    ("Invoice number", "INV-20417"),
    ("Invoice date", "2026-11-03"),
    ("Customer", "Harbor Coffee"),
    ("Subtotal", "1,250.00"),
    ("Tax", "187.50"),
    ("Total", "1,437.50"),
]

# The fields of an invoice that has nothing wrong with it, and the same as a row of a sheet.
FIELDS = {
    "invoice_number": "INV-20417",
    "invoice_date": "2026-11-03",
    "supplier_name": "Northwind Supplies Ltd",
    "currency": "USD",
    "subtotal": "1,250.00",
    "tax": "187.50",
    "total": "1,437.50",
}
COLUMNS = dict(zip(FIELDS, "ABCDEFG", strict=True))
ROW = ["INV-20417", "2026-11-03", "Northwind Supplies Limited", "USD", 1250, 187.5, 1437.5]


def _draw_invoice(page: pymupdf.Page, rows: list[tuple[str, str]] = INVOICE_ROWS) -> None:
    for index, (label, value) in enumerate(rows):
        y = 90 + index * 40
        page.insert_text((60, y), label, fontsize=14)
        page.insert_text((400, y), value, fontsize=14)


def digital_pdf(
    path: Path,
    pages: int = 1,
    rows: list[tuple[str, str]] = INVOICE_ROWS,
    **save_options: object,
) -> Path:
    with pymupdf.open() as document:
        for number in range(1, pages + 1):
            page = document.new_page()
            _draw_invoice(page, rows)
            page.insert_text((60, 780), f"Page {number} of {pages}", fontsize=10)
        document.save(path, **save_options)
    return path


def invoice_image(dpi: int = 200) -> np.ndarray:
    """The invoice as RGB pixels, like a clean scan."""
    with pymupdf.open() as document:
        page = document.new_page()
        _draw_invoice(page)
        pixmap = page.get_pixmap(dpi=dpi)
        shape = (pixmap.height, pixmap.width, 3)
        return np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(shape).copy()


def poor_scan(image: np.ndarray, angle: float = 4.0) -> np.ndarray:
    """Tilted, unevenly lit, faded and speckled."""
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
    tilted = cv2.warpAffine(image, matrix, (width, height), borderValue=(255, 255, 255))
    faded = 110 + tilted.astype(np.float32) * (145 / 255)
    shadow = np.linspace(1.0, 0.55, width, dtype=np.float32)[None, :, None]
    noise = np.random.default_rng(7).normal(0, 12, image.shape)
    return np.clip(faded * shadow + noise, 0, 255).astype(np.uint8)


def save_image(path: Path, *images: np.ndarray) -> Path:
    first, *rest = [Image.fromarray(image) for image in images]
    options = {"save_all": True, "append_images": rest} if rest else {}
    if path.suffix == ".tiff":
        options["compression"] = "tiff_deflate"
    first.save(path, dpi=(200, 200), **options)
    return path


def scanned_pdf(path: Path, *images: np.ndarray, footer: str | None = None) -> Path:
    with pymupdf.open() as document:
        for image in images:
            page = document.new_page()
            buffer = io.BytesIO()
            Image.fromarray(image).save(buffer, "JPEG", quality=85)
            page.insert_image(page.rect, stream=buffer.getvalue())
            if footer:
                page.insert_text((200, 830), footer, fontsize=8)
        document.save(path)
    return path


def workbook(path: Path, sheets: dict[str, list[list[object]]]) -> Path:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    book.save(path)
    return path


def old_workbook(path: Path, sheets: dict[str, list[list[object]]]) -> Path:
    book = xlwt.Workbook()
    date_style = xlwt.easyxf(num_format_str="yyyy-mm-dd")
    for title, rows in sheets.items():
        sheet = book.add_sheet(title)
        for row_index, row in enumerate(rows):
            for column, value in enumerate(row):
                if hasattr(value, "year"):
                    sheet.write(row_index, column, value, date_style)
                else:
                    sheet.write(row_index, column, value)
    book.save(str(path))
    return path
