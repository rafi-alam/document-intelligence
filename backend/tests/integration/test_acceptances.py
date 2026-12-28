import uuid

import pytest

from app.models.enums import UserRole
from tests.fake_model import invoice, invoices
from tests.sample_files import FIELDS, ROW

API = "/api/v1"
REASON = "A delivery charge is included."


@pytest.fixture
def llm_enabled():
    return True


@pytest.fixture
def outcome(client):
    """What the checks say about the only invoice of a document."""

    def get(document_id):
        response = client.get(f"{API}/validations", params={"document_id": document_id})
        [item] = response.json()["items"]
        return item

    return get


@pytest.fixture
def accept(client, outcome):
    def send(document_id, reason=REASON):
        result = outcome(document_id)
        return client.post(
            f"{API}/invoices/{result['invoice']['invoice_id']}/acceptances",
            json={"finding_ids": [f["id"] for f in result["findings"]], "reason": reason},
        )

    return send


def listed(client, document_id):
    items = client.get(f"{API}/documents").json()["items"]
    return next(item for item in items if item["id"] == document_id)


def correct(client, invoice_id, **fields):
    response = client.post(f"{API}/invoices/{invoice_id}/corrections", json={"fields": fields})
    assert response.status_code == 201, response.text


def test_accepted_finding_no_longer_counts(client, add_pdf, outcome, accept):
    document_id = add_pdf(total="1,473.50")
    assert listed(client, document_id)["status"] == "needs_review"

    response = accept(document_id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["status"], body["requires_review"]) == ("valid", False)
    [finding] = body["findings"]
    assert finding["acceptance"]["reason"] == REASON
    assert finding["acceptance"]["accepted_by"] == "rafi"
    assert outcome(document_id)["status"] == "valid"
    assert listed(client, document_id)["status"] == "completed"

    event = client.get(f"{API}/documents/{document_id}/history").json()[-1]
    assert (event["event_type"], event["username"]) == ("findings_accepted", "rafi")
    assert "1473.50" in event["message"]


def test_stays_accepted_only_while_the_finding_is_the_same(
    client, add_pdf, outcome, accept, run_jobs
):
    document_id = add_pdf(total="1,473.50")
    accept(document_id)
    assert client.post(f"{API}/documents/{document_id}/validation").status_code == 202
    run_jobs()
    result = outcome(document_id)
    assert result["status"] == "valid"
    assert result["findings"][0]["acceptance"]

    correct(client, result["invoice"]["invoice_id"], total="1500.00")
    run_jobs()
    result = outcome(document_id)
    assert result["status"] == "invalid"
    assert result["findings"][0]["acceptance"] is None
    assert listed(client, document_id)["status"] == "needs_review"


def test_taking_it_back(client, add_pdf, accept):
    document_id = add_pdf(total="1,473.50")
    body = accept(document_id).json()
    url = f"{API}/invoices/{body['invoice']['invoice_id']}/acceptances"
    acceptance_id = body["findings"][0]["acceptance"]["id"]
    response = client.delete(f"{url}/{acceptance_id}")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "invalid"
    assert response.json()["findings"][0]["acceptance"] is None
    assert listed(client, document_id)["status"] == "needs_review"
    again = client.delete(f"{url}/{acceptance_id}")
    assert (again.status_code, again.json()["error"]["code"]) == (404, "acceptance_not_found")
    assert accept(document_id).json()["status"] == "valid"


def test_accepting_twice_changes_nothing(client, add_pdf, accept):
    document_id = add_pdf(total="1,473.50")
    first = accept(document_id).json()["findings"][0]["acceptance"]
    second = accept(document_id, reason="Another reason").json()["findings"][0]["acceptance"]
    assert first == second


def test_accepted_differences_with_a_list(client, add_pdf, add_list, outcome, accept, run_jobs):
    list_id = add_list(ROW)
    pdf = add_pdf(subtotal="1,350.00", total="1,537.50")
    assert {f["rule"] for f in outcome(pdf)["findings"]} == {"cross_document_mismatch"}
    accept(pdf)
    assert listed(client, pdf)["status"] == "completed"
    # The list has findings of its own, which nobody accepted.
    assert listed(client, list_id)["status"] == "needs_review"

    # Checking the list compares both again, which writes the findings of the PDF anew.
    client.post(f"{API}/documents/{list_id}/validation")
    run_jobs()
    assert listed(client, pdf)["status"] == "completed"


def test_refused(client, add_pdf, outcome, accept, add_user):
    document_id = add_pdf(total="1,473.50")
    other = add_pdf("b.pdf", invoice_number="INV-7", total="1,473.50")
    result = outcome(document_id)
    url = f"{API}/invoices/{result['invoice']['invoice_id']}/acceptances"
    foreign = {"finding_ids": [outcome(other)["findings"][0]["id"]], "reason": REASON}
    assert client.post(url, json=foreign).json()["error"]["code"] == "finding_not_found"
    assert accept(document_id, reason="  ").status_code == 422
    unknown = client.post(f"{API}/invoices/{uuid.uuid4()}/acceptances", json=foreign)
    assert unknown.json()["error"]["code"] == "invoice_not_found"

    own = {"finding_ids": [result["findings"][0]["id"]], "reason": REASON}
    viewer = add_user("guest", UserRole.VIEWER)
    assert client.post(url, json=own, headers=viewer).status_code == 403
    client.post(f"{API}/documents/{document_id}/validation")
    busy = client.post(url, json=own)
    assert (busy.status_code, busy.json()["error"]["code"]) == (409, "document_busy")
    assert outcome(other)["status"] == "invalid"


def test_reading_again_does_not_silently_drop_accepted_findings(
    client, add_pdf, accept, run_jobs, model
):
    document_id = add_pdf(total="1,473.50")
    accept(document_id)
    url = f"{API}/documents/{document_id}/extraction"
    refused = client.post(url)
    assert refused.json()["error"]["code"] == "corrections_would_be_lost"
    model.replies.append(invoices(invoice(**{**FIELDS, "total": "1,473.50"})))
    assert client.post(url, params={"discard_corrections": True}).status_code == 202
    run_jobs()
    assert listed(client, document_id)["status"] == "needs_review"


def test_overview_in_lists(client, add_pdf, add_list, run_jobs, index_pages):
    pdf = add_pdf(total="1,473.50")
    overview = listed(client, pdf)["invoices"]
    assert overview["count"] == 1
    assert overview["validation_status"] == "invalid"
    assert "1473.50" in overview["problem"]
    assert overview["only"] == {
        "invoice_number": "INV-20417",
        "invoice_date": "2026-11-03",
        "supplier_name": "Northwind Supplies Ltd",
        "total": "1473.50",
        "currency": "USD",
    }
    invoice_id = client.get(f"{API}/invoices").json()["items"][0]["id"]
    correct(client, invoice_id, total="1437.50")
    busy = listed(client, pdf)["invoices"]
    assert (busy["validation_status"], busy["problem"]) == (None, None)
    assert busy["only"]["total"] == "1437.50"
    run_jobs()
    assert listed(client, pdf)["invoices"]["validation_status"] == "valid"

    rows = [["A-1", *ROW[1:]], ["A-2", *ROW[1:-1], 9]]
    several = listed(client, add_list(*rows))["invoices"]
    assert (several["count"], several["only"]) == (2, None)
    assert several["validation_status"] == "invalid"

    index_pages()
    found = client.get(f"{API}/search/semantic", params={"q": "coffee"}).json()["items"]
    assert {item["invoices"]["count"] for item in found} == {1, 2}
