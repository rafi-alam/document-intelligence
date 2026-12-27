"""Parameters and errors that several routes share."""

from datetime import date
from typing import Annotated, Any

from fastapi import Depends, Query
from pydantic import AfterValidator

from app.core.errors import ApiError
from app.models.enums import ValidationStatus
from app.processing.text import clean_text
from app.schemas.common import ErrorResponse
from app.services.search import InvoiceFilters


def _clean(text: str | None) -> str | None:
    return clean_text(text) if text else None


PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
# PostgreSQL refuses some characters, also in a search.
SearchText = Annotated[str | None, Query(max_length=200), AfterValidator(_clean)]


def get_invoice_filters(
    invoice_number: SearchText = None,
    supplier: SearchText = None,
    date_from: Annotated[date | None, Query(description="First invoice date, YYYY-MM-DD")] = None,
    date_to: Annotated[date | None, Query(description="Last invoice date, YYYY-MM-DD")] = None,
    validation_status: ValidationStatus | None = None,
) -> InvoiceFilters:
    """A part of the number or name is enough."""
    return InvoiceFilters(invoice_number, supplier, date_from, date_to, validation_status)


InvoiceFiltersDep = Annotated[InvoiceFilters, Depends(get_invoice_filters)]

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorResponse}}


def document_not_found() -> ApiError:
    return ApiError(404, "document_not_found", "There is no document with this id.")
