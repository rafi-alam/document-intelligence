import uuid

import pytest
from sqlalchemy import func, select

from app.extraction.errors import LlmError
from app.models import Extraction, ExtractionCall
from app.services.invoice_extraction import InvoiceExtractionService
from tests.fake_model import FakeModel, invoice, invoices, sheet
from tests.sample_files import digital_pdf, invoice_image, poor_scan, save_image, workbook

URL = "/api/v1/documents"
ANSWER = invoices(
    invoice(
        invoice_number="INV-20417",
        invoice_date="2026-11-03",
        supplier_name="Northwind Supplies Ltd",
        customer_name="Harbor Coffee",
        subtotal="1,250.00",
        tax="187.50",
        total="1,437.50",
    )
)
DAILY_LIMIT = LlmError("llm_daily_limit_reached", "The daily limit is used up.")


@pytest.fixture
def model(processing):
    """The language model of the worker. Tests set its replies."""
    fake = FakeModel()
    processing._invoice_extraction = InvoiceExtractionService(fake, part_characters=1000)
    return fake


@pytest.fixture
def llm_enabled():
    return True


@pytest.fixture
def send(upload):
    def send_file(path):
        return upload(path).json()["results"][0]["document"]["id"]

    return send_file


def test_from_upload_to_structured_data(tmp_path, client, send, run_jobs, model):
    model.replies = [ANSWER]
    document_id = send(digital_pdf(tmp_path / "a.pdf"))
    run_jobs()

    detail = client.get(f"{URL}/{document_id}").json()
    assert detail["status"] == "needs_review"  # No currency is printed on this invoice.
    assert detail["latest_job"]["job_type"] == "validation"
    assert detail["latest_job"]["progress_current"] == 1
    assert detail["extraction"]["model_name"] == "fake-model"

    body = client.get(f"{URL}/{document_id}/invoices").json()
    assert body["total"] == 1
    [result] = body["items"]
    assert result["total"] == {
        "value": "1437.50",
        "state": "found",
        "text": "1,437.50",
        "reason": None,
        "source": {
            "page_number": 1,
            "quote": "Total\t1,437.50",
            "ocr_confidence": None,
            "sheet_name": None,
            "cell": None,
        },
        "correction": None,
    }
    assert result["invoice_date"]["value"] == "2026-11-03"
    assert result["currency"]["value"] is None
    assert result["currency"]["state"] == "missing"
    history = client.get(f"{URL}/{document_id}/history").json()
    assert "invoices_extracted" in [event["event_type"] for event in history]


def test_characters_that_the_database_refuses(tmp_path, client, send, run_jobs, model):
    model.replies = [invoices(invoice(supplier_name="Bad\x00 name", total="1,437.50"))]
    document_id = send(digital_pdf(tmp_path / "a.pdf"))
    run_jobs()
    [result] = client.get(f"{URL}/{document_id}/invoices").json()["items"]
    assert result["supplier_name"]["reason"] == "not_in_document"
    assert result["total"]["value"] == "1437.50"


def test_spreadsheet_becomes_invoices(tmp_path, client, send, run_jobs, model):
    model.replies = [
        sheet(
            "one_row_per_invoice",
            invoice_number="A",
            invoice_date="B",
            supplier_name="C",
            total="D",
        )
    ]
    rows = [["No", "Date", "Supplier", "Total USD"]]
    rows += [[f"INV-{n}", "2026-11-03", "Acme", n + 0.1] for n in range(1, 451)]
    document_id = send(workbook(tmp_path / "a.xlsx", {"S": rows}))
    run_jobs()
    assert client.get(f"{URL}/{document_id}").json()["status"] == "completed"
    body = client.get(f"{URL}/{document_id}/invoices", params={"page": 5, "page_size": 100}).json()
    assert (body["total"], len(body["items"])) == (450, 50)
    last = body["items"][-1]
    assert last["position"] == 450
    assert last["total"]["value"] == "450.1"
    assert last["total"]["source"]["cell"] == "D451"


def test_poor_scan_goes_to_review(tmp_path, client, send, run_jobs, model, processing):
    # Set above any real reading, so the page is always flagged.
    object.__setattr__(processing._options, "ocr_review_confidence", 1.0)
    model.replies = [ANSWER]
    document_id = send(save_image(tmp_path / "a.jpg", poor_scan(invoice_image())))
    run_jobs()
    assert client.get(f"{URL}/{document_id}").json()["status"] == "needs_review"
    [result] = client.get(f"{URL}/{document_id}/invoices").json()["items"]
    assert result["total"]["value"] == "1437.50"
    assert result["total"]["state"] == "uncertain"
    assert 0 < result["total"]["source"]["ocr_confidence"] < 1


def test_no_invoice_is_reported(tmp_path, client, send, run_jobs, model):
    model.replies = [invoices()]
    document_id = send(digital_pdf(tmp_path / "a.pdf"))
    run_jobs()
    detail = client.get(f"{URL}/{document_id}").json()
    assert detail["status"] == "needs_review"
    assert [w["code"] for w in detail["warnings"]] == ["no_invoice_found"]


def test_stopped_run_continues_without_asking_twice(
    tmp_path, client, send, run_jobs, model, sessions
):
    """A 24-page file is sent in parts. The daily limit is reached after two of them."""
    page_answer = invoices(invoice(invoice_number="INV-20417", total="1,437.50"))
    model.replies = [page_answer, page_answer, DAILY_LIMIT]
    document_id = send(digital_pdf(tmp_path / "a.pdf", pages=24))
    run_jobs()
    detail = client.get(f"{URL}/{document_id}").json()
    assert (detail["status"], detail["error_code"]) == ("failed", "llm_daily_limit_reached")
    assert client.get(f"{URL}/{document_id}/invoices").json()["total"] == 0
    assert client.get(f"{URL}/{document_id}/pages").json()["total"] == 24

    already_asked = {prompt.user for prompt in model.prompts[:2]}
    model.prompts.clear()
    model.answer = lambda prompt: page_answer
    assert client.post(f"{URL}/{document_id}/reprocess").status_code == 202
    run_jobs()
    assert model.prompts
    assert already_asked.isdisjoint(prompt.user for prompt in model.prompts)
    detail = client.get(f"{URL}/{document_id}").json()
    assert detail["status"] == "needs_review"
    assert detail["error_code"] is None
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Extraction)) == 1
        calls = session.scalar(select(func.count()).select_from(ExtractionCall))
    assert calls == 2 + len(model.prompts) == detail["extraction"]["invoice_count"]


def test_busy_model_is_tried_again(tmp_path, client, send, processing, queue, model):
    busy = LlmError("llm_unavailable", "Busy.", retryable=True, retry_after_seconds=300)
    model.replies = [busy, ANSWER]
    document_id = send(digital_pdf(tmp_path / "a.pdf"))
    processing.run(queue.jobs.pop())
    job_id = queue.jobs.pop()
    processing.run(job_id)
    assert queue.jobs == [job_id]
    assert client.get(f"{URL}/{document_id}").json()["status"] == "queued"
    # It waits on purpose, so it is not a lost job.
    assert processing.recover_lost_jobs(queue_is_empty=True) == 0

    processing.run(queue.jobs.pop())
    assert client.get(f"{URL}/{document_id}/invoices").json()["total"] == 1


def test_running_again_replaces_what_is_shown_and_keeps_the_old_run(
    tmp_path, client, send, run_jobs, model, sessions
):
    model.replies = [ANSWER, invoices(invoice(invoice_number="INV-20417"))]
    document_id = send(digital_pdf(tmp_path / "a.pdf"))
    run_jobs()
    assert client.post(f"{URL}/{document_id}/extraction").status_code == 202
    assert client.post(f"{URL}/{document_id}/extraction").status_code == 409
    run_jobs()
    body = client.get(f"{URL}/{document_id}/invoices").json()
    assert body["total"] == 1
    assert body["items"][0]["total"]["state"] == "missing"
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Extraction)) == 2


def test_extraction_needs_text_and_a_document(tmp_path, client, send, run_jobs, model):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.7\nnothing useful")
    document_id = send(path)
    run_jobs()
    response = client.post(f"{URL}/{document_id}/extraction")
    assert (response.status_code, response.json()["error"]["code"]) == (
        409,
        "extraction_not_allowed",
    )
    assert client.post(f"{URL}/{uuid.uuid4()}/extraction").status_code == 404
    assert client.get(f"{URL}/{uuid.uuid4()}/invoices").status_code == 404


class TestWithoutLanguageModel:
    @pytest.fixture
    def llm_enabled(self):
        return False

    def test_text_is_still_read(self, tmp_path, client, send, run_jobs):
        document_id = send(digital_pdf(tmp_path / "a.pdf"))
        run_jobs()
        assert client.get(f"{URL}/{document_id}").json()["status"] == "completed"
        assert client.get(f"{URL}/{document_id}/invoices").json()["total"] == 0
        response = client.post(f"{URL}/{document_id}/extraction")
        assert (response.status_code, response.json()["error"]["code"]) == (
            409,
            "llm_not_configured",
        )
