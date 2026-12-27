"""Parameters and errors that several routes share."""

from typing import Annotated, Any

from fastapi import Query

from app.core.errors import ApiError
from app.schemas.common import ErrorResponse

PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorResponse}}


def document_not_found() -> ApiError:
    return ApiError(404, "document_not_found", "There is no document with this id.")
