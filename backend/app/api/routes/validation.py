"""Endpoints for validation results and for comparisons between documents."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import ValidationResultServiceDep
from app.api.routes.common import NOT_FOUND, PageNumber, PageSize, document_not_found
from app.models.enums import MatchStatus, ValidationStatus, VerificationKind
from app.schemas.common import Paginated
from app.schemas.validation import (
    DocumentComparisonOut,
    InvoiceReference,
    UnmatchedInvoices,
    ValidationOut,
    VerificationOut,
)
from app.services.errors import DocumentNotFoundError
from app.services.validation_results import Unmatched

router = APIRouter(tags=["Validation"])

DocumentFilter = Annotated[uuid.UUID | None, Query(description="Leave empty for all documents")]


@router.get("/validations", summary="What the checks found in each invoice", responses=NOT_FOUND)
def list_validations(
    service: ValidationResultServiceDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
    document_id: DocumentFilter = None,
    status: ValidationStatus | None = None,
) -> Paginated[ValidationOut]:
    """Newest document first. An invoice that is not valid has to be checked by a person."""
    try:
        rows, total = service.list_validations(page, page_size, document_id, status)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return Paginated(
        items=[ValidationOut.from_row(row, filename) for row, filename in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/verifications",
    summary="Invoices that appear more than once, compared field by field",
    responses=NOT_FOUND,
)
def list_verifications(
    service: ValidationResultServiceDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
    document_id: DocumentFilter = None,
    other_document_id: DocumentFilter = None,
    kind: VerificationKind | None = None,
    match_status: MatchStatus | None = None,
    requires_review: bool | None = None,
    invoice_id: Annotated[uuid.UUID | None, Query(description="Only pairs with this one")] = None,
) -> Paginated[VerificationOut]:
    """PDF to PDF and PDF to Excel. Every new document is compared with all earlier ones."""
    try:
        rows, total = service.list_verifications(
            page,
            page_size,
            document_id,
            other_document_id,
            kind,
            match_status,
            requires_review,
            invoice_id,
        )
    except DocumentNotFoundError:
        raise document_not_found() from None
    return Paginated(
        items=[VerificationOut.from_row(*row) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/verifications/summary",
    summary="How the invoices of two documents relate",
    responses=NOT_FOUND,
)
def compare_documents(
    document_a_id: uuid.UUID, document_b_id: uuid.UUID, service: ValidationResultServiceDep
) -> DocumentComparisonOut:
    """For example, which invoices of a PDF are not in an Excel list."""
    try:
        result = service.compare_documents(document_a_id, document_b_id)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return DocumentComparisonOut(
        document_a_id=document_a_id,
        document_b_id=document_b_id,
        matched=result.matched,
        possible=result.possible,
        with_differences=result.with_differences,
        only_in_a=_to_unmatched(result.only_in_a),
        only_in_b=_to_unmatched(result.only_in_b),
    )


def _to_unmatched(unmatched: Unmatched) -> UnmatchedInvoices:
    return UnmatchedInvoices(
        total=unmatched.total,
        items=[InvoiceReference.from_row(*row) for row in unmatched.invoices],
    )
