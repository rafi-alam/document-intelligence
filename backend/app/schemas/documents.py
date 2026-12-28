"""Request and response shapes for the document endpoints."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from app.models import Document, Extraction, ProcessingJob
from app.models.enums import (
    DocumentStatus,
    FileType,
    JobStatus,
    JobType,
    Severity,
    TextSource,
    ValidationStatus,
)
from app.schemas.common import ErrorDetail
from app.services.overviews import InvoicesOverview
from app.services.search import FoundDocument


class _FromDatabase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WarningOut(BaseModel):
    code: str
    message: str


class DocumentSummary(_FromDatabase):
    id: uuid.UUID
    original_filename: str
    file_type: FileType
    size_bytes: int
    status: DocumentStatus
    page_count: int | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    processed_at: datetime | None


class InvoiceBriefOut(_FromDatabase):
    """Values in force, corrections included."""

    invoice_number: str | None
    invoice_date: date | None
    supplier_name: str | None
    total: Decimal | None
    currency: str | None


class InvoicesOverviewOut(_FromDatabase):
    count: int
    validation_status: ValidationStatus | None = Field(
        description="The worst outcome among the invoices. Null while the checks have not run"
    )
    problem: str | None = Field(description="The most serious finding that nobody accepted")
    only: InvoiceBriefOut | None = Field(description="The invoice, if there is exactly one")


class ListedDocument(DocumentSummary):
    """A document as lists show it."""

    invoices: InvoicesOverviewOut


class PageMatchOut(_FromDatabase):
    page_number: int
    sheet_name: str | None
    snippet: str | None = Field(description="Text around the first of the words")


class FoundDocumentOut(ListedDocument):
    matches: list[PageMatchOut] = Field(
        default=[], description="With q: the first pages, up to three, that hold the words"
    )

    @classmethod
    def from_result(cls, result: FoundDocument, overview: InvoicesOverview) -> Self:
        summary = DocumentSummary.model_validate(result.document)
        return cls(
            **summary.model_dump(),
            invoices=InvoicesOverviewOut.model_validate(overview),
            matches=[PageMatchOut.model_validate(match) for match in result.matches],
        )


class JobOut(_FromDatabase):
    id: uuid.UUID
    job_type: JobType
    status: JobStatus
    attempts: int
    progress_current: int
    progress_total: int | None
    error_code: str | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None


class ExtractionOut(_FromDatabase):
    """The run that produced the invoices shown for a document."""

    id: uuid.UUID
    model_name: str
    prompt_version: str
    invoice_count: int
    finished_at: datetime | None


class DocumentDetail(ListedDocument):
    mime_type: str
    sha256: str
    file_metadata: dict[str, Any] | None
    warnings: list[WarningOut]
    latest_job: JobOut | None
    extraction: ExtractionOut | None

    @classmethod
    def from_rows(
        cls,
        document: Document,
        overview: InvoicesOverview,
        job: ProcessingJob | None,
        extraction: Extraction | None,
    ) -> Self:
        return cls(
            **DocumentSummary.model_validate(document).model_dump(),
            invoices=InvoicesOverviewOut.model_validate(overview),
            mime_type=document.mime_type,
            sha256=document.sha256,
            file_metadata=document.file_metadata,
            warnings=[WarningOut.model_validate(warning) for warning in document.warnings],
            latest_job=JobOut.model_validate(job) if job else None,
            extraction=ExtractionOut.model_validate(extraction) if extraction else None,
        )


class PageOut(_FromDatabase):
    page_number: int
    text_source: TextSource
    content: str
    ocr_confidence: float | None
    sheet_name: str | None
    table_rows: list[dict[str, Any]] | None
    warnings: list[WarningOut]
    requires_review: bool


class InvoiceRowsOut(_FromDatabase):
    position: int = Field(description="Order of the invoice in its document")
    validation_status: ValidationStatus | None
    rows: list[int]
    open_cells: dict[str, Severity] = Field(
        description="Cells with a finding that nobody accepted, such as H2"
    )


class SheetPageOut(_FromDatabase):
    title_row: int | None = Field(description="The row with the column titles, if there is one")
    titles: dict[str, str] = Field(description="Title of each column, by its letter")
    invoices: list[InvoiceRowsOut]


class EventOut(_FromDatabase):
    event_type: str
    message: str
    details: dict[str, Any] | None
    username: str | None = Field(description="Null for what the system did by itself")
    created_at: datetime


class UploadResult(BaseModel):
    filename: str
    status: Literal["accepted", "duplicate", "rejected"]
    # The new document, or for a duplicate the one that is already stored.
    document: DocumentSummary | None = None
    error: ErrorDetail | None = None


class UploadResponse(BaseModel):
    results: list[UploadResult]
