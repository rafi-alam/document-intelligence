"""People who may use the system, and their sign-ins."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt, IdMixin, enum_column
from app.models.enums import UserRole


class User(IdMixin, Base):
    """Users are switched off, never deleted, because the history refers to them."""

    __tablename__ = "users"

    # Always in lower case.
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(enum_column(UserRole, "role"))
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[CreatedAt]


class UserSession(IdMixin, Base):
    """One sign-in. Only a fingerprint of the token is stored, so a copy of the table opens
    nothing."""

    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[CreatedAt]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    user: Mapped[User] = relationship(lazy="joined", innerjoin=True)


class SignInAttempt(IdMixin, Base):
    """Recent attempts that did not succeed, to slow down guessing. Old ones are removed."""

    __tablename__ = "sign_in_attempts"
    __table_args__ = (Index(None, "username", "created_at"),)

    # As typed. It may not belong to any user.
    username: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[CreatedAt] = mapped_column(index=True)
