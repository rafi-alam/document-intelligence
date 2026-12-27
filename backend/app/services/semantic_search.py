"""Finds documents by what their text means, not by the words it uses."""

import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage, PagePassage
from app.semantic.embedding import Embedder
from app.services.search import DocumentFilters, InvoiceFilters, filter_documents

_PASSAGES_SHOWN = 3


@dataclass(frozen=True)
class PassageMatch:
    page_number: int
    sheet_name: str | None
    text: str
    similarity: float


@dataclass(frozen=True)
class SimilarDocument:
    document: Document
    # The closest first. Never empty.
    passages: list[PassageMatch]

    @property
    def similarity(self) -> float:
        return self.passages[0].similarity


class SemanticSearchService:
    def __init__(self, session: Session, embedder: Embedder) -> None:
        self._session = session
        self._embedder = embedder

    def find_documents(
        self,
        meaning: str,
        page: int,
        page_size: int,
        filters: DocumentFilters,
        invoice_filters: InvoiceFilters,
    ) -> tuple[list[SimilarDocument], int]:
        """The closest first. A document is as close as its closest passage.

        The number is that of all indexed documents that pass the filters, near or not.
        """
        [vector] = self._embedder.embed([meaning])
        candidates = filter_documents(filters, invoice_filters).where(
            select(PagePassage.page_id).where(PagePassage.document_id == Document.id).exists()
        )
        distance = func.min(PagePassage.embedding.cosine_distance(vector))
        # Compares with every passage instead of using an approximate index. That is fast enough
        # (see docs/search.md), and filters cannot make it miss anything.
        ranked = (
            select(PagePassage.document_id)
            .where(PagePassage.document_id.in_(candidates.with_only_columns(Document.id)))
            .group_by(PagePassage.document_id)
            .order_by(distance, PagePassage.document_id)
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        document_ids = self._session.scalars(ranked).all()
        documents = {
            document.id: document
            for document in self._session.scalars(
                select(Document).where(Document.id.in_(document_ids))
            )
        }
        passages = self._closest_passages(document_ids, vector)
        found = [
            SimilarDocument(documents[document_id], passages[document_id])
            for document_id in document_ids
            if document_id in passages
        ]
        total = self._session.scalar(
            candidates.with_only_columns(func.count(), maintain_column_froms=True)
        )
        return found, total or 0

    def _closest_passages(
        self, document_ids: Any, vector: np.ndarray
    ) -> dict[uuid.UUID, list[PassageMatch]]:
        distance = PagePassage.embedding.cosine_distance(vector).label("distance")
        place = func.row_number().over(partition_by=PagePassage.document_id, order_by=distance)
        ranked = (
            select(PagePassage, distance, place.label("place"))
            .where(PagePassage.document_id.in_(document_ids))
            .subquery()
        )
        start, end = ranked.c.start_offset, ranked.c.end_offset
        rows = self._session.execute(
            select(
                ranked.c.document_id,
                DocumentPage.page_number,
                DocumentPage.sheet_name,
                func.substr(DocumentPage.content, start + 1, end - start),
                ranked.c.distance,
            )
            .join(DocumentPage, DocumentPage.id == ranked.c.page_id)
            .where(ranked.c.place <= _PASSAGES_SHOWN)
            .order_by(ranked.c.document_id, ranked.c.place)
        )
        matches: dict[uuid.UUID, list[PassageMatch]] = {}
        for document_id, page_number, sheet_name, text, distance_value in rows:
            similarity = round(1 - distance_value, 3)
            matches.setdefault(document_id, []).append(
                PassageMatch(page_number, sheet_name, " ".join(text.split()), similarity)
            )
        return matches
