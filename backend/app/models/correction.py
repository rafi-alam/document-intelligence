"""Values that a person entered in place of what the system read."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin
from app.models.user import User


class Correction(IdMixin, Base):
    """One change to one field. A later change adds a row, so all rows together are the history."""

    __tablename__ = "corrections"
    __table_args__ = (
        # One correction in force for each field. line_item_id is null for fields of the invoice.
        Index(
            "uq_corrections_current",
            "invoice_id",
            "line_item_id",
            "field",
            unique=True,
            postgresql_where=text("is_current"),
            postgresql_nulls_not_distinct=True,
        ),
        Index(None, "invoice_id", "created_at"),
        Index(None, "line_item_id"),
    )

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    line_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("line_items.id", ondelete="CASCADE")
    )
    field: Mapped[str] = mapped_column(String(64))
    # As text: 1437.50 or 2026-11-03. Null means that the document does not show the value.
    previous_value: Mapped[str | None] = mapped_column(Text)
    corrected_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(server_default="true")
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # clock_timestamp, so that changes saved together keep their order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    user: Mapped[User | None] = relationship(lazy="joined")

    @property
    def username(self) -> str | None:
        return self.user.username if self.user else None
