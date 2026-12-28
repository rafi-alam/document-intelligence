import numpy as np
import pytest
from PIL import Image

from app.processing.image import open_image
from app.processing.types import DocumentError, ReaderOptions
from tests.sample_files import INVOICE_ROWS, invoice_image, poor_scan, save_image

OPTIONS = ReaderOptions(ocr_threads=2)


def read(path):
    with open_image(path, OPTIONS) as reader:
        return list(reader.pages(()))


@pytest.mark.parametrize("name", ["a.jpg", "a.png", "a.tiff"])
def test_image_formats(tmp_path, name):
    [page] = read(save_image(tmp_path / name, invoice_image()))
    for _, value in INVOICE_ROWS:
        assert value in page.content
    assert page.ocr_confidence > 0.8


def test_multi_page_tiff(tmp_path):
    images = [invoice_image(), invoice_image(150)]
    pages = read(save_image(tmp_path / "a.tiff", *images))
    assert [page.page_number for page in pages] == [1, 2]
    assert all("INV-20417" in page.content for page in pages)


def test_poor_scan_is_still_read(tmp_path):
    [page] = read(save_image(tmp_path / "a.png", poor_scan(invoice_image())))
    assert "INV-20417" in page.content
    assert "1,437.50" in page.content


@pytest.mark.parametrize("turns", [1, 2, 3])
def test_turned_scan_is_put_upright(tmp_path, turns):
    # Orientation detection needs a fair amount of text, so fill the page.
    image = invoice_image()
    image[1100:1950] = image[150:1000]
    [page] = read(save_image(tmp_path / "a.png", np.rot90(image, turns)))
    assert "INV-20417" in page.content


@pytest.mark.parametrize("turns", [1, 3])
def test_rows_of_a_sideways_page_stay_together(tmp_path, turns):
    # With this little text the reading of the sideways page looks good by itself.
    [page] = read(save_image(tmp_path / "a.png", np.rot90(invoice_image(), turns)))
    assert "Invoice number\tINV-20417" in page.content
    assert "Total\t1,437.50" in page.content


def test_phone_photo_orientation_tag(tmp_path):
    path = tmp_path / "a.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # Turn 90 degrees clockwise to view.
    Image.fromarray(np.rot90(invoice_image())).save(path, exif=exif)
    [page] = read(path)
    assert "INV-20417" in page.content


def test_unreadable_scribble_is_flagged_not_trusted(tmp_path):
    noise = np.random.default_rng(1).integers(0, 255, (260, 200), dtype=np.uint8)
    [page] = read(save_image(tmp_path / "a.png", noise))
    assert page.requires_review


def test_blank_image(tmp_path):
    [page] = read(save_image(tmp_path / "a.png", np.full((800, 600), 250, dtype=np.uint8)))
    assert page.content == ""
    assert page.warnings[0].code == "blank_page"


def test_transparent_background_counts_as_white(tmp_path):
    rgb = invoice_image()
    ink = (255 - rgb.min(axis=2)).astype(np.uint8)
    rgba = np.dstack([np.zeros_like(rgb), ink])
    [page] = read(save_image(tmp_path / "a.png", rgba))
    assert "INV-20417" in page.content


def test_corrupted_image(tmp_path):
    path = tmp_path / "a.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"broken" * 50)
    with pytest.raises(DocumentError) as error:
        read(path)
    assert error.value.code == "corrupted_file"


def test_truncated_image_is_reported(tmp_path):
    whole = save_image(tmp_path / "whole.jpg", invoice_image()).read_bytes()
    path = tmp_path / "cut.jpg"
    path.write_bytes(whole[: len(whole) // 3])
    [page] = read(path)
    assert page.warnings[0].code == "page_unreadable"
