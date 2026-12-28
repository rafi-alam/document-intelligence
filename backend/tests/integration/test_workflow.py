"""The whole way of a document through the real endpoints and the real worker tasks.

Only the language model and Redis are replaced. The other tests look at each step by itself.
"""

import pytest
from fastapi.testclient import TestClient
from kombu.exceptions import OperationalError
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import text

from app.api.routes import health
from app.core.config import get_settings
from app.main import create_app
from app.workers import tasks
from app.workers.celery_app import celery_app
from app.workers.queue import enqueue_job
from tests.fake_model import FakeModel, invoice, invoices, sheet
from tests.sample_files import COLUMNS, FIELDS, ROW, digital_pdf, workbook

API = "/api/v1"


@pytest.fixture
def broker(monkeypatch):
    """Messages that would go to Redis, as (task name, arguments, seconds to wait)."""
    messages = []

    def send(name, args=(), countdown=None, **_):
        messages.append((name, args, countdown))

    monkeypatch.setattr(celery_app, "send_task", send)
    return messages


@pytest.fixture
def run_worker(broker):
    def run():
        while broker:
            name, arguments, _ = broker.pop(0)
            celery_app.tasks[name](*arguments)

    return run


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(tasks, "language_model", lambda: fake)
    return fake


@pytest.fixture
def client(sessions, add_user, tmp_path, monkeypatch, broker, model):
    """The application as it runs in production: nothing in it is overridden."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("LLM_API_KEY", "not-used")
    get_settings.cache_clear()
    with TestClient(create_app(), headers=add_user()) as test_client:
        yield test_client
    monkeypatch.undo()
    get_settings.cache_clear()


def test_from_upload_to_correction(client, model, broker, run_worker, tmp_path):
    # UPLOAD: a PDF, and a list in which its total is another one.
    printed = {**FIELDS, "total": "1,473.50"}
    pdf = digital_pdf(tmp_path / "invoice.pdf", rows=list(printed.items()))
    ledger = workbook(tmp_path / "ledger.xlsx", {"S": [list(FIELDS), ROW]})
    model.replies += [
        invoices(invoice(**printed)),
        sheet("one_row_per_invoice", **COLUMNS),
    ]
    files = [("files", (path.name, path.read_bytes())) for path in (pdf, ledger)]
    results = client.post(f"{API}/documents", files=files).json()["results"]
    first, second = (result["document"]["id"] for result in results)
    assert client.get(f"{API}/documents/{first}").json()["status"] == "queued"

    # PROCESS, EXTRACT, VALIDATE and CROSS-VERIFY, each as a job of its own.
    first_messages = len(broker)
    run_worker()
    assert first_messages == 2
    [read] = client.get(f"{API}/documents/{first}/invoices").json()["items"]
    assert read["invoice_number"]["value"] == "INV-20417"
    assert read["total"]["value"] == "1473.50"
    assert read["total"]["source"]["page_number"] == 1

    [result] = client.get(f"{API}/validations", params={"document_id": first}).json()["items"]
    assert {finding["rule"] for finding in result["findings"]} == {
        "total_mismatch",
        "cross_document_mismatch",
    }
    [pair] = client.get(f"{API}/verifications").json()["items"]
    assert pair["kind"] == "document_to_spreadsheet"
    assert pair["requires_review"]

    # SEARCH by words, and by meaning once the scheduler has asked for it.
    found = client.get(f"{API}/documents", params={"q": "Northwind", "file_type": "pdf"}).json()
    assert [document["id"] for document in found["items"]] == [first]
    tasks.index_new_pages()
    run_worker()
    similar = client.get(f"{API}/search/semantic", params={"q": "bill from a supplier"}).json()
    assert {item["id"] for item in similar["items"]} == {first, second}

    # REVIEW and CORRECT: afterwards both documents agree, and the read value is still there.
    body = {"fields": {"total": "1437.50"}, "line_items": [], "reason": "Digits were swapped."}
    assert client.post(f"{API}/invoices/{read['id']}/corrections", json=body).status_code == 201
    run_worker()
    for document_id in (first, second):
        assert client.get(f"{API}/documents/{document_id}").json()["status"] == "completed"
    [corrected] = client.get(f"{API}/documents/{first}/invoices").json()["items"]
    assert corrected["total"]["value"] == "1437.50"
    assert corrected["total"]["correction"]["extracted_value"] == "1473.50"

    history = client.get(f"{API}/documents/{first}/history").json()
    assert len(history) >= 8  # Every step is on record.


def test_worker_picks_up_a_job_whose_message_was_lost(
    client, model, broker, run_worker, tmp_path, monkeypatch, sessions
):
    path = digital_pdf(tmp_path / "a.pdf", rows=list(FIELDS.items()))
    model.replies.append(invoices(invoice(**FIELDS)))
    [result] = client.post(
        f"{API}/documents", files=[("files", (path.name, path.read_bytes()))]
    ).json()["results"]
    broker.clear()

    monkeypatch.setattr(tasks, "queue_is_empty", lambda: True)
    tasks.recover_lost_jobs()
    assert not broker  # It may still be on its way.

    with sessions() as session:
        session.execute(
            text("UPDATE processing_jobs SET heartbeat_at = now() - interval '5 minutes'")
        )
        session.commit()
    tasks.recover_lost_jobs()
    run_worker()
    document = client.get(f"{API}/documents/{result['document']['id']}").json()
    assert document["status"] == "completed"


def test_without_a_key_there_is_no_language_model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", " ")
    get_settings.cache_clear()
    assert tasks.language_model() is None
    monkeypatch.setenv("LLM_API_KEY", "a-key")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    get_settings.cache_clear()
    assert tasks.language_model().model == "some-model"
    monkeypatch.undo()
    get_settings.cache_clear()


def test_upload_works_while_the_queue_is_down(monkeypatch):
    def refuse(*_, **__):
        raise OperationalError("Redis is not there")

    monkeypatch.setattr(celery_app, "send_task", refuse)
    enqueue_job("0b0e0c5e-0000-4000-8000-000000000000")  # Logs it and does not raise.


@pytest.mark.parametrize("queue_works", [True, False])
def test_health(client, monkeypatch, queue_works):
    class FakeRedis:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def ping(self):
            if not queue_works:
                raise RedisConnectionError

    monkeypatch.setattr(health.Redis, "from_url", lambda *_, **__: FakeRedis())
    response = client.get(f"{API}/health")
    assert response.status_code == (200 if queue_works else 503)
    assert response.json()["database"] == "ok"
    assert response.json()["queue"] == ("ok" if queue_works else "unavailable")
