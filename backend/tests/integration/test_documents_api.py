import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.middleware import RequestSizeLimitMiddleware
from app.main import create_app
from tests.sample_files import (
    digital_pdf,
    invoice_image,
    old_workbook,
    save_image,
    scanned_pdf,
    workbook,
)

URL = "/api/v1/documents"


def stored_files(storage):
    return [path for path in storage.path_for("").rglob("*") if path.is_file()]


def test_every_format_from_upload_to_text(tmp_path, client, upload, run_jobs):
    rows = {"S": [["Invoice", "Total"], ["INV-20417", 5]]}
    csv = tmp_path / "e.csv"
    csv.write_text("Invoice,Total\nINV-20417,5\n")
    paths = [
        digital_pdf(tmp_path / "a.pdf"),
        scanned_pdf(tmp_path / "b.pdf", invoice_image()),
        save_image(tmp_path / "c.jpg", invoice_image()),
        save_image(tmp_path / "d.png", invoice_image(150)),
        save_image(tmp_path / "d.tiff", invoice_image(), invoice_image()),
        workbook(tmp_path / "e.xlsx", rows),
        old_workbook(tmp_path / "e.xls", rows),
        csv,
    ]
    response = upload(*paths)
    assert response.status_code == 202
    results = response.json()["results"]
    assert [result["status"] for result in results] == ["accepted"] * len(paths)
    assert {result["document"]["status"] for result in results} == {"queued"}

    run_jobs()
    for result in results:
        document_url = f"{URL}/{result['document']['id']}"
        detail = client.get(document_url).json()
        assert detail["status"] == "completed", detail
        assert detail["latest_job"]["status"] == "succeeded"
        assert detail["latest_job"]["progress_current"] == detail["page_count"]
        pages = client.get(f"{document_url}/pages").json()
        assert pages["total"] == detail["page_count"]
        assert "INV-20417" in pages["items"][0]["content"]
        history = client.get(f"{document_url}/history").json()
        assert [event["event_type"] for event in history] == [
            "uploaded",
            "processing_started",
            "processing_finished",
        ]


def test_same_file_is_stored_once(tmp_path, upload, queue, storage):
    first = digital_pdf(tmp_path / "a.pdf")
    copy = tmp_path / "renamed.pdf"
    copy.write_bytes(first.read_bytes())
    original = upload(first).json()["results"][0]["document"]
    response = upload(copy)
    assert response.status_code == 200
    [result] = response.json()["results"]
    assert result["status"] == "duplicate"
    assert result["document"]["id"] == original["id"]
    assert len(queue.jobs) == 1
    assert len(stored_files(storage)) == 1


def test_one_bad_file_does_not_stop_the_others(tmp_path, upload):
    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"not a pdf")
    response = upload(fake, digital_pdf(tmp_path / "ok.pdf"))
    assert response.status_code == 202
    bad, good = response.json()["results"]
    assert (bad["status"], bad["error"]["code"]) == ("rejected", "content_mismatch")
    assert good["status"] == "accepted"


def test_rejected_files_leave_nothing_behind(tmp_path, upload, storage):
    big = tmp_path / "big.csv"
    big.write_bytes(b"a,b\n" * 600_000)
    program = tmp_path / "run.exe"
    program.write_bytes(b"MZ")
    response = upload(big, program)
    assert response.status_code == 422
    codes = [result["error"]["code"] for result in response.json()["results"]]
    assert codes == ["file_too_large", "unsupported_type"]
    assert stored_files(storage) == []


def test_too_many_files(tmp_path, upload):
    path = tmp_path / "a.csv"
    path.write_text("a")
    response = upload(*[path] * 21)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "too_many_files"


@pytest.mark.parametrize("send_length", [True, False])
def test_request_size_limit(add_user, send_length):
    app = create_app()
    for middleware in app.user_middleware:
        if middleware.cls is RequestSizeLimitMiddleware:
            middleware.kwargs["max_bytes"] = 1000
    body = (
        b'--x\r\nContent-Disposition: form-data; name="files"; filename="a.csv"\r\n\r\n'
        + b"a" * 5000
        + b"\r\n--x--\r\n"
    )
    content = body if send_length else iter([body[:600], body[600:]])
    response = TestClient(app).post(
        URL,
        content=content,
        headers={"Content-Type": "multipart/form-data; boundary=x", **add_user()},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_corrupted_document_fails_and_can_be_reprocessed(tmp_path, client, upload, run_jobs):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.7\nnothing useful")
    document_id = upload(path).json()["results"][0]["document"]["id"]
    run_jobs()
    detail = client.get(f"{URL}/{document_id}").json()
    assert (detail["status"], detail["error_code"]) == ("failed", "corrupted_file")
    assert detail["latest_job"]["attempts"] == 1  # A damaged file is not worth retrying.

    response = client.post(f"{URL}/{document_id}/reprocess")
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert client.post(f"{URL}/{document_id}/reprocess").status_code == 409


def test_list_is_paginated_and_filtered(tmp_path, client, upload, run_jobs):
    for number in range(3):
        path = tmp_path / f"{number}.csv"
        path.write_text(f"value\n{number}\n")
        upload(path)
    run_jobs()
    body = client.get(URL, params={"page": 2, "page_size": 2}).json()
    assert (body["total"], body["page"], len(body["items"])) == (3, 2, 1)
    assert body["items"][0]["original_filename"] == "0.csv"
    assert client.get(URL, params={"status": "completed"}).json()["total"] == 3
    assert client.get(URL, params={"status": "failed"}).json()["total"] == 0


def test_errors_share_one_shape(client):
    missing = uuid.uuid4()
    for path in ("", "/pages", "/history", "/file", "/invoices"):
        response = client.get(f"{URL}/{missing}{path}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"
    invalid = client.get(URL, params={"page": 0})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["details"][0]["field"] == "query.page"
    assert client.get("/nowhere").json()["error"]["code"] == "http_404"


def test_live(client):
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
