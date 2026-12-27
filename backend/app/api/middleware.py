"""Lets nobody in without signing in.

This runs before the routes for two reasons. A new endpoint is protected without anybody having to
think of it. And FastAPI reads a whole upload before it looks at the dependencies of a route, so a
check there would let strangers fill the disk.
"""

from datetime import timedelta

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import Settings
from app.core.errors import ApiError, error_body
from app.db.session import get_session_factory
from app.models import User
from app.models.enums import UserRole
from app.services.authentication import AuthenticationService

API_PREFIX = "/api/v1"
# Programs on other ports of the same computer share its cookies, so the name has to be our own.
SESSION_COOKIE = "document_intelligence_session"

_PUBLIC_PATHS = frozenset(
    {
        "/docs",
        "/openapi.json",
        f"{API_PREFIX}/health",
        f"{API_PREFIX}/health/live",
        f"{API_PREFIX}/auth/login",
    }
)
_LOGOUT_PATH = f"{API_PREFIX}/auth/logout"
_READING_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class AuthenticationMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self._session_lifetime = timedelta(hours=settings.session_hours)
        self._trusted_origins = frozenset(settings.cors_origin_list)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in _PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return
        try:
            user, token = await self._authenticate(scope)
        except ApiError as error:
            response = JSONResponse(
                error_body(error.code, error.detail),
                status_code=error.status_code,
                headers={"WWW-Authenticate": "Bearer"} if error.status_code == 401 else None,
            )
            await response(scope, receive, send)
            return
        scope.setdefault("state", {}).update(user=user, session_token=token)
        await self.app(scope, receive, send)

    async def _authenticate(self, scope: Scope) -> tuple[User, str]:
        connection = HTTPConnection(scope)
        headers = connection.headers
        is_reading = scope["method"] in _READING_METHODS
        token = _bearer_token(headers)
        if token is None:
            token = connection.cookies.get(SESSION_COOKIE)
            # Browsers send the cookie by themselves, also when another website makes the request.
            if token and not is_reading and not self._is_trusted_origin(headers):
                raise ApiError(
                    403, "untrusted_origin", "This website may not make changes on your behalf."
                )
        user = await run_in_threadpool(self._find_user, token) if token else None
        if user is None or token is None:
            raise ApiError(
                401,
                "not_signed_in",
                "Sign in first. In a browser: open /docs, choose Authorize, and try again.",
            )
        may_change = user.role == UserRole.EDITOR or scope["path"] == _LOGOUT_PATH
        if not is_reading and not may_change:
            raise ApiError(403, "read_only_user", "Your account can look but not make changes.")
        return user, token

    def _find_user(self, token: str) -> User | None:
        with get_session_factory()() as session:
            return AuthenticationService(session, self._session_lifetime).find_user(token)

    def _is_trusted_origin(self, headers: Headers) -> bool:
        origin = headers.get("origin")
        # Browsers name the origin whenever they send a change. Other programs need not.
        if origin is None or origin in self._trusted_origins:
            return True
        return origin.partition("://")[2] == headers.get("host")


def _bearer_token(headers: Headers) -> str | None:
    scheme, _, token = headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else None
