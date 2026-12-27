"""Response shapes for validation results and comparisons. Amounts are strings."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from app.models import Invoice, InvoiceValidation, Verification
from app.models.enums import (
    ComparisonStatus,
    MatchStatus,
    Severity,
    ValidationRule,
    ValidationStatus,
    VerificationKind,
)
from app.schemas.invoices import SourceOut


class InvoiceReference(BaseModel):
    """Which invoice this is about, readable without looking up its id."""

    invoice_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    position: int = Field(description="Order of the invoice in its document")
    invoice_number: str | None
    supplier_name: str | None

    @classmethod
    def from_row(cls, invoice: Invoice, filename: str) -> Self:
        return cls(
            invoice_id=invoice.id,
            document_id=invoice.document_id,
            filename=filename,
            position=invoice.position,
            invoice_number=invoice.current_value("invoice_number"),
            supplier_name=invoice.current_value("supplier_name"),
        )


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rule: ValidationRule = Field(description="The type of problem")
    severity: Severity
    field: str | None
    line_item: int | None = Field(description="Position of the line item, if it is about one")
    description: str
    expected_value: str | None = Field(description="Null when it cannot be known")
    actual_value: str | None
    source_references: list[SourceOut]
    requires_review: bool
    verification_id: uuid.UUID | None = Field(
        description="The comparison with another invoice that found this"
    )


class ValidationOut(BaseModel):
    invoice: InvoiceReference
    status: ValidationStatus
    requires_review: bool
    checks: dict[str, Literal["passed", "failed", "not_checked"]] = Field(
        description="not_checked: the invoice does not show the amounts that the check needs"
    )
    findings: list[FindingOut]
    validated_at: datetime

    @classmethod
    def from_row(cls, row: InvoiceValidation, filename: str) -> Self:
        return cls(
            invoice=InvoiceReference.from_row(row.invoice, filename),
            status=row.status,
            requires_review=row.status != ValidationStatus.VALID,
            checks=row.checks,
            findings=[FindingOut.model_validate(finding) for finding in row.findings],
            validated_at=row.created_at,
        )


class ComparisonOut(BaseModel):
    field: str
    document_a_value: str | None
    document_b_value: str | None
    status: ComparisonStatus
    difference: str | None
    requires_review: bool


class VerificationOut(BaseModel):
    id: uuid.UUID
    kind: VerificationKind
    match_status: MatchStatus
    match_criteria: dict[str, Literal["same", "similar", "different", "unknown"]] = Field(
        description="Why these two are, or may be, the same invoice"
    )
    requires_review: bool
    document_a: InvoiceReference
    document_b: InvoiceReference
    comparisons: list[ComparisonOut]
    created_at: datetime

    @classmethod
    def from_row(cls, row: Verification, filename_a: str, filename_b: str) -> Self:
        return cls(
            id=row.id,
            kind=row.kind,
            match_status=row.match_status,
            match_criteria=row.match_criteria,
            requires_review=row.requires_review,
            document_a=InvoiceReference.from_row(row.invoice_a, filename_a),
            document_b=InvoiceReference.from_row(row.invoice_b, filename_b),
            comparisons=[ComparisonOut.model_validate(item) for item in row.comparisons],
            created_at=row.created_at,
        )


class UnmatchedInvoices(BaseModel):
    total: int
    items: list[InvoiceReference] = Field(description="The first 100")


class DocumentComparisonOut(BaseModel):
    """How the invoices of two documents relate. The matches are listed by /verifications."""

    document_a_id: uuid.UUID
    document_b_id: uuid.UUID
    matched: int = Field(description="Pairs that are the same invoice")
    possible: int = Field(description="Pairs that may be the same invoice")
    with_differences: int = Field(description="Matched pairs in which a value differs")
    only_in_a: UnmatchedInvoices
    only_in_b: UnmatchedInvoices
