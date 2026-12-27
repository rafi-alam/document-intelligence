"""Request-level protections and logging, written as plain ASGI middleware."""

import logging
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import ApiError, error_body
from app.core.logging import request_id_var

logger = logging.getLogger("app.request")


class RequestContextMiddleware:
    """Gives each request an id, logs it once, and turns crashes into a JSON 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started_at = time.perf_counter()
        status_code: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            logger.exception("Unhandled error")
            if status_code is not None:
                raise  # The response already started, so it cannot be replaced.
            response = JSONResponse(
                error_body(
                    "internal_error",
                    "Something went wrong on the server.",
                    {"request_id": request_id},
                ),
                status_code=500,
            )
            await response(scope, receive, send_with_id)
        finally:
            logger.info(
                "Request finished",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started_at) * 1000, 1),
                },
            )
            request_id_var.reset(token)


class RequestSizeLimitMiddleware:
    """Stops reading a request body once it passes the limit.

    The multipart parser writes uploads to temporary files before our code sees them, so the
    limit has to apply while the body is still arriving. Counting the bytes also covers requests
    that send no Content-Length, or a false one.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    def _error(self) -> ApiError:
        limit_mb = self.max_bytes // (1024 * 1024)
        return ApiError(
            413, "request_too_large", f"One upload can hold at most {limit_mb} MB in total."
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdecimal() and int(declared) > self.max_bytes:
            error = self._error()
            response = JSONResponse(
                error_body(error.code, error.detail), status_code=error.status_code
            )
            await response(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise self._error()
            return message

        await self.app(scope, limited_receive, send)
