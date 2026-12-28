"""Objects that FastAPI builds for each request."""

from datetime import timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.api.middleware import API_PREFIX
from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.models import User
from app.semantic.embedding import Embedder, LocalEmbedder
from app.services.acceptances import AcceptanceService
from app.services.authentication import AuthenticationService
from app.services.corrections import CorrectionService
from app.services.documents import DocumentService
from app.services.search import SearchService
from app.services.semantic_search import SemanticSearchService
from app.services.sheets import SheetService
from app.services.storage import FileStorage
from app.services.validation_results import ValidationResultService
from app.workers.queue import enqueue_job

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_session)]

# Only adds the Authorize button to /docs. AuthenticationMiddleware does the checking.
_sign_in_form = OAuth2PasswordBearer(tokenUrl=f"{API_PREFIX}/auth/login", auto_error=False)


def get_current_user(request: Request, _: Annotated[str | None, Depends(_sign_in_form)]) -> User:
    """Fails if AuthenticationMiddleware did not run."""
    return request.state.user


def _get_session_token(request: Request) -> str:
    return request.state.session_token


CurrentUser = Annotated[User, Depends(get_current_user)]
SessionToken = Annotated[str, Depends(_get_session_token)]


def get_authentication_service(session: SessionDep, settings: SettingsDep) -> AuthenticationService:
    return AuthenticationService(session, timedelta(hours=settings.session_hours))


AuthenticationServiceDep = Annotated[AuthenticationService, Depends(get_authentication_service)]


def get_document_service(
    session: SessionDep, settings: SettingsDep, user: CurrentUser
) -> DocumentService:
    return DocumentService(
        session=session,
        storage=FileStorage(settings.upload_dir),
        enqueue=enqueue_job,
        max_file_size_bytes=settings.max_file_size_bytes,
        llm_enabled=settings.llm_enabled,
        user_id=user.id,
    )


DocumentServiceDep = Annotated[DocumentService, Depends(get_document_service)]


def get_correction_service(
    session: SessionDep, documents: DocumentServiceDep, user: CurrentUser
) -> CorrectionService:
    return CorrectionService(session, documents, user.id)


CorrectionServiceDep = Annotated[CorrectionService, Depends(get_correction_service)]


def get_acceptance_service(session: SessionDep, user: CurrentUser) -> AcceptanceService:
    return AcceptanceService(session, user.id)


AcceptanceServiceDep = Annotated[AcceptanceService, Depends(get_acceptance_service)]


def get_sheet_service(session: SessionDep) -> SheetService:
    return SheetService(session)


SheetServiceDep = Annotated[SheetService, Depends(get_sheet_service)]


def get_search_service(session: SessionDep) -> SearchService:
    return SearchService(session)


SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]


@lru_cache
def get_embedder() -> Embedder:
    """Loaded by the first search and then kept."""
    return LocalEmbedder(get_settings().search_model_dir, threads=1)


def get_semantic_search_service(
    session: SessionDep, embedder: Annotated[Embedder, Depends(get_embedder)]
) -> SemanticSearchService:
    return SemanticSearchService(session, embedder)


SemanticSearchServiceDep = Annotated[SemanticSearchService, Depends(get_semantic_search_service)]


def get_validation_result_service(session: SessionDep) -> ValidationResultService:
    return ValidationResultService(session)


ValidationResultServiceDep = Annotated[
    ValidationResultService, Depends(get_validation_result_service)
]
