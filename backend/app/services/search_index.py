"""Prepares the text of documents for semantic search.

It runs beside the other jobs: a document is finished without it, and only cannot be found by
meaning yet.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import exists, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage, PagePassage, ProcessingJob
from app.models.enums import JobStatus, JobType
from app.semantic.embedding import Embedder
from app.semantic.passages import split_into_passages

_PAGES_PER_BATCH = 8
_MOST_NEW_JOBS = 100
_RETRY_FAILED_AFTER = timedelta(hours=1)

# Called with the number of pages done. Commits, and raises if the job was taken away.
type ReportProgress = Callable[[int], None]


@dataclass(frozen=True)
class IndexSummary:
    page_count: int
    passage_count: int


class SearchIndexService:
    def __init__(self, get_embedder: Callable[[], Embedder]) -> None:
        """The model is only loaded when there is something to index."""
        self._get_embedder = get_embedder

    def run(
        self, session: Session, document_id: uuid.UUID, report_progress: ReportProgress
    ) -> IndexSummary:
        """Index every page that is not indexed yet. The caller commits the end."""
        embedder = self._get_embedder()
        page_count = passage_count = 0
        while True:
            pages = session.execute(
                select(DocumentPage.id, DocumentPage.content)
                .where(DocumentPage.document_id == document_id, DocumentPage.indexed_at.is_(None))
                .order_by(DocumentPage.page_number)
                .limit(_PAGES_PER_BATCH)
            ).all()
            # Ends the transaction, so that no database connection is held while the model works.
            session.commit()
            if not pages:
                return IndexSummary(page_count, passage_count)

            found = [
                (page_id, position, passage, content[passage.start : passage.end])
                for page_id, content in pages
                for position, passage in enumerate(split_into_passages(content), start=1)
            ]
            vectors = embedder.embed([text for *_, text in found])
            # Processing the document again may have deleted these pages in the meantime.
            remaining = set(
                session.scalars(
                    select(DocumentPage.id)
                    .where(DocumentPage.id.in_([page_id for page_id, _ in pages]))
                    .with_for_update()
                )
            )
            rows = [
                {
                    "page_id": page_id,
                    "position": position,
                    "document_id": document_id,
                    "start_offset": passage.start,
                    "end_offset": passage.end,
                    "embedding": vector,
                }
                for (page_id, position, passage, _), vector in zip(found, vectors, strict=True)
                if page_id in remaining
            ]
            if rows:
                session.execute(insert(PagePassage), rows)
            session.execute(
                update(DocumentPage)
                .where(DocumentPage.id.in_(remaining))
                .values(indexed_at=func.now())
                .execution_options(synchronize_session=False)
            )
            page_count += len(remaining)
            passage_count += len(rows)
            report_progress(page_count)


def add_index_jobs(session: Session) -> list[uuid.UUID]:
    """Add a job for each document with pages that are not indexed, and return the job ids.

    New documents and those from before semantic search existed are found in the same way.
    """
    has_job = exists().where(
        ProcessingJob.document_id == Document.id,
        ProcessingJob.job_type == JobType.SEARCH_INDEXING,
        or_(
            ProcessingJob.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)),
            (ProcessingJob.status == JobStatus.FAILED)
            & (ProcessingJob.finished_at > func.now() - _RETRY_FAILED_AFTER),
        ),
    )
    waiting = select(DocumentPage.document_id).where(DocumentPage.indexed_at.is_(None))
    documents = session.scalars(
        select(Document.id)
        # Without a page count, the text is still being read.
        .where(Document.id.in_(waiting), Document.page_count.is_not(None), ~has_job)
        .order_by(Document.created_at.desc())
        .limit(_MOST_NEW_JOBS)
    ).all()
    if not documents:
        return []
    job_ids = session.scalars(
        postgresql_insert(ProcessingJob)
        .values(
            [
                {"document_id": document_id, "job_type": JobType.SEARCH_INDEXING}
                for document_id in documents
            ]
        )
        # Another scheduler may have been faster.
        .on_conflict_do_nothing()
        .returning(ProcessingJob.id)
    ).all()
    session.commit()
    return list(job_ids)
