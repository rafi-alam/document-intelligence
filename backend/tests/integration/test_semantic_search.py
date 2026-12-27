import uuid

import numpy as np
import pytest
from sqlalchemy import func, select, update

from app.models import Document, DocumentPage, PagePassage, ProcessingEvent, ProcessingJob
from app.models.enums import DocumentStatus, JobStatus, JobType
from app.semantic.embedding import DIMENSIONS
from app.services.search_index import SearchIndexService, add_index_jobs
from tests.sample_files import digital_pdf, workbook

URL = "/api/v1/search/semantic"


@pytest.fixture
def llm_enabled():
    return True


@pytest.fixture
def search(client):
    def get(q, **params):
        response = client.get(URL, params={"q": q, **params})
        assert response.status_code == 200, response.text
        return response.json()

    return get


@pytest.fixture
def three_documents(add_pdf, add_list, index_pages):
    add_pdf("desk.pdf", invoice_number="A-1", Item="Oak desk and swivel chair")
    add_pdf("trip.pdf", supplier_name="Skyline Travel", Item="Flight to London and hotel")
    add_list(["B-7", "2026-10-05", "City Water Plumbing Repairs", "USD", 10, 1, 11])
    index_pages()


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("office furniture", "desk.pdf"),
        ("airline tickets and accommodation", "trip.pdf"),
        ("fixing a leaking pipe", "list.xlsx"),
    ],
)
def test_finds_meaning_without_shared_words(three_documents, search, q, expected):
    body = search(q)
    assert (body["total"], len(body["items"])) == (3, 3)
    assert body["items"][0]["original_filename"] == expected
    similarities = [item["similarity"] for item in body["items"]]
    assert similarities == sorted(similarities, reverse=True)
    assert similarities[0] > similarities[1]


def test_shows_the_closest_passage(three_documents, search):
    item = search("office furniture")["items"][0]
    passage = item["passages"][0]
    assert "Oak desk and swivel chair" in passage["text"]
    assert (passage["page_number"], passage["sheet_name"]) == (1, None)
    assert passage["similarity"] == item["similarity"]
    sheet = search("plumber", file_type="spreadsheet")["items"][0]["passages"][0]
    assert sheet["sheet_name"] == "S"


def test_filters_and_pages(three_documents, search):
    def names(**params):
        body = search("office furniture", **params)
        return body["total"], [item["original_filename"] for item in body["items"]]

    assert names(supplier="skyline") == (1, ["trip.pdf"])
    assert names(file_type="spreadsheet") == (1, ["list.xlsx"])
    assert names(status="failed") == (0, [])
    assert names(date_to="2026-10-31") == (1, ["list.xlsx"])
    total, first = names(page_size=2)
    _, second = names(page_size=2, page=2)
    assert (total, len(first), len(second)) == (3, 2, 1)
    assert sorted(first + second) == ["desk.pdf", "list.xlsx", "trip.pdf"]


def test_invalid_requests(client, stranger):
    for params in ({}, {"q": " \x00 "}, {"q": "x" * 201}):
        assert client.get(URL, params=params).status_code == 422
    del stranger.headers["Authorization"]
    assert stranger.get(URL, params={"q": "desk"}).status_code == 401


def test_nothing_indexed(client, search):
    assert search("desk") == {"items": [], "page": 1, "page_size": 20, "total": 0}


@pytest.fixture
def document_id(tmp_path, upload, run_jobs):
    """A finished document with 20 pages that is not indexed, like those from before task 5."""
    document_id = upload(digital_pdf(tmp_path / "a.pdf", pages=20)).json()["results"][0][
        "document"
    ]["id"]
    run_jobs()
    return uuid.UUID(document_id)


def index_state(sessions):
    with sessions() as session:
        jobs = session.execute(
            select(ProcessingJob.status, ProcessingJob.attempts)
            .where(ProcessingJob.job_type == JobType.SEARCH_INDEXING)
            .order_by(ProcessingJob.created_at)
        ).all()
        waiting = session.scalar(
            select(func.count()).select_from(DocumentPage).where(DocumentPage.indexed_at.is_(None))
        )
        indexed = session.scalar(select(func.count(PagePassage.page_id.distinct())))
        return [tuple(job) for job in jobs], waiting, indexed


def test_every_page_is_indexed_once(client, sessions, index_pages, document_id):
    before = client.get(f"/api/v1/documents/{document_id}").json()
    assert index_state(sessions) == ([], 20, 0)
    index_pages()
    index_pages()
    assert index_state(sessions) == ([(JobStatus.SUCCEEDED, 1)], 0, 20)
    # Neither the status nor the job that is shown has to do with the index.
    assert client.get(f"/api/v1/documents/{document_id}").json() == before
    history = client.get(f"/api/v1/documents/{document_id}/history").json()
    assert history[-1]["event_type"] == "indexed_for_search"
    assert history[-1]["details"]["page_count"] == 20


def test_unfinished_documents_wait(sessions, document_id):
    with sessions() as session:
        session.execute(update(Document).values(page_count=None))
        session.commit()
        assert add_index_jobs(session) == []


def test_only_one_job_at_a_time(sessions, document_id):
    with sessions() as session:
        assert len(add_index_jobs(session)) == 1
        assert add_index_jobs(session) == []


class Failing:
    """An embedder that works for a number of batches and then does something else."""

    def __init__(self, batches, then):
        self.batches = batches
        self.then = then

    def embed(self, texts):
        if self.batches == 0:
            self.then()
        self.batches -= 1
        return np.ones((len(texts), DIMENSIONS), dtype=np.float32)


def crash():
    raise RuntimeError("simulated crash")


def test_a_crash_resumes_and_failure_leaves_the_document_alone(
    monkeypatch, sessions, processing, index_pages, document_id
):
    # 8 pages succeed. Every later attempt fails at once.
    failing = Failing(1, crash)
    monkeypatch.setattr(processing, "_search_index", SearchIndexService(lambda: failing))
    index_pages()
    assert index_state(sessions) == ([(JobStatus.FAILED, 3)], 12, 8)
    with sessions() as session:
        document = session.get_one(Document, document_id)
        assert (document.status, document.error_code) == (DocumentStatus.COMPLETED, None)
        events = session.scalars(select(ProcessingEvent.event_type)).all()
    assert "search_indexing_failed" in events
    assert "processing_failed" not in events

    # Tried again after an hour, not at once.
    monkeypatch.undo()
    index_pages()
    assert index_state(sessions)[1:] == (12, 8)
    with sessions() as session:
        session.execute(
            update(ProcessingJob).values(
                finished_at=ProcessingJob.finished_at - func.make_interval(0, 0, 0, 0, 2)
            )
        )
        session.commit()
    index_pages()
    assert index_state(sessions)[1:] == (0, 20)


def test_pages_deleted_while_indexing(
    monkeypatch, client, sessions, processing, index_pages, document_id
):
    def reprocess():
        with sessions() as session:
            session.execute(update(Document).values(status=DocumentStatus.NEEDS_REVIEW))
            session.commit()
        assert client.post(f"/api/v1/documents/{document_id}/reprocess").status_code == 202

    failing = Failing(1, reprocess)
    monkeypatch.setattr(processing, "_search_index", SearchIndexService(lambda: failing))
    index_pages()
    index_pages()
    jobs, waiting, indexed = index_state(sessions)
    assert (waiting, indexed) == (0, 20)
    assert all(status == JobStatus.SUCCEEDED for status, _ in jobs)


def test_wide_sheet(tmp_path, sessions, upload, run_jobs, index_pages):
    upload(workbook(tmp_path / "w.xlsx", {"S": [["text " * 50] * 40] * 30}))
    run_jobs()
    index_pages()
    assert index_state(sessions)[1:] == (0, 1)
