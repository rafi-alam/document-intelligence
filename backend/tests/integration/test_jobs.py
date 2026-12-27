import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.models import Document, DocumentPage, ProcessingEvent, ProcessingJob
from app.models.enums import DocumentStatus, JobStatus, JobType
from app.services import processing as processing_module
from tests.sample_files import digital_pdf


@pytest.fixture
def document_id(tmp_path, upload):
    response = upload(digital_pdf(tmp_path / "a.pdf", pages=6))
    return uuid.UUID(response.json()["results"][0]["document"]["id"])


def state(sessions, document_id):
    with sessions() as session:
        document = session.get_one(Document, document_id)
        job = session.scalars(select(ProcessingJob)).one()
        pages = session.scalar(select(func.count()).select_from(DocumentPage))
        return document.status, job.status, job.attempts, pages


def make_reading_stop(monkeypatch, after_pages):
    """Simulate a crash partway through a document, and record which pages are read."""
    real_open = processing_module.open_reader
    pages_read = []

    class Crashing:
        def __init__(self, reader):
            self.reader = reader
            self.page_count = reader.page_count

        def pages(self, skip):
            for count, page in enumerate(self.reader.pages(skip)):
                if count == after_pages:
                    raise RuntimeError("simulated crash")
                pages_read.append(page.page_number)
                yield page

    class Context:
        def __init__(self, *arguments):
            self.inner = real_open(*arguments)

        def __enter__(self):
            return Crashing(self.inner.__enter__())

        def __exit__(self, *details):
            return self.inner.__exit__(*details)

    monkeypatch.setattr(processing_module, "open_reader", Context)
    return pages_read


def test_crash_is_retried_and_resumes_where_it_stopped(
    monkeypatch, sessions, processing, queue, document_id
):
    job_id = queue.jobs.pop()
    with monkeypatch.context() as patch:
        assert make_reading_stop(patch, after_pages=4) == []
        processing.run(job_id)
    assert state(sessions, document_id) == (DocumentStatus.QUEUED, JobStatus.QUEUED, 1, 4)
    assert queue.jobs == [job_id]

    processing.run(queue.jobs.pop())
    assert state(sessions, document_id) == (DocumentStatus.COMPLETED, JobStatus.SUCCEEDED, 2, 6)


def test_repeated_crashes_end_in_failure(
    monkeypatch, sessions, processing, queue, run_jobs, document_id
):
    make_reading_stop(monkeypatch, after_pages=0)
    run_jobs()
    assert state(sessions, document_id) == (DocumentStatus.FAILED, JobStatus.FAILED, 3, 0)
    with sessions() as session:
        events = session.scalars(
            select(ProcessingEvent.event_type).order_by(ProcessingEvent.created_at)
        ).all()
    assert events.count("retry_scheduled") == 2
    assert events[-1] == "processing_failed"


def test_a_repeated_message_does_nothing(sessions, processing, queue, document_id):
    job_id = queue.jobs.pop()
    processing.run(job_id)
    processing.run(job_id)
    assert state(sessions, document_id) == (DocumentStatus.COMPLETED, JobStatus.SUCCEEDED, 1, 6)


def test_only_one_active_job_for_each_document(sessions, document_id):
    with sessions() as session, pytest.raises(IntegrityError):
        session.add(ProcessingJob(document_id=document_id, job_type=JobType.TEXT_EXTRACTION))
        session.flush()


def age_job(sessions, status, minutes):
    with sessions() as session:
        session.execute(
            update(ProcessingJob).values(
                status=status,
                attempts=1 if status == JobStatus.RUNNING else 0,
                heartbeat_at=func.now() - timedelta(minutes=minutes),
            )
        )
        session.commit()


def test_job_of_a_dead_worker_is_recovered(sessions, processing, queue, document_id):
    job_id = queue.jobs.pop()
    age_job(sessions, JobStatus.RUNNING, minutes=5)
    assert processing.recover_lost_jobs(queue_is_empty=False) == 0
    age_job(sessions, JobStatus.RUNNING, minutes=11)
    assert processing.recover_lost_jobs(queue_is_empty=False) == 1
    processing.run(queue.jobs.pop())
    assert state(sessions, document_id) == (DocumentStatus.COMPLETED, JobStatus.SUCCEEDED, 2, 6)
    assert job_id


def test_lost_message_is_sent_again(sessions, processing, queue, document_id):
    job_id = queue.jobs.pop()
    age_job(sessions, JobStatus.QUEUED, minutes=2)
    assert processing.recover_lost_jobs(queue_is_empty=False) == 0
    assert processing.recover_lost_jobs(queue_is_empty=True) == 1
    assert queue.jobs == [job_id]


def test_worker_that_lost_its_job_stops_writing(
    monkeypatch, sessions, processing, queue, document_id
):
    """A frozen worker wakes up after the job was given to another one."""
    record = processing._record_progress

    def lose_job_at_page_three(session, job_id, attempt, current, total):
        if current == 3:
            with sessions() as other:
                other.execute(update(ProcessingJob).values(attempts=attempt + 1))
                other.commit()
        record(session, job_id, attempt, current, total)

    monkeypatch.setattr(processing, "_record_progress", lose_job_at_page_three)
    processing.run(queue.jobs.pop())
    assert state(sessions, document_id) == (DocumentStatus.PROCESSING, JobStatus.RUNNING, 2, 2)
    assert queue.jobs == []
