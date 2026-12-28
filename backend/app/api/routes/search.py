"""Semantic search. Keyword search is part of the list of documents."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AfterValidator

from app.api.dependencies import SemanticSearchServiceDep, SessionDep
from app.api.routes.common import InvoiceFiltersDep, PageNumber, PageSize
from app.models.enums import DocumentStatus, FileType
from app.processing.text import clean_text
from app.schemas.common import Paginated
from app.schemas.search import SimilarDocumentOut
from app.services.overviews import summarize_invoices
from app.services.search import DocumentFilters

router = APIRouter(prefix="/search", tags=["Search"])


def _check_not_blank(text: str) -> str:
    text = clean_text(text).strip()
    if not text:
        raise ValueError("Enter what to search for")
    return text


@router.get("/semantic", summary="Search documents by meaning, closest first")
def search_by_meaning(
    service: SemanticSearchServiceDep,
    session: SessionDep,
    invoice_filters: InvoiceFiltersDep,
    q: Annotated[
        str,
        Query(max_length=200, description='A description, such as "office furniture"'),
        AfterValidator(_check_not_blank),
    ],
    page: PageNumber = 1,
    page_size: PageSize = 20,
    document_status: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    file_type: FileType | None = None,
) -> Paginated[SimilarDocumentOut]:
    """Finds a desk when you ask for office furniture. For numbers, names and exact words, use `q`
    of `GET /documents` instead.

    Every document gets a place in the order, so the last ones have little to do with the question.
    The filters are the same as those of `GET /documents`.
    """
    filters = DocumentFilters(status=document_status, file_type=file_type)
    found, total = service.find_documents(q, page, page_size, filters, invoice_filters)
    overviews = summarize_invoices(session, [item.document.id for item in found])
    return Paginated(
        items=[SimilarDocumentOut.from_result(item, overviews[item.document.id]) for item in found],
        page=page,
        page_size=page_size,
        total=total,
    )
