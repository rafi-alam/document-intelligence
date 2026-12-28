"""Document endpoints: HTTP only, the work happens in DocumentService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Path, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.dependencies import (
    CorrectionServiceDep,
    DocumentServiceDep,
    SearchServiceDep,
    SessionDep,
    SettingsDep,
    SheetServiceDep,
)
from app.api.routes.common import (
    NOT_FOUND,
    InvoiceFiltersDep,
    PageNumber,
    PageSize,
    SearchText,
    document_not_found,
)
from app.core.errors import ApiError
from app.models.enums import DocumentStatus, FileType
from app.schemas.common import ErrorDetail, ErrorResponse, Paginated
from app.schemas.corrections import DocumentCorrectionOut
from app.schemas.documents import (
    DocumentDetail,
    DocumentSummary,
    EventOut,
    FoundDocumentOut,
    PageOut,
    SheetPageOut,
    UploadResponse,
    UploadResult,
)
from app.schemas.invoices import InvoiceOut
from app.services.documents import UploadOutcome
from app.services.errors import (
    CorrectionsWouldBeLostError,
    DocumentNotFoundError,
    ExtractionNotAllowedError,
    FileMissingError,
    LlmNotConfiguredError,
    ReprocessNotAllowedError,
    ValidationNotAllowedError,
)
from app.services.overviews import summarize_invoices
from app.services.search import DocumentFilters

router = APIRouter(prefix="/documents", tags=["Documents"])

DiscardCorrections = Annotated[
    bool, Query(description="Go ahead although values that a person corrected are replaced")
]
# Browsers show these by themselves. Anything else is downloaded.
_SHOWN_IN_BROWSER = frozenset({"application/pdf", "image/jpeg", "image/png"})


def _corrections_would_be_lost() -> ApiError:
    return ApiError(
        409,
        "corrections_would_be_lost",
        "Values of this document were corrected or accepted by hand, and reading it again discards "
        "that. "
        "To do it anyway, set discard_corrections to true.",
    )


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


@router.get("", summary="List or search documents, newest first")
def list_documents(
    service: SearchServiceDep,
    session: SessionDep,
    invoice_filters: InvoiceFiltersDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
    q: Annotated[SearchText, Query(description="Words in the text or in the file name")] = None,
    document_status: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    file_type: FileType | None = None,
) -> Paginated[FoundDocumentOut]:
    """`q` finds pages that hold all the words. The beginning of a word is enough.

    The filters for number, supplier, date and validation status look at the invoices. A document is
    listed when one of its invoices fits all of them.
    """
    filters = DocumentFilters(q, document_status, file_type)
    found, total = service.find_documents(page, page_size, filters, invoice_filters)
    overviews = summarize_invoices(session, [item.document.id for item in found])
    return Paginated(
        items=[FoundDocumentOut.from_result(item, overviews[item.document.id]) for item in found],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{document_id}", summary="Status and details of a document", responses=NOT_FOUND)
def get_document(
    document_id: uuid.UUID, service: DocumentServiceDep, session: SessionDep
) -> DocumentDetail:
    try:
        document = service.get(document_id)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return DocumentDetail.from_rows(
        document,
        summarize_invoices(session, [document_id])[document_id],
        service.latest_job(document_id),
        service.current_extraction(document_id),
    )


@router.get(
    "/{document_id}/file",
    summary="The file as it was uploaded",
    response_class=FileResponse,
    responses=NOT_FOUND,
)
def get_document_file(
    document_id: uuid.UUID,
    service: DocumentServiceDep,
    download: Annotated[bool, Query(description="Save the file instead of showing it")] = False,
) -> FileResponse:
    try:
        document = service.get(document_id)
        path = service.file_path(document)
    except DocumentNotFoundError:
        raise document_not_found() from None
    except FileMissingError:
        raise ApiError(404, "file_missing", "The file of this document is gone.") from None
    is_shown = document.mime_type in _SHOWN_IN_BROWSER and not download
    return FileResponse(
        path,
        media_type=document.mime_type,
        filename=document.original_filename,
        content_disposition_type="inline" if is_shown else "attachment",
        # The browser must not guess another type from the contents, which come from strangers.
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-cache"},
    )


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
    "/{document_id}/pages/{page_number}/invoices",
    summary="Which rows of a sheet belong to which invoice",
    responses=NOT_FOUND,
)
def describe_sheet_page(
    document_id: uuid.UUID,
    page_number: Annotated[int, Path(ge=1, le=1_000_000)],
    service: SheetServiceDep,
) -> SheetPageOut:
    """For one block of rows of an Excel or CSV file, together with the titles of its columns and
    the cells that need a check. For other pages, and for blocks without invoices, it is empty."""
    try:
        return SheetPageOut.model_validate(service.describe(document_id, page_number))
    except DocumentNotFoundError:
        raise document_not_found() from None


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
    """Each field has a value and a state: found, missing, unreadable, uncertain or corrected.

    A value is null unless it was found in the document or entered by a person. The source says
    where it was found, and the correction what it was before.
    """
    try:
        document = service.get(document_id)
        items, total = service.list_invoices(document_id, page, page_size)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return Paginated(
        items=[InvoiceOut.from_row(item, document) for item in items],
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
    document_id: uuid.UUID,
    service: DocumentServiceDep,
    discard_corrections: DiscardCorrections = False,
) -> DocumentSummary:
    """Runs by itself after an upload. Use this for documents uploaded before the language model
    was set up, or to try again with another model."""
    try:
        document = service.extract_invoices(document_id, discard_corrections)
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
    except CorrectionsWouldBeLostError:
        raise _corrections_would_be_lost() from None
    return DocumentSummary.model_validate(document)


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


@router.get(
    "/{document_id}/corrections",
    summary="Every correction in a document, newest first",
    responses=NOT_FOUND,
)
def list_document_corrections(
    document_id: uuid.UUID,
    service: CorrectionServiceDep,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Paginated[DocumentCorrectionOut]:
    """Also those of invoices that a later extraction replaced."""
    try:
        rows, total = service.document_history(document_id, page, page_size)
    except DocumentNotFoundError:
        raise document_not_found() from None
    return Paginated(
        items=[DocumentCorrectionOut.from_document_row(*row) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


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
def reprocess_document(
    document_id: uuid.UUID,
    service: DocumentServiceDep,
    discard_corrections: DiscardCorrections = False,
) -> DocumentSummary:
    """Continues where it stopped when only the last part failed."""
    try:
        document = service.reprocess(document_id, discard_corrections)
    except DocumentNotFoundError:
        raise document_not_found() from None
    except ReprocessNotAllowedError:
        raise ApiError(
            409,
            "reprocess_not_allowed",
            "Only documents that failed or need review can be processed again.",
        ) from None
    except CorrectionsWouldBeLostError:
        raise _corrections_would_be_lost() from None
    return DocumentSummary.model_validate(document)
