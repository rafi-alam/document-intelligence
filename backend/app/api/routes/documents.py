"""Document endpoints: HTTP only, the work happens in DocumentService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile, status

from app.api.dependencies import DocumentServiceDep, SettingsDep
from app.api.routes.common import NOT_FOUND, PageNumber, PageSize, document_not_found
from app.core.errors import ApiError
from app.models.enums import DocumentStatus
from app.schemas.common import ErrorDetail, ErrorResponse, Paginated
from app.schemas.documents import (
    DocumentDetail,
    DocumentSummary,
    EventOut,
    ExtractionOut,
    JobOut,
    PageOut,
    UploadResponse,
    UploadResult,
)
from app.schemas.invoices import InvoiceOut
from app.services.documents import UploadOutcome
from app.services.errors import (
    DocumentNotFoundError,
    ExtractionNotAllowedError,
    LlmNotConfiguredError,
    ReprocessNotAllowedError,
    ValidationNotAllowedError,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


def _to_result(outcome: UploadOutcome) -> UploadResult:
    if outcome.error:
        return UploadResult(
            filename=outcome.filename,
            status="rejected",
            error=ErrorDetail(code=outcome.error.code, message=outcome.error.message),
        )
    return UploadResult(
        filename=outcome.filename,
        status="duplicate" if outcome.is_duplicate else "accepted",
        document=DocumentSummary.model_validate(outcome.document),
    )


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload one or more files",
    responses={
        200: {"model": UploadResponse, "description": "Every valid file was already stored"},
        413: {"model": ErrorResponse, "description": "The whole request is too large"},
        422: {"model": UploadResponse, "description": "Every file was rejected"},
    },
)
def upload_documents(
    files: Annotated[list[UploadFile], File(description="PDF, JPG, PNG, TIFF, XLSX, XLS or CSV")],
    service: DocumentServiceDep,
    settings: SettingsDep,
    response: Response,
) -> UploadResponse:
    """Each file gets its own result, so one bad file does not stop the others.

    202 means that at least one file was accepted for processing.
    """
    if len(files) > settings.max_files_per_upload:
        raise ApiError(
            422,
            "too_many_files",
            f"Upload at most {settings.max_files_per_upload} files at a time.",
        )
    results = [_to_result(service.upload(file.filename, file.file)) for file in files]
    statuses = {result.status for result in results}
    if "accepted" not in statuses:
        response.status_code = 200 if "duplicate" in statuses else 422
    return UploadResponse(results=results)


@router.get("", summary="List documents, newest first")
def list_documents(
    service: DocumentServiceDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
    document_status: Annotated[DocumentStatus | None, Query(alias="status")] = None,
) -> Paginated[DocumentSummary]:
    items, total = service.list_documents(page, page_size, document_status)
    return Paginated(
        items=[DocumentSummary.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{document_id}", summary="Status and details of a document", responses=NOT_FOUND)
def get_document(document_id: uuid.UUID, service: DocumentServiceDep) -> DocumentDetail:
    try:
        document = service.get(document_id)
    except DocumentNotFoundError:
        raise document_not_found() from None
    detail = DocumentDetail.model_validate(document)
    if job := service.latest_job(document_id):
        detail.latest_job = JobOut.model_validate(job)
    if extraction := service.current_extraction(document_id):
        detail.extraction = ExtractionOut.model_validate(extraction)
    return detail


@router.get("/{document_id}/pages", summary="Extracted text, page by page", responses=NOT_FOUND)
def list_document_pages(
    document_id: uuid.UUID,
    service: DocumentServiceDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Paginated[PageOut]:
    try:
        items, total = service.list_pages(document_id, page, page_size)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return Paginated(
        items=[PageOut.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{document_id}/invoices",
    summary="Invoices found in a document, as structured data",
    responses=NOT_FOUND,
)
def list_document_invoices(
    document_id: uuid.UUID,
    service: DocumentServiceDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Paginated[InvoiceOut]:
    """Each field has a value and a state: found, missing, unreadable or uncertain.

    A value is null unless it was found in the document. The source says where.
    """
    try:
        items, total = service.list_invoices(document_id, page, page_size)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return Paginated(
        items=[InvoiceOut.from_row(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/{document_id}/extraction",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Find the invoices in a document whose text is already read",
    responses={**NOT_FOUND, 409: {"model": ErrorResponse}},
)
def extract_document_invoices(
    document_id: uuid.UUID, service: DocumentServiceDep
) -> DocumentSummary:
    """Runs by itself after an upload. Use this for documents uploaded before the language model
    was set up, or to try again with another model."""
    try:
        return DocumentSummary.model_validate(service.extract_invoices(document_id))
    except DocumentNotFoundError:
        raise document_not_found() from None
    except LlmNotConfiguredError:
        raise ApiError(
            409, "llm_not_configured", "No language model is set up. Add its key to the .env file."
        ) from None
    except ExtractionNotAllowedError:
        raise ApiError(
            409,
            "extraction_not_allowed",
            "The document is still being processed, or its text could not be read.",
        ) from None


@router.post(
    "/{document_id}/validation",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Check the invoices of a document again",
    responses={**NOT_FOUND, 409: {"model": ErrorResponse}},
)
def validate_document_invoices(
    document_id: uuid.UUID, service: DocumentServiceDep
) -> DocumentSummary:
    """Runs by itself after the invoices are found. Use this after changing a VALIDATION_ setting.

    It does not use the language model.
    """
    try:
        return DocumentSummary.model_validate(service.validate_invoices(document_id))
    except DocumentNotFoundError:
        raise document_not_found() from None
    except ValidationNotAllowedError:
        raise ApiError(
            409,
            "validation_not_allowed",
            "The document is still being processed, or its invoices were not found yet.",
        ) from None


@router.get("/{document_id}/history", summary="Processing history", responses=NOT_FOUND)
def get_document_history(document_id: uuid.UUID, service: DocumentServiceDep) -> list[EventOut]:
    try:
        return [EventOut.model_validate(event) for event in service.history(document_id)]
    except DocumentNotFoundError:
        raise document_not_found() from None


@router.post(
    "/{document_id}/reprocess",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Process a failed or doubtful document again",
    responses={**NOT_FOUND, 409: {"model": ErrorResponse}},
)
def reprocess_document(document_id: uuid.UUID, service: DocumentServiceDep) -> DocumentSummary:
    try:
        return DocumentSummary.model_validate(service.reprocess(document_id))
    except DocumentNotFoundError:
        raise document_not_found() from None
    except ReprocessNotAllowedError:
        raise ApiError(
            409,
            "reprocess_not_allowed",
            "Only documents that failed or need review can be processed again.",
        ) from None
