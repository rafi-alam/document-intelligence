import pytest

from tests.fake_model import invoices
from tests.sample_files import ROW, digital_pdf

API = "/api/v1"


@pytest.fixture
def llm_enabled():
    return True


@pytest.fixture
def find(client):
    """The names of the files that a search finds."""

    def get(**params):
        response = client.get(f"{API}/documents", params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["total"] == len(body["items"])
        return sorted(item["original_filename"] for item in body["items"])

    return get


@pytest.fixture
def three_documents(add_pdf, add_list):
    add_pdf("first.pdf")
    add_pdf(
        "second.pdf",
        invoice_number="BC/77-001",
        supplier_name="Bean 100% Company",
        invoice_date="2026-12-01",
        total="1,473.50",
    )
    add_list(["INV-20500", "2026-10-05", "Third Supplier", "USD", 10, 1, 11], name="list.xlsx")


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("northwind", ["first.pdf"]),
        ("NORTHW supp", ["first.pdf"]),  # Beginnings of words, all on one page.
        ("INV-20417", ["first.pdf"]),
        ("20417", ["first.pdf"]),
        ("INV-20", ["first.pdf", "list.xlsx"]),
        ("1,473.50", ["second.pdf"]),
        ("northwind bean", []),
        ("orthwind", []),
        ("second", ["second.pdf"]),  # The file name.
        ("third", ["list.xlsx"]),
        ("  ", ["first.pdf", "list.xlsx", "second.pdf"]),
        ("a\x00b' | !& <-> :* \\", []),
    ],
)
def test_keywords(three_documents, find, q, expected):
    assert find(q=q) == expected


def test_matches_show_where(three_documents, client):
    [item] = client.get(f"{API}/documents", params={"q": "bean company"}).json()["items"]
    [match] = item["matches"]
    assert match["page_number"] == 1
    assert "Bean 100% Company" in match["snippet"]
    assert client.get(f"{API}/documents").json()["items"][0]["matches"] == []


def test_words_have_to_share_a_page_and_three_pages_are_shown(
    tmp_path, client, upload, run_jobs, model
):
    model.answer = lambda prompt: invoices()
    upload(digital_pdf(tmp_path / "long.pdf", pages=5))
    run_jobs()
    [item] = client.get(f"{API}/documents", params={"q": "harbor"}).json()["items"]
    assert [match["page_number"] for match in item["matches"]] == [1, 2, 3]
    [item] = client.get(f"{API}/documents", params={"q": "page 4 harbor"}).json()["items"]
    assert [match["page_number"] for match in item["matches"]] == [4]


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"invoice_number": "inv-20"}, ["first.pdf", "list.xlsx"]),
        ({"supplier": "bean 100%"}, ["second.pdf"]),
        ({"supplier": "%"}, ["second.pdf"]),
        ({"date_from": "2026-11-03"}, ["first.pdf", "second.pdf"]),
        ({"date_from": "2026-10-05", "date_to": "2026-11-03"}, ["first.pdf", "list.xlsx"]),
        ({"validation_status": "invalid"}, ["second.pdf"]),
        ({"validation_status": "valid", "supplier": "bean"}, []),
        ({"file_type": "spreadsheet"}, ["list.xlsx"]),
        ({"status": "completed", "q": "northwind"}, ["first.pdf"]),
        ({"status": "needs_review"}, ["second.pdf"]),
    ],
)
def test_filters(three_documents, find, filters, expected):
    assert find(**filters) == expected


def test_filters_apply_to_one_invoice(add_list, find):
    other = ["INV-2", "2026-01-01", "Other", "USD", 10, 1, 11]
    add_list(ROW, other)
    assert find(invoice_number="INV-2", supplier="other") == ["list.xlsx"]
    assert find(invoice_number="INV-20417", supplier="other") == []


def test_invoices(three_documents, client):
    everything = client.get(f"{API}/invoices").json()
    assert everything["total"] == 3
    [item] = client.get(f"{API}/invoices", params={"supplier": "third"}).json()["items"]
    assert (item["filename"], item["total"]["value"]) == ("list.xlsx", "11")
    assert client.get(f"{API}/invoices/{item['id']}").json() == item


def test_corrected_values_replace_the_extracted_ones(three_documents, client, find, run_jobs):
    [item] = client.get(f"{API}/invoices", params={"supplier": "northwind"}).json()["items"]
    fields = {"supplier_name": "Southwind", "invoice_date": "2025-05-05", "total": "5"}
    url = f"{API}/invoices/{item['id']}/corrections"
    assert client.post(url, json={"fields": fields}).status_code == 201
    run_jobs()
    assert find(supplier="northwind") == []
    assert find(supplier="southwind") == ["first.pdf"]
    assert find(date_to="2025-12-31") == ["first.pdf"]
    assert "first.pdf" not in find(date_from="2026-01-01")


def test_invalid_filters(client):
    for params in ({"date_from": "yesterday"}, {"validation_status": "x"}, {"q": "x" * 201}):
        assert client.get(f"{API}/documents", params=params).status_code == 422


def test_original_file(tmp_path, client, upload, storage):
    path = digital_pdf(tmp_path / "Rechnung für März.pdf")
    csv = tmp_path / "list.csv"
    csv.write_text("a,b\n1,2\n")
    pdf_id, csv_id = (r["document"]["id"] for r in upload(path, csv).json()["results"])
    response = client.get(f"{API}/documents/{pdf_id}/file")
    assert response.content == path.read_bytes()
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.headers["Content-Disposition"].startswith("inline")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    saved = client.get(f"{API}/documents/{pdf_id}/file", params={"download": True})
    assert saved.headers["content-disposition"].startswith("attachment")
    # The web app reads long PDFs in parts.
    part = client.get(f"{API}/documents/{pdf_id}/file", headers={"Range": "bytes=0-3"})
    assert (part.status_code, part.content) == (206, b"%PDF")
    response = client.get(f"{API}/documents/{csv_id}/file")
    assert response.headers["Content-Disposition"].startswith("attachment")
    for stored in storage.path_for("documents").rglob("*.pdf"):
        stored.unlink()
    gone = client.get(f"{API}/documents/{pdf_id}/file")
    assert (gone.status_code, gone.json()["error"]["code"]) == (404, "file_missing")


def test_statistics(three_documents, client):
    body = client.get(f"{API}/statistics").json()
    assert body["documents"]["total"] == 3
    assert body["documents"]["by_status"] == {
        "queued": 0,
        "processing": 0,
        "completed": 2,
        "needs_review": 1,
        "failed": 0,
    }
    assert body["documents"]["pages"] == body["documents"]["pages_to_index"] == 3
    assert body["invoices"] == {
        "total": 3,
        "by_validation_status": {"valid": 2, "needs_review": 0, "invalid": 1},
    }
    assert body["average_seconds"]["text_extraction"] >= 0


def test_statistics_without_documents(client):
    body = client.get(f"{API}/statistics").json()
    assert body["documents"]["total"] == body["invoices"]["total"] == 0
    assert body["average_seconds"]["validation"] is None
