"""Invoices that the language model found, and the record of how they were found.

These rows are what the system read. They are never changed afterwards; what the checks find
and what a person corrects is stored separately. Use Invoice.current_value to read a value with its
correction.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt, IdMixin
from app.models.correction import Correction

if TYPE_CHECKING:
    from app.models.validation import InvoiceValidation

# Without a fixed precision PostgreSQL keeps every digit, so nothing is rounded.
_Amount = Numeric()


class Extraction(IdMixin, Base):
    """One run of the model over a document. Running it again adds a row and keeps the old one."""

    __tablename__ = "extractions"
    __table_args__ = (
        Index(
            "uq_extractions_current",
            "document_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        Index(None, "document_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    # The run whose invoices are shown. Set when the run finishes.
    is_current: Mapped[bool] = mapped_column(server_default="false")
    model_name: Mapped[str] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(32))
    invoice_count: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[CreatedAt]
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExtractionCall(IdMixin, Base):
    """One answer from the model, exactly as given.

    It is the audit record of the run. It also lets a run that stopped, for example at a daily
    limit, continue without paying for the same answers again.
    """

    __tablename__ = "extraction_calls"
    __table_args__ = (UniqueConstraint("extraction_id", "prompt_sha256"),)

    extraction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extractions.id", ondelete="CASCADE")
    )
    prompt_sha256: Mapped[str] = mapped_column(String(64))
    answer: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    duration_ms: Mapped[int]
    created_at: Mapped[CreatedAt]


class Invoice(IdMixin, Base):
    """An invoice found in a document. One document can hold several.

    Null means that no value could be accepted. field_details says why, for each field:
    {"total": {"state": "found", "text": "1,437.50", "reason": null, "source": {...}}}.
    """

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("extraction_id", "position"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_iso_code"),
        Index(None, "document_id"),
        Index(None, "invoice_date", "total"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    extraction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extractions.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    invoice_number: Mapped[str | None] = mapped_column(String(128), index=True)
    invoice_date: Mapped[date | None]
    supplier_name: Mapped[str | None] = mapped_column(Text)
    customer_name: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str | None] = mapped_column(String(3))
    subtotal: Mapped[Decimal | None] = mapped_column(_Amount)
    tax: Mapped[Decimal | None] = mapped_column(_Amount)
    total: Mapped[Decimal | None] = mapped_column(_Amount)
    field_details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    requires_review: Mapped[bool]
    created_at: Mapped[CreatedAt]

    line_items: Mapped[list[LineItem]] = relationship(
        order_by="LineItem.position", passive_deletes=True
    )
    validation: Mapped[InvoiceValidation | None] = relationship(
        back_populates="invoice", passive_deletes=True
    )
    # Always loaded, so that no reader forgets them. They are few.
    current_corrections: Mapped[list[Correction]] = relationship(
        primaryjoin="and_(Invoice.id == Correction.invoice_id, Correction.is_current)",
        viewonly=True,
        lazy="selectin",
    )

    def correction_of(self, field: str, item: LineItem | None = None) -> Correction | None:
        """The correction in force for a field of the invoice, or of one of its line items."""
        item_id = item.id if item else None
        for correction in self.current_corrections:
            if correction.field == field and correction.line_item_id == item_id:
                return correction
        return None

    def current_value(self, field: str, item: LineItem | None = None) -> Any:
        """What a person entered, or else what the system read."""
        row = item or self
        if correction := self.correction_of(field, item):
            return _parse(correction.corrected_value, type(row).__table__.c[field].type.python_type)
        return getattr(row, field)


def _parse(text: str | None, python_type: type) -> Any:
    if text is None:
        return None
    return date.fromisoformat(text) if python_type is date else python_type(text)


class LineItem(IdMixin, Base):
    __tablename__ = "line_items"
    __table_args__ = (UniqueConstraint("invoice_id", "position"),)

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    position: Mapped[int]
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(_Amount)
    unit_price: Mapped[Decimal | None] = mapped_column(_Amount)
    tax: Mapped[Decimal | None] = mapped_column(_Amount)
    line_total: Mapped[Decimal | None] = mapped_column(_Amount)
    field_details: Mapped[dict[str, Any]] = mapped_column(JSONB)
