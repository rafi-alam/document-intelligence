"""Response shape for the overview numbers."""

from pydantic import BaseModel, Field

from app.models.enums import DocumentStatus, JobType, ValidationStatus


class DocumentStatistics(BaseModel):
    total: int
    by_status: dict[DocumentStatus, int]
    pages: int = Field(description="Pages read so far")
    pages_to_index: int = Field(description="Pages that semantic search does not find yet")


class InvoiceStatistics(BaseModel):
    total: int
    by_validation_status: dict[ValidationStatus, int]


class StatisticsOut(BaseModel):
    documents: DocumentStatistics
    invoices: InvoiceStatistics
    average_seconds: dict[JobType, float | None] = Field(
        description="How long each kind of job takes, without waiting. Null when none succeeded"
    )
