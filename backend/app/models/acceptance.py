"""Findings that a person looked at and accepted as they are."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, enum_column
from app.models.enums import ValidationRule
from app.models.user import User


class FindingAcceptance(IdMixin, Base):
    """One accepted finding, and why.

    Findings are replaced each time an invoice is checked, so this does not point to one. It holds
    what the finding said. As long as the checks say the same again, it stays accepted; if a value
    changes, the new finding needs a new look.
    """

    __tablename__ = "finding_acceptances"
    __table_args__ = (Index(None, "invoice_id"),)

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    rule: Mapped[ValidationRule] = mapped_column(enum_column(ValidationRule, "rule"))
    field: Mapped[str | None] = mapped_column(String(64))
    line_item: Mapped[int | None]
    description: Mapped[str] = mapped_column(Text)
    expected_value: Mapped[str | None] = mapped_column(Text)
    actual_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    # False once a person took it back.
    is_current: Mapped[bool] = mapped_column(server_default="true")
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    user: Mapped[User | None] = relationship(lazy="joined")

    @property
    def username(self) -> str | None:
        return self.user.username if self.user else None


# What makes a finding the same one after the invoice is checked again.
FINDING_IDENTITY = (
    "invoice_id",
    "rule",
    "field",
    "line_item",
    "description",
    "expected_value",
    "actual_value",
)
