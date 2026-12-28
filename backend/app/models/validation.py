"""What the checks found, stored apart from the invoices so that these stay as they were read."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt, IdMixin, enum_column
from app.models.acceptance import FINDING_IDENTITY, FindingAcceptance
from app.models.enums import (
    MatchStatus,
    Severity,
    ValidationRule,
    ValidationStatus,
    VerificationKind,
)
from app.models.invoice import Invoice


class InvoiceValidation(Base):
    """The outcome for one invoice. Checking it again replaces this row and its findings."""

    __tablename__ = "invoice_validations"
    # Finds copies of an invoice whose number is missing or misread.
    __table_args__ = (Index(None, "invoice_date", "total"),)

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[ValidationStatus] = mapped_column(
        enum_column(ValidationStatus, "status"),
        # Until the invoice was also compared with the others.
        server_default=ValidationStatus.NEEDS_REVIEW,
        index=True,
    )
    # {"total": "passed", "tax": "not_checked", ...}
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The values that were checked, corrections included, to find other copies of the invoice
    # quickly. Number and name are simplified.
    number_key: Mapped[str | None] = mapped_column(String(128), index=True)
    supplier_key: Mapped[str | None] = mapped_column(Text)
    invoice_date: Mapped[date | None]
    total: Mapped[Decimal | None] = mapped_column(Numeric())
    created_at: Mapped[CreatedAt] = mapped_column(index=True)

    invoice: Mapped[Invoice] = relationship(back_populates="validation")
    findings: Mapped[list[ValidationFinding]] = relationship(
        # First the invoice by itself, then each comparison.
        order_by="(ValidationFinding.verification_id.is_not(None), "
        "ValidationFinding.verification_id, ValidationFinding.position)",
        passive_deletes=True,
    )
    acceptances: Mapped[list[FindingAcceptance]] = relationship(
        primaryjoin="and_(InvoiceValidation.invoice_id == foreign(FindingAcceptance.invoice_id), "
        "FindingAcceptance.is_current)",
        viewonly=True,
    )

    def acceptance_of(self, finding: ValidationFinding) -> FindingAcceptance | None:
        for acceptance in self.acceptances:
            if all(
                getattr(acceptance, name) == getattr(finding, name) for name in FINDING_IDENTITY
            ):
                return acceptance
        return None


class Verification(IdMixin, Base):
    """Two invoices that are, or could be, the same one, compared field by field."""

    __tablename__ = "verifications"
    __table_args__ = (
        UniqueConstraint("invoice_a_id", "invoice_b_id"),
        CheckConstraint("invoice_a_id <> invoice_b_id", name="different_invoices"),
        Index(None, "invoice_b_id"),
    )

    kind: Mapped[VerificationKind] = mapped_column(enum_column(VerificationKind, "kind"))
    invoice_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    invoice_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    match_status: Mapped[MatchStatus] = mapped_column(enum_column(MatchStatus, "match_status"))
    # What linked the two: {"invoice_number": "same", "supplier_name": "similar", ...}
    match_criteria: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # [{"field": "total", "document_a_value": "1500.00", "document_b_value": "1550.00", ...}]
    comparisons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    requires_review: Mapped[bool]
    created_at: Mapped[CreatedAt] = mapped_column(index=True)

    invoice_a: Mapped[Invoice] = relationship(foreign_keys=[invoice_a_id])
    invoice_b: Mapped[Invoice] = relationship(foreign_keys=[invoice_b_id])


class ValidationFinding(IdMixin, Base):
    """One problem in one invoice."""

    __tablename__ = "validation_findings"
    __table_args__ = (Index(None, "invoice_id"), Index(None, "verification_id"))

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoice_validations.invoice_id", ondelete="CASCADE")
    )
    # Set when the problem was found by comparing two invoices. Goes away with the comparison.
    verification_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("verifications.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    rule: Mapped[ValidationRule] = mapped_column(enum_column(ValidationRule, "rule"), index=True)
    severity: Mapped[Severity] = mapped_column(enum_column(Severity, "severity"))
    field: Mapped[str | None] = mapped_column(String(64))
    line_item: Mapped[int | None]
    description: Mapped[str] = mapped_column(Text)
    expected_value: Mapped[str | None] = mapped_column(Text)
    actual_value: Mapped[str | None] = mapped_column(Text)
    source_references: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    requires_review: Mapped[bool]
