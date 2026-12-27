"""Numbers for an overview of the system."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Document,
    DocumentPage,
    Extraction,
    Invoice,
    InvoiceValidation,
    ProcessingJob,
)
from app.models.enums import DocumentStatus, JobStatus, JobType, ValidationStatus


@dataclass(frozen=True)
class Statistics:
    documents: dict[DocumentStatus, int]
    page_count: int
    # Pages that semantic search does not find yet.
    pages_to_index: int
    invoice_count: int
    # Invoices whose checks have not run yet are in none of these.
    invoices: dict[ValidationStatus, int]
    # Average of the jobs that succeeded. None when there are none.
    seconds: dict[JobType, float | None]


def collect_statistics(session: Session) -> Statistics:
    documents = session.execute(
        select(Document.status, func.count(), func.sum(Document.page_count)).group_by(
            Document.status
        )
    ).all()
    invoices = session.execute(
        select(InvoiceValidation.status, func.count())
        .select_from(Invoice)
        .join(Extraction, Extraction.id == Invoice.extraction_id)
        .outerjoin(InvoiceValidation, InvoiceValidation.invoice_id == Invoice.id)
        .where(Extraction.is_current)
        .group_by(InvoiceValidation.status)
    ).all()
    duration = func.extract("epoch", ProcessingJob.finished_at - ProcessingJob.started_at)
    seconds = session.execute(
        select(ProcessingJob.job_type, func.avg(duration))
        .where(ProcessingJob.status == JobStatus.SUCCEEDED)
        .group_by(ProcessingJob.job_type)
    ).all()

    pages_to_index = session.scalar(
        select(func.count()).select_from(DocumentPage).where(DocumentPage.indexed_at.is_(None))
    )

    by_status = {status: count for status, count, _ in documents}
    by_outcome = {status: count for status, count in invoices}
    by_type = {job_type: float(average) for job_type, average in seconds}
    return Statistics(
        documents={status: by_status.get(status, 0) for status in DocumentStatus},
        page_count=sum(pages or 0 for _, _, pages in documents),
        pages_to_index=pages_to_index or 0,
        invoice_count=sum(by_outcome.values()),
        invoices={status: by_outcome.get(status, 0) for status in ValidationStatus},
        seconds={
            job_type: round(by_type[job_type], 2) if job_type in by_type else None
            for job_type in JobType
        },
    )
