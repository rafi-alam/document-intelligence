"""Endpoints for single invoices and their corrections."""

import uuid

from fastapi import APIRouter, status

from app.api.dependencies import AcceptanceServiceDep, CorrectionServiceDep, SearchServiceDep
from app.api.routes.common import NOT_FOUND, InvoiceFiltersDep, PageNumber, PageSize
from app.core.errors import ApiError
from app.schemas.common import ErrorResponse, Paginated
from app.schemas.corrections import CorrectionIn, CorrectionOut, CorrectionResult
from app.schemas.invoices import InvoiceOut
from app.schemas.validation import AcceptanceIn, ValidationOut
from app.services.errors import (
    AcceptanceNotFoundError,
    DocumentBusyError,
    FindingNotFoundError,
    InvoiceNotFoundError,
    LineItemNotFoundError,
    NothingToCorrectError,
    ValidationNotAllowedError,
)

router = APIRouter(prefix="/invoices", tags=["Invoices"])


def _invoice_not_found() -> ApiError:
    return ApiError(
        404,
        "invoice_not_found",
        "There is no invoice with this id. If the document was read again, its invoices have "
        "new ids.",
    )


def _document_busy() -> ApiError:
    return ApiError(
        409, "document_busy", "The document is being processed. Try again when that is done."
    )


@router.get("", summary="Search invoices, newest document first")
def list_invoices(
    service: SearchServiceDep,
    filters: InvoiceFiltersDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Paginated[InvoiceOut]:
    rows, total = service.find_invoices(page, page_size, filters)
    return Paginated(
        items=[InvoiceOut.from_row(*row) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{invoice_id}", summary="One invoice", responses=NOT_FOUND)
def get_invoice(invoice_id: uuid.UUID, service: SearchServiceDep) -> InvoiceOut:
    try:
        return InvoiceOut.from_row(*service.get_invoice(invoice_id))
    except InvoiceNotFoundError:
        raise _invoice_not_found() from None


@router.post(
    "/{invoice_id}/corrections",
    status_code=status.HTTP_201_CREATED,
    summary="Correct or confirm values of an invoice",
    responses={**NOT_FOUND, 409: {"model": ErrorResponse}},
)
def correct_invoice(
    invoice_id: uuid.UUID, body: CorrectionIn, service: CorrectionServiceDep
) -> CorrectionResult:
    """Send only the fields that change. Use null for a value that the document does not show, and
    send the same value again to confirm one that is marked uncertain.

    The extracted values are kept. The checks run again by themselves, without the language model.
    """
    try:
        invoice, document = service.correct(invoice_id, body.changes(), body.reason or None)
    except InvoiceNotFoundError:
        raise _invoice_not_found() from None
    except LineItemNotFoundError as error:
        raise ApiError(
            422, "line_item_not_found", f"The invoice has no line item {error.position}."
        ) from None
    except NothingToCorrectError:
        raise ApiError(422, "nothing_to_correct", "The invoice already has these values.") from None
    except ValidationNotAllowedError:
        raise _document_busy() from None
    return CorrectionResult(
        document_status=document.status, invoice=InvoiceOut.from_row(invoice, document)
    )


@router.get(
    "/{invoice_id}/corrections",
    summary="Every correction of an invoice, newest first",
    responses=NOT_FOUND,
)
def list_corrections(invoice_id: uuid.UUID, service: CorrectionServiceDep) -> list[CorrectionOut]:
    try:
        return [CorrectionOut.from_row(*row) for row in service.history(invoice_id)]
    except InvoiceNotFoundError:
        raise _invoice_not_found() from None


@router.post(
    "/{invoice_id}/acceptances",
    status_code=status.HTTP_201_CREATED,
    summary="Accept findings as they are",
    responses={**NOT_FOUND, 409: {"model": ErrorResponse}},
)
def accept_findings(
    invoice_id: uuid.UUID, body: AcceptanceIn, service: AcceptanceServiceDep
) -> ValidationOut:
    """For a finding that is no mistake, such as a total that includes a delivery charge.

    The `finding_ids` are in `/validations`. An accepted finding stays visible but no longer counts.
    It stays accepted for as long as the checks say exactly the same.
    """
    try:
        return ValidationOut.from_row(*service.accept(invoice_id, body.finding_ids, body.reason))
    except InvoiceNotFoundError:
        raise _invoice_not_found() from None
    except FindingNotFoundError:
        raise ApiError(
            404, "finding_not_found", "The invoice was checked again. Load its findings again."
        ) from None
    except DocumentBusyError:
        raise _document_busy() from None


@router.delete(
    "/{invoice_id}/acceptances/{acceptance_id}",
    summary="Take back that a finding was accepted",
    responses={**NOT_FOUND, 409: {"model": ErrorResponse}},
)
def withdraw_acceptance(
    invoice_id: uuid.UUID, acceptance_id: uuid.UUID, service: AcceptanceServiceDep
) -> ValidationOut:
    try:
        return ValidationOut.from_row(*service.withdraw(invoice_id, acceptance_id))
    except InvoiceNotFoundError:
        raise _invoice_not_found() from None
    except AcceptanceNotFoundError:
        raise ApiError(
            404, "acceptance_not_found", "This finding is not accepted, or not any more."
        ) from None
    except DocumentBusyError:
        raise _document_busy() from None
