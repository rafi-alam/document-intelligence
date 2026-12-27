import pymupdf
import pytest

from app.models.enums import TextSource
from app.processing.pdf import open_pdf
from app.processing.types import DocumentError, ReaderOptions
from tests.sample_files import digital_pdf, invoice_image, scanned_pdf

OPTIONS = ReaderOptions(ocr_threads=2)


def read(path, options=OPTIONS, skip=()):
    with open_pdf(path, options) as reader:
        return list(reader.pages(skip)), reader


def test_digital_pdf_uses_its_own_text(tmp_path):
    pages, reader = read(digital_pdf(tmp_path / "a.pdf"))
    assert reader.page_count == 1
    assert pages[0].text_source == TextSource.DIGITAL
    assert pages[0].ocr_confidence is None
    assert "Total\t1,437.50" in pages[0].content
    assert not pages[0].requires_review


def test_scanned_pdf_uses_ocr(tmp_path):
    pages, _ = read(scanned_pdf(tmp_path / "a.pdf", invoice_image()))
    assert pages[0].text_source == TextSource.OCR
    assert pages[0].ocr_confidence > 0.8
    assert "INV-20417" in pages[0].content
    assert "Total\t1,437.50" in pages[0].content


def test_a_scan_with_a_digital_footer_still_uses_ocr(tmp_path):
    path = scanned_pdf(tmp_path / "a.pdf", invoice_image(), footer="Scanned with an app")
    pages, _ = read(path)
    assert pages[0].text_source == TextSource.OCR
    assert "INV-20417" in pages[0].content


def test_hidden_scanner_text_is_labelled(tmp_path):
    path = tmp_path / "a.pdf"
    with pymupdf.open(scanned_pdf(tmp_path / "scan.pdf", invoice_image())) as document:
        for line in range(20):
            document[0].insert_text((50, 60 + line * 15), "hidden scanner text", render_mode=3)
        document.save(path)
    pages, _ = read(path)
    assert pages[0].text_source == TextSource.EMBEDDED_OCR


def test_mixed_pdf_decides_page_by_page(tmp_path):
    path = tmp_path / "mixed.pdf"
    with (
        pymupdf.open(digital_pdf(tmp_path / "d.pdf")) as document,
        pymupdf.open(scanned_pdf(tmp_path / "s.pdf", invoice_image())) as scan,
    ):
        document.insert_pdf(scan)
        document.new_page()
        document.save(path)
    pages, _ = read(path)
    assert [page.page_number for page in pages] == [1, 2, 3]
    assert [page.text_source for page in pages[:2]] == [TextSource.DIGITAL, TextSource.OCR]
    assert pages[2].warnings[0].code == "blank_page"
    assert not pages[2].requires_review


def test_rotated_page_reads_in_order(tmp_path):
    path = tmp_path / "r.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.set_rotation(90)
        for text, point in (("Total", (60, 100)), ("99.00", (400, 100))):
            page.insert_text(pymupdf.Point(point) * page.derotation_matrix, text, rotate=90)
        document.save(path)
    pages, _ = read(path)
    assert pages[0].content == "Total\t99.00"


def test_stored_pages_are_skipped(tmp_path):
    pages, _ = read(digital_pdf(tmp_path / "a.pdf", pages=5), skip={1, 2, 4})
    assert [page.page_number for page in pages] == [3, 5]


def test_thousand_pages(tmp_path):
    pages, reader = read(digital_pdf(tmp_path / "big.pdf", pages=1000))
    assert reader.page_count == len(pages) == 1000
    assert "Page 1000 of 1000" in pages[-1].content


def test_password_protected_pdf(tmp_path):
    path = digital_pdf(
        tmp_path / "a.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"
    )
    with pytest.raises(DocumentError) as error:
        read(path)
    assert error.value.code == "password_protected"


def test_corrupted_pdf(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(b"%PDF-1.7\n" + b"\x01\x02garbage" * 200)
    with pytest.raises(DocumentError) as error:
        read(path)
    assert error.value.code == "corrupted_file"


def test_truncated_pdf_is_repaired_with_a_warning(tmp_path):
    whole = digital_pdf(tmp_path / "whole.pdf", pages=5).read_bytes()
    path = tmp_path / "cut.pdf"
    path.write_bytes(whole[: whole.rindex(b"xref")])
    pages, reader = read(path)
    assert pages
    assert [warning.code for warning in reader.warnings] == ["file_repaired"]


def test_page_limit(tmp_path):
    with pytest.raises(DocumentError) as error:
        read(digital_pdf(tmp_path / "a.pdf", pages=3), ReaderOptions(max_pages=2))
    assert error.value.code == "too_many_pages"
