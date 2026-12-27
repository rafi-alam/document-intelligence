import zipfile

import pytest

from app.services import file_validation
from app.services.file_validation import (
    InvalidFileError,
    check_extension,
    clean_filename,
    identify_file,
)
from tests.sample_files import workbook


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\me\\bill.pdf", "bill.pdf"),
        ("a\x00b\n.pdf", "ab.pdf"),
        ("", "unnamed"),
        (None, "unnamed"),
        ("x" * 300 + ".pdf", "x" * 251 + ".pdf"),
    ],
)
def test_clean_filename(name, expected):
    assert clean_filename(name) == expected


@pytest.mark.parametrize("name", ["virus.exe", "page.html", "noextension", "a.pdf.zip"])
def test_unsupported_extensions(name):
    with pytest.raises(InvalidFileError) as error:
        check_extension(name)
    assert error.value.code == "unsupported_type"


@pytest.mark.parametrize(
    ("extension", "content", "stored_as"),
    [
        (".pdf", b"%PDF-1.7\n", ".pdf"),
        (".jpeg", b"\xff\xd8\xff\xe0", ".jpg"),
        (".jpg", b"\x89PNG\r\n\x1a\n", ".png"),
        (".tif", b"II*\x00", ".tiff"),
        (".csv", b"a,b\n1,2\n", ".csv"),
        (".csv", "a,b".encode("utf-16"), ".csv"),
    ],
)
def test_contents_decide_the_type(tmp_path, extension, content, stored_as):
    path = tmp_path / "upload"
    path.write_bytes(content)
    assert identify_file(path, extension).extension == stored_as


@pytest.mark.parametrize(
    ("extension", "content", "code"),
    [
        (".pdf", b"MZ\x90\x00 program", "content_mismatch"),
        (".csv", b"%PDF-1.7\n", "content_mismatch"),
        (".csv", b"abc\x00\x01\x02", "content_mismatch"),
        (".xls", b"<html><table>", "content_mismatch"),
        (".xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "password_protected"),
        (".xlsx", b"PK\x03\x04broken", "corrupted_file"),
        (".pdf", b"", "empty_file"),
    ],
)
def test_wrong_contents_are_rejected(tmp_path, extension, content, code):
    path = tmp_path / "upload"
    path.write_bytes(content)
    with pytest.raises(InvalidFileError) as error:
        identify_file(path, extension)
    assert error.value.code == code


def test_xlsx_must_be_a_workbook_of_reasonable_size(tmp_path, monkeypatch):
    path = workbook(tmp_path / "ok.xlsx", {"S": [[1]]})
    assert identify_file(path, ".xlsx").extension == ".xlsx"

    other_zip = tmp_path / "other.xlsx"
    with zipfile.ZipFile(other_zip, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(InvalidFileError):
        identify_file(other_zip, ".xlsx")

    monkeypatch.setattr(file_validation, "_MAX_UNPACKED_BYTES", 100)
    with pytest.raises(InvalidFileError) as error:
        identify_file(path, ".xlsx")
    assert error.value.code == "file_too_large"
