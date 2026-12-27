"""Response shapes used by several endpoints."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Paginated[Item](BaseModel):
    items: list[Item]
    page: int
    page_size: int
    total: int
