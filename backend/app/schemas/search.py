"""Response shapes for semantic search."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.documents import DocumentSummary, InvoicesOverviewOut, ListedDocument
from app.services.overviews import InvoicesOverview
from app.services.semantic_search import SimilarDocument


class PassageMatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_number: int
    sheet_name: str | None
    text: str
    similarity: float


class SimilarDocumentOut(ListedDocument):
    similarity: float = Field(
        description="1 is the same meaning, 0 none in common. Good matches are often only 0.2 to "
        "0.5, so use it to compare results, not as a percentage"
    )
    passages: list[PassageMatchOut] = Field(description="The closest passages, up to three")

    @classmethod
    def from_result(cls, result: SimilarDocument, overview: InvoicesOverview) -> Self:
        summary = DocumentSummary.model_validate(result.document)
        return cls(
            **summary.model_dump(),
            invoices=InvoicesOverviewOut.model_validate(overview),
            similarity=result.similarity,
            passages=[PassageMatchOut.model_validate(passage) for passage in result.passages],
        )
