"""API entry point."""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import get_current_user
from app.api.middleware import API_PREFIX, AuthenticationMiddleware
from app.api.routes import auth, documents, health, invoices, search, statistics, validation
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, RequestSizeLimitMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    show_docs = settings.environment == "development"
    app = FastAPI(
        title="Document Intelligence API",
        version="0.1.0",
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if show_docs else None,
    )
    # The last one added runs first.
    app.add_middleware(AuthenticationMiddleware, settings=settings)
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=settings.max_request_size_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE"],
        # Range lets the web app open a page of a long PDF without loading all of it.
        allow_headers=["Authorization", "Content-Type", "Range"],
        allow_credentials=True,
        expose_headers=["X-Request-ID", "Accept-Ranges", "Content-Length", "Content-Range"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(auth.router, prefix=API_PREFIX)
    for module in (documents, search, invoices, validation, statistics):
        app.include_router(
            module.router, prefix=API_PREFIX, dependencies=[Depends(get_current_user)]
        )
    return app


app = create_app()
