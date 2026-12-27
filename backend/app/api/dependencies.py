"""Objects that FastAPI builds for each request."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.services.documents import DocumentService
from app.services.storage import FileStorage
from app.services.validation_results import ValidationResultService
from app.workers.queue import enqueue_job

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_session)]


def get_document_service(session: SessionDep, settings: SettingsDep) -> DocumentService:
    return DocumentService(
        session=session,
        storage=FileStorage(settings.upload_dir),
        enqueue=enqueue_job,
        max_file_size_bytes=settings.max_file_size_bytes,
        llm_enabled=settings.llm_enabled,
    )


DocumentServiceDep = Annotated[DocumentService, Depends(get_document_service)]


def get_validation_result_service(session: SessionDep) -> ValidationResultService:
    return ValidationResultService(session)


ValidationResultServiceDep = Annotated[
    ValidationResultService, Depends(get_validation_result_service)
]
