"""Vectors for semantic search."""

import uuid

import numpy as np
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.semantic.embedding import DIMENSIONS


class PagePassage(Base):
    """A few lines of a page, as a vector. The text itself stays in document_pages.

    Every search reads all rows of the documents it looks at, so they are kept small.
    """

    __tablename__ = "page_passages"
    __table_args__ = (
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="offsets"),
    )

    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_pages.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    # The characters of DocumentPage.content, counted from 0. The end is not included.
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    # 2 bytes for each number instead of 4, which is exact enough for ranking.
    embedding: Mapped[np.ndarray] = mapped_column(HALFVEC(DIMENSIONS))
