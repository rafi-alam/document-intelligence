"""Uploaded files, the text read from them, and the work done on them."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt, IdMixin, enum_column
from app.models.enums import DocumentStatus, FileType, JobStatus, JobType, TextSource
from app.models.user import User


class Document(IdMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (CheckConstraint("size_bytes > 0", name="size_positive"),)

    original_filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[FileType] = mapped_column(enum_column(FileType, "file_type"))
    mime_type: Mapped[str] = mapped_column(String(128))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # Fingerprint of the contents. Unique, so one file is never stored or processed twice.
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    # Path relative to the upload folder. Never built from the uploaded name.
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)

    status: Mapped[DocumentStatus] = mapped_column(
        enum_column(DocumentStatus, "status"), server_default=DocumentStatus.QUEUED, index=True
    )
    page_count: Mapped[int | None]
    # Facts read from the file itself, such as the PDF producer or the sheet names.
    file_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Problems that did not stop processing, as a list of {code, message}.
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Whether reading the text left doubts, apart from any doubts about the invoices in it.
    text_requires_review: Mapped[bool] = mapped_column(server_default="false")
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[CreatedAt] = mapped_column(index=True)
    updated_at: Mapped[CreatedAt] = mapped_column(onupdate=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentPage(IdMixin, Base):
    """Text of one page. A spreadsheet is stored in blocks of rows, one "page" per block."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number"),
        CheckConstraint("page_number > 0", name="page_number_positive"),
        CheckConstraint("ocr_confidence BETWEEN 0 AND 1", name="ocr_confidence_range"),
        Index(None, "search_vector", postgresql_using="gin"),
        Index(
            "ix_document_pages_not_indexed",
            "document_id",
            postgresql_where=text("indexed_at IS NULL"),
        ),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    page_number: Mapped[int]
    text_source: Mapped[TextSource] = mapped_column(enum_column(TextSource, "text_source"))
    content: Mapped[str] = mapped_column(Text)
    # The words of the page, for keyword search. Punctuation separates words, so that INV-20417 is
    # also found by 20417. PostgreSQL allows 1 MB of words, which the first 200,000 characters
    # cannot exceed in practice.
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            r"to_tsvector('simple', regexp_replace(left(content, 200000), '[\W_]+', ' ', 'g'))",
            persisted=True,
        ),
        deferred=True,
    )
    ocr_confidence: Mapped[float | None]
    # Spreadsheets only. Rows look like {"row": 5, "cells": {"A": "INV-1", "C": 1500}}.
    sheet_name: Mapped[str | None] = mapped_column(String(255))
    table_rows: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    requires_review: Mapped[bool] = mapped_column(server_default="false")
    # When the passages for semantic search were stored. A page without text has none.
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class ProcessingJob(IdMixin, Base):
    """One background task for a document. This table, not Redis, is the record of the work."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        # Duplicate job prevention: one active job of each type per document.
        Index(
            "uq_processing_jobs_active",
            "document_id",
            "job_type",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index(None, "document_id"),
        Index(None, "status", "heartbeat_at"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    job_type: Mapped[JobType] = mapped_column(enum_column(JobType, "job_type"))
    status: Mapped[JobStatus] = mapped_column(
        enum_column(JobStatus, "status"), server_default=JobStatus.QUEUED
    )
    attempts: Mapped[int] = mapped_column(server_default="0")
    progress_current: Mapped[int] = mapped_column(server_default="0")
    progress_total: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    # Moves forward when the job is queued, started, or makes progress.
    heartbeat_at: Mapped[CreatedAt]
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProcessingEvent(IdMixin, Base):
    """History of a document: one row for each thing that happened to it."""

    __tablename__ = "processing_events"
    __table_args__ = (Index(None, "document_id", "created_at"),)

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("processing_jobs.id", ondelete="SET NULL")
    )
    # The person who asked for it. Null for what the system did by itself.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # clock_timestamp, so that events written in one transaction keep their order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    user: Mapped[User | None] = relationship(lazy="joined")

    @property
    def username(self) -> str | None:
        return self.user.username if self.user else None
