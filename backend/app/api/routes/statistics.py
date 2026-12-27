"""Overview numbers for the dashboard."""

from fastapi import APIRouter

from app.api.dependencies import SessionDep
from app.schemas.statistics import DocumentStatistics, InvoiceStatistics, StatisticsOut
from app.services.statistics import collect_statistics

router = APIRouter(prefix="/statistics", tags=["Statistics"])


@router.get("", summary="Counts by status, and processing times")
def get_statistics(session: SessionDep) -> StatisticsOut:
    result = collect_statistics(session)
    return StatisticsOut(
        documents=DocumentStatistics(
            total=sum(result.documents.values()),
            by_status=result.documents,
            pages=result.page_count,
            pages_to_index=result.pages_to_index,
        ),
        invoices=InvoiceStatistics(
            total=result.invoice_count, by_validation_status=result.invoices
        ),
        average_seconds=result.seconds,
    )
