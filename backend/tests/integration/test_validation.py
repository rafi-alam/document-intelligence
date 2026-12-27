import threading
import uuid

import pytest
from sqlalchemy import func, select, update

from app.models import Extraction, Invoice, InvoiceValidation, ProcessingJob, Verification
from app.models.enums import JobStatus, JobType
from app.services.invoice_extraction import InvoiceExtractionService
from tests.fake_model import FakeModel, invoice, invoices, sheet
from tests.sample_files import digital_pdf, workbook

API = "/api/v1"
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


@pytest.fixture
def model(processing):
    fake = FakeModel()
    processing._invoice_extraction = InvoiceExtractionService(fake, part_characters=12_000)
    return fake


@pytest.fixture
def llm_enabled():
    return True


@pytest.fixture
def add_pdf(tmp_path, upload, run_jobs, model):
    """Process a PDF that shows FIELDS with these changes."""

    def add(name="a.pdf", **changes):
        fields = {**FIELDS, **changes}
        fields = {key: value for key, value in fields.items() if value is not None}
        rows = [(key, value) for key, value in fields.items()]
        # The name makes the contents, and so the fingerprint, different.
        path = digital_pdf(tmp_path / name, rows=[*rows, ("File", name)])
        model.replies.append(invoices(invoice(**fields)))
        document_id = upload(path).json()["results"][0]["document"]["id"]
        run_jobs()
        return document_id

    return add


@pytest.fixture
def add_list(tmp_path, upload, run_jobs, model):
    def add(*rows, name="list.xlsx"):
        path = workbook(tmp_path / name, {"S": [list(FIELDS), *rows]})
        model.replies.append(sheet("one_row_per_invoice", **COLUMNS))
        document_id = upload(path).json()["results"][0]["document"]["id"]
        run_jobs()
        return document_id

    return add


@pytest.fixture
def validations(client):
    def get(document_id=None, **filters):
        params = {**filters, **({"document_id": document_id} if document_id else {})}
        response = client.get(f"{API}/validations", params=params)
        assert response.status_code == 200, response.text
        return response.json()["items"]

    return get


def rules(result):
    return [finding["rule"] for finding in result["findings"]]


def status(client, document_id):
    return client.get(f"{API}/documents/{document_id}").json()["status"]


def test_valid_invoice(client, add_pdf, validations):
    document_id = add_pdf()
    assert status(client, document_id) == "completed"
    [result] = validations()
    assert (result["status"], result["requires_review"], result["findings"]) == ("valid", False, [])
    assert result["checks"]["total"] == "passed"
    assert result["invoice"]["filename"] == "a.pdf"
    [found] = client.get(f"{API}/documents/{document_id}/invoices").json()["items"]
    assert (found["validation_status"], found["requires_review"]) == ("valid", False)
    history = client.get(f"{API}/documents/{document_id}/history").json()
    assert history[-1]["event_type"] == "invoices_validated"


def test_wrong_total_is_flagged_and_not_changed(client, add_pdf, validations):
    document_id = add_pdf(total="1,473.50")
    assert status(client, document_id) == "needs_review"
    [result] = validations(document_id, status="invalid")
    [finding] = result["findings"]
    assert finding["rule"] == "total_mismatch"
    assert (finding["expected_value"], finding["actual_value"]) == ("1437.50", "1473.50")
    assert finding["source_references"][-1]["quote"] == "total\t1,473.50"
    assert validations(status="valid") == []
    [found] = client.get(f"{API}/documents/{document_id}/invoices").json()["items"]
    assert found["total"]["value"] == "1473.50"
    assert (found["validation_status"], found["requires_review"]) == ("invalid", True)


def test_copy_flags_both_documents(client, add_pdf, validations):
    first = add_pdf("a.pdf")
    assert status(client, first) == "completed"
    second = add_pdf("b.pdf")
    for document_id, other in ((first, "b.pdf"), (second, "a.pdf")):
        assert status(client, document_id) == "needs_review"
        [result] = validations(document_id)
        assert rules(result) == ["duplicate_invoice"]
        assert other in result["findings"][0]["description"]
        assert result["status"] == "invalid"
    history = client.get(f"{API}/documents/{first}/history").json()
    assert history[-1]["event_type"] == "review_status_changed"

    [comparison] = client.get(f"{API}/verifications").json()["items"]
    assert comparison["kind"] == "document_to_document"
    assert comparison["document_a"]["document_id"] == first
    assert comparison["id"] == validations(first)[0]["findings"][0]["verification_id"]


def test_same_number_with_another_amount(client, add_pdf, validations):
    add_pdf("a.pdf")
    second = add_pdf("b.pdf", subtotal="1,300.00", total="1,487.50")
    [result] = validations(second)
    assert rules(result) == ["duplicate_invoice_number"]
    assert "subtotal, total" in result["findings"][0]["description"]


def test_same_number_from_another_supplier_is_fine(client, add_pdf):
    first = add_pdf("a.pdf")
    second = add_pdf("b.pdf", supplier_name="Bolt Works", total="1,437.51")
    assert status(client, first) == status(client, second) == "completed"
    assert client.get(f"{API}/verifications").json()["total"] == 0


def test_copy_without_a_number_is_possible(client, add_pdf, validations):
    add_pdf("a.pdf")
    second = add_pdf("b.pdf", invoice_number=None)
    assert rules(validations(second)[0]) == ["missing_field", "possible_duplicate"]


def test_changed_copy_clears_the_first_document(client, add_pdf, validations, model, run_jobs):
    """The second reading of b.pdf finds another number, so a.pdf is no duplicate any more."""
    first, second = add_pdf("a.pdf"), add_pdf("b.pdf")
    assert status(client, first) == "needs_review"
    model.replies.append(invoices())
    assert client.post(f"{API}/documents/{second}/extraction").status_code == 202
    run_jobs()
    assert status(client, first) == "completed"
    assert validations(first)[0]["findings"] == []
    assert status(client, second) == "needs_review"  # No invoice was found in it.
    assert validations(second) == []


def test_pdf_against_excel(client, add_pdf, add_list, validations):
    good = add_pdf("good.pdf")
    wrong = add_pdf("wrong.pdf", invoice_number="INV-20418")
    absent = add_pdf("absent.pdf", invoice_number="INV-20419")
    listed = add_list(
        ROW,
        ["INV-20418", *ROW[1:4], 1300, 187.5, 1487.5],
        ["INV-20500", *ROW[1:]],
    )
    assert status(client, good) == status(client, absent) == "completed"
    assert status(client, wrong) == status(client, listed) == "needs_review"

    [result] = validations(wrong)
    assert rules(result) == ["cross_document_mismatch"] * 2
    total = result["findings"][1]
    assert (total["field"], total["actual_value"], total["expected_value"]) == (
        "total",
        "1437.50",
        None,
    )
    assert "1487.5 in invoice 2 in list.xlsx" in total["description"]
    assert [r["status"] for r in validations(listed)] == ["valid", "invalid", "valid"]

    pair = {"document_id": listed, "other_document_id": wrong}
    [comparison] = client.get(f"{API}/verifications", params=pair).json()["items"]
    assert comparison["kind"] == "document_to_spreadsheet"
    assert comparison["document_a"]["filename"] == "wrong.pdf"
    assert next(c for c in comparison["comparisons"] if c["field"] == "total") == {
        "field": "total",
        "document_a_value": "1437.50",
        "document_b_value": "1487.5",
        "status": "mismatch",
        "difference": "50.00",
        "requires_review": True,
    }
    for filters, expected in (
        ({}, 2),
        ({"document_id": listed}, 2),
        ({"document_id": good}, 1),
        ({"requires_review": True}, 1),
        ({"kind": "document_to_document"}, 0),
        ({"match_status": "matched"}, 2),
    ):
        assert client.get(f"{API}/verifications", params=filters).json()["total"] == expected

    ids = {"document_a_id": wrong, "document_b_id": listed}
    summary = client.get(f"{API}/verifications/summary", params=ids).json()
    assert (summary["matched"], summary["possible"], summary["with_differences"]) == (1, 0, 1)
    assert summary["only_in_a"]["total"] == 0
    assert [i["invoice_number"] for i in summary["only_in_b"]["items"]] == [
        "INV-20417",
        "INV-20500",
    ]


def test_duplicates_inside_one_list(client, add_list, validations):
    other = ["INV-1", *ROW[1:]]
    document_id = add_list(ROW, other, ROW)
    assert [rules(r) for r in validations(document_id)] == [
        ["duplicate_invoice"],
        [],
        ["duplicate_invoice"],
    ]
    [comparison] = client.get(f"{API}/verifications").json()["items"]
    assert comparison["document_a"]["position"] == 1


def test_list_with_one_number_for_all_rows_does_not_explode(client, add_list, sessions):
    rows = [["INV-20417", "2026-11-03", "Northwind", "USD", n, 0, n] for n in range(1, 301)]
    add_list(*rows)
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Verification)) <= 300 * 20


def test_checking_again_replaces_the_results(client, add_pdf, validations, run_jobs, model):
    first = add_pdf("a.pdf")
    add_pdf("b.pdf")
    prompts = len(model.prompts)
    before = validations(first)
    assert client.post(f"{API}/documents/{first}/validation").status_code == 202
    assert client.post(f"{API}/documents/{first}/validation").status_code == 409
    run_jobs()
    after = validations(first)
    assert [rules(r) for r in after] == [rules(r) for r in before] == [["duplicate_invoice"]]
    assert after[0]["validated_at"] > before[0]["validated_at"]
    assert client.get(f"{API}/verifications").json()["total"] == 1
    assert len(model.prompts) == prompts  # The language model is not asked again.


def test_failed_check_is_retried_without_the_language_model(
    client, add_pdf, processing, run_jobs, model, monkeypatch, validations
):
    def crash(*_):
        raise RuntimeError("simulated crash")

    with monkeypatch.context() as patch:
        patch.setattr(processing._validation, "run", crash)
        document_id = add_pdf()
    assert status(client, document_id) == "failed"
    prompts = len(model.prompts)
    assert client.post(f"{API}/documents/{document_id}/reprocess").status_code == 202
    run_jobs()
    assert status(client, document_id) == "completed"
    assert len(model.prompts) == prompts
    assert len(validations(document_id)) == 1


def test_two_copies_checked_at_the_same_moment(client, add_pdf, sessions, processing, validations):
    documents = [add_pdf("a.pdf"), add_pdf("b.pdf", invoice_number="INV-2")]
    with sessions() as session:
        session.execute(update(Invoice).values(invoice_number="INV-9"))
        session.commit()
    jobs = []
    for document_id in documents:
        client.post(f"{API}/documents/{document_id}/validation")
    with sessions() as session:
        jobs = session.scalars(
            select(ProcessingJob.id).where(ProcessingJob.status == JobStatus.QUEUED)
        ).all()
    threads = [threading.Thread(target=processing.run, args=(job_id,)) for job_id in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for document_id in documents:
        assert rules(validations(document_id)[0]) == ["duplicate_invoice"]


def test_document_without_invoices_cannot_be_checked(tmp_path, client, upload):
    path = digital_pdf(tmp_path / "a.pdf")
    document_id = upload(path).json()["results"][0]["document"]["id"]
    response = client.post(f"{API}/documents/{document_id}/validation")
    assert (response.status_code, response.json()["error"]["code"]) == (
        409,
        "validation_not_allowed",
    )


def test_unknown_documents(client):
    unknown = str(uuid.uuid4())
    for path, params in (
        ("validations", {"document_id": unknown}),
        ("verifications", {"document_id": unknown}),
        ("verifications/summary", {"document_a_id": unknown, "document_b_id": unknown}),
    ):
        assert client.get(f"{API}/{path}", params=params).status_code == 404
    assert client.post(f"{API}/documents/{unknown}/validation").status_code == 404


def test_old_extractions_do_not_count(client, add_pdf, sessions, validations):
    """Results of a run that is no longer shown are not shown either."""
    document_id = add_pdf()
    with sessions() as session:
        session.execute(update(Extraction).values(is_current=False))
        session.commit()
        assert session.scalar(select(func.count()).select_from(InvoiceValidation)) == 1
    assert validations(document_id) == []


def test_job_types(sessions, add_pdf):
    add_pdf()
    with sessions() as session:
        jobs = session.scalars(select(ProcessingJob.job_type).order_by(ProcessingJob.created_at))
        assert list(jobs) == list(JobType)
