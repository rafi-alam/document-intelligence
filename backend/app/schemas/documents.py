"""Request and response shapes for the document endpoints."""

import uuid
from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DocumentStatus, FileType, JobStatus, JobType, TextSource
from app.schemas.common import ErrorDetail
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


class PageMatchOut(_FromDatabase):
    page_number: int
    sheet_name: str | None
    snippet: str | None = Field(description="Text around the first of the words")


class FoundDocumentOut(DocumentSummary):
    matches: list[PageMatchOut] = Field(
        default=[], description="With q: the first pages, up to three, that hold the words"
    )

    @classmethod
    def from_result(cls, result: FoundDocument) -> Self:
        found = cls.model_validate(result.document)
        found.matches = [PageMatchOut.model_validate(match) for match in result.matches]
        return found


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


class DocumentDetail(DocumentSummary):
    mime_type: str
    sha256: str
    file_metadata: dict[str, Any] | None
    warnings: list[WarningOut]
    latest_job: JobOut | None = None
    extraction: ExtractionOut | None = None


class PageOut(_FromDatabase):
    page_number: int
    text_source: TextSource
    content: str
    ocr_confidence: float | None
    sheet_name: str | None
    table_rows: list[dict[str, Any]] | None
    warnings: list[WarningOut]
    requires_review: bool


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
