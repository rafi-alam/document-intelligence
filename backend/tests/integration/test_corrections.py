import pytest
from sqlalchemy import func, select

from app.models import Invoice, LineItem
from tests.fake_model import found, invoice, invoices
from tests.sample_files import FIELDS, ROW, digital_pdf

API = "/api/v1"


@pytest.fixture
def llm_enabled():
    return True


@pytest.fixture
def only_invoice(client):
    def get(document_id):
        [item] = client.get(f"{API}/documents/{document_id}/invoices").json()["items"]
        return item

    return get


@pytest.fixture
def correct(client):
    def send(invoice_id, line_items=(), reason=None, **fields):
        body = {"fields": fields, "line_items": list(line_items), "reason": reason}
        return client.post(f"{API}/invoices/{invoice_id}/corrections", json=body)

    return send


def error_code(response):
    return response.json()["error"]["code"]


def status(client, document_id):
    return client.get(f"{API}/documents/{document_id}").json()["status"]


def test_correction_is_checked_again_and_keeps_the_original(
    client, add_pdf, only_invoice, correct, run_jobs, sessions
):
    document_id = add_pdf(total="1,473.50")
    before = only_invoice(document_id)
    assert before["validation_status"] == "invalid"

    response = correct(before["id"], total="1437.50", reason="Digits were swapped.")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["document_status"] == "queued"
    assert body["invoice"]["total"]["value"] == "1437.50"
    assert body["invoice"]["validation_status"] is None

    run_jobs()
    after = only_invoice(document_id)
    assert after["validation_status"] == "valid"
    assert status(client, document_id) == "completed"
    total = after["total"]
    assert (total["value"], total["state"]) == ("1437.50", "corrected")
    assert total["source"] == before["total"]["source"]
    correction = total["correction"]
    assert correction["extracted_value"] == "1473.50"
    assert correction["extracted_state"] == "found"
    assert correction["reason"] == "Digits were swapped."
    assert correction["corrected_by"] == "rafi"
    assert after["tax"] == before["tax"]
    with sessions() as session:
        assert str(session.scalar(select(Invoice.total))) == "1473.50"

    history = client.get(f"{API}/documents/{document_id}/history").json()
    [event] = [event for event in history if event["event_type"] == "invoice_corrected"]
    assert event["message"] == "Invoice 1 was corrected: total."
    assert event["username"] == "rafi"
    assert history[-1]["username"] is None


def test_history_of_corrections(client, add_pdf, only_invoice, correct, run_jobs):
    invoice_id = only_invoice(add_pdf())["id"]
    for value in ("Harbor Coffee", "Harbour Coffee", None):
        assert correct(invoice_id, customer_name=value).status_code == 201
        run_jobs()
    rows = client.get(f"{API}/invoices/{invoice_id}/corrections").json()
    assert [(row["previous_value"], row["corrected_value"]) for row in rows] == [
        ("Harbour Coffee", None),
        ("Harbor Coffee", "Harbour Coffee"),
        (None, "Harbor Coffee"),
    ]
    assert [row["is_current"] for row in rows] == [True, False, False]
    document_id = client.get(f"{API}/invoices/{invoice_id}").json()["document_id"]
    listed = client.get(f"{API}/documents/{document_id}/corrections", params={"page_size": 2})
    assert listed.json()["total"] == 3
    assert listed.json()["items"] == [{**row, "invoice_position": 1} for row in rows[:2]]
    current = client.get(f"{API}/invoices/{invoice_id}").json()["customer_name"]
    assert (current["value"], current["state"]) == (None, "corrected")


def test_removing_a_mandatory_value_is_reported(client, add_pdf, only_invoice, correct, run_jobs):
    document_id = add_pdf()
    correct(only_invoice(document_id)["id"], invoice_number=None)
    run_jobs()
    [result] = client.get(f"{API}/validations").json()["items"]
    assert [finding["rule"] for finding in result["findings"]] == ["missing_field"]
    assert result["invoice"]["invoice_number"] is None


def test_confirming_an_uncertain_value(
    tmp_path, client, upload, model, run_jobs, only_invoice, correct
):
    unsure = {**found(FIELDS["supplier_name"]), "status": "uncertain"}
    rows = [*FIELDS.items()]
    model.replies = [invoices(invoice(**{**FIELDS, "supplier_name": unsure}))]
    response = upload(digital_pdf(tmp_path / "a.pdf", rows=rows))
    document_id = response.json()["results"][0]["document"]["id"]
    run_jobs()
    item = only_invoice(document_id)
    assert item["supplier_name"]["state"] == "uncertain"
    assert item["validation_status"] == "needs_review"

    value = FIELDS["supplier_name"]
    assert correct(item["id"], supplier_name=value).status_code == 201
    run_jobs()
    assert only_invoice(document_id)["validation_status"] == "valid"
    # Now it is settled, so there is nothing left to confirm.
    again = correct(item["id"], supplier_name=value)
    assert (again.status_code, error_code(again)) == (422, "nothing_to_correct")


def test_line_items(tmp_path, client, upload, model, run_jobs, only_invoice, correct, sessions):
    line = {"description": "Beans", "quantity": "5", "unit_price": "250.00"}
    line["line_total"] = "1,350.00"
    rows = [*FIELDS.items(), ("Beans  5  250.00", "1,350.00")]
    model.replies = [invoices(invoice(line_items=[line], **FIELDS))]
    response = upload(digital_pdf(tmp_path / "a.pdf", rows=rows))
    document_id = response.json()["results"][0]["document"]["id"]
    run_jobs()
    item = only_invoice(document_id)
    assert item["validation_status"] == "invalid"

    missing = correct(item["id"], line_items=[{"position": 2, "line_total": "1250"}])
    assert (missing.status_code, error_code(missing)) == (422, "line_item_not_found")
    changes = [{"position": 1, "line_total": "1250.00", "description": "Coffee beans"}]
    assert correct(item["id"], line_items=changes).status_code == 201
    run_jobs()
    after = only_invoice(document_id)
    assert after["validation_status"] == "valid"
    assert after["line_items"][0]["line_total"]["value"] == "1250.00"
    assert after["line_items"][0]["line_total"]["correction"]["extracted_value"] == "1350.00"
    assert after["line_items"][0]["quantity"]["correction"] is None
    history = client.get(f"{API}/invoices/{item['id']}/corrections").json()
    assert {(row["field"], row["line_item"]) for row in history} == {
        ("line_total", 1),
        ("description", 1),
    }
    with sessions() as session:
        assert str(session.scalar(select(LineItem.line_total))) == "1350.00"


def test_corrected_number_finds_the_copy(client, add_pdf, only_invoice, correct, run_jobs):
    first = add_pdf("a.pdf")
    second = add_pdf("b.pdf", invoice_number="INV-99999")
    assert client.get(f"{API}/verifications").json()["total"] == 0
    correct(only_invoice(second)["id"], invoice_number="INV-20417")
    run_jobs()
    [comparison] = client.get(f"{API}/verifications").json()["items"]
    assert comparison["match_status"] == "matched"
    assert comparison["document_b"]["invoice_number"] == "INV-20417"
    assert status(client, first) == status(client, second) == "needs_review"

    # And back again: the first one is no longer a duplicate.
    correct(only_invoice(second)["id"], invoice_number="INV-99999")
    run_jobs()
    assert client.get(f"{API}/verifications").json()["total"] == 0
    assert status(client, first) == status(client, second) == "completed"


def test_corrected_date_and_total_find_the_copy(client, add_pdf, only_invoice, correct, run_jobs):
    add_pdf("a.pdf")
    second = add_pdf("b.pdf", invoice_number=None, invoice_date="2026-10-01")
    assert client.get(f"{API}/verifications").json()["total"] == 0
    correct(only_invoice(second)["id"], invoice_date="2026-11-03")
    run_jobs()
    [comparison] = client.get(f"{API}/verifications").json()["items"]
    assert comparison["match_status"] == "possible"


def test_corrected_pdf_agrees_with_the_list(
    client, add_pdf, add_list, only_invoice, correct, run_jobs
):
    add_list(ROW)
    pdf = add_pdf(subtotal="1,350.00", total="1,537.50")
    [comparison] = client.get(f"{API}/verifications").json()["items"]
    assert comparison["requires_review"]
    correct(only_invoice(pdf)["id"], subtotal="1250", total="1437.5")
    run_jobs()
    [comparison] = client.get(f"{API}/verifications").json()["items"]
    assert not comparison["requires_review"]


def test_not_while_the_document_is_processed(client, add_pdf, only_invoice, correct, run_jobs):
    document_id = add_pdf()
    invoice_id = only_invoice(document_id)["id"]
    assert correct(invoice_id, tax="1").status_code == 201
    busy = correct(invoice_id, tax="2")
    assert (busy.status_code, error_code(busy)) == (409, "document_busy")
    run_jobs()
    # The refused correction left nothing behind.
    assert len(client.get(f"{API}/invoices/{invoice_id}/corrections").json()) == 1
    assert only_invoice(document_id)["tax"]["value"] == "1"


def test_reading_again_does_not_silently_drop_corrections(
    client, add_pdf, only_invoice, correct, run_jobs, model, sessions
):
    document_id = add_pdf()
    old_id = only_invoice(document_id)["id"]
    correct(old_id, total="9.00")
    run_jobs()
    for action in ("reprocess", "extraction"):
        refused = client.post(f"{API}/documents/{document_id}/{action}")
        assert (refused.status_code, error_code(refused)) == (409, "corrections_would_be_lost")
    # Checking again keeps them.
    assert client.post(f"{API}/documents/{document_id}/validation").status_code == 202
    run_jobs()
    assert only_invoice(document_id)["total"]["value"] == "9.00"

    model.replies.append(invoices(invoice(**FIELDS)))
    url = f"{API}/documents/{document_id}/extraction"
    assert client.post(url, params={"discard_corrections": True}).status_code == 202
    run_jobs()
    assert only_invoice(document_id)["total"]["value"] == "1437.50"
    assert client.get(f"{API}/invoices/{old_id}").status_code == 404
    assert correct(old_id, total="9.00").status_code == 404
    assert len(client.get(f"{API}/invoices/{old_id}/corrections").json()) == 1
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Invoice)) == 2


def test_bad_values(client, add_pdf, only_invoice, correct):
    invoice_id = only_invoice(add_pdf())["id"]
    response = correct(invoice_id, total="lots")
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.fields.total"
    assert correct(invoice_id).status_code == 422
    assert error_code(correct(invoice_id, total="1437.5")) == "nothing_to_correct"
