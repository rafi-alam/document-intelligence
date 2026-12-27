"""Health checks."""

import logging
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import SettingsDep
from app.db.session import get_engine

router = APIRouter(prefix="/health", tags=["Health"])
logger = logging.getLogger(__name__)

type State = Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    status: State
    database: State
    queue: State


@router.get("/live", summary="Is the API process running?")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("", summary="Can the API reach the database and the queue?")
def ready(settings: SettingsDep, response: Response) -> HealthResponse:
    database: State = "ok"
    queue: State = "ok"
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Database check failed")
        database = "unavailable"
    try:
        with Redis.from_url(
            settings.redis_url, socket_connect_timeout=3, socket_timeout=3
        ) as redis:
            redis.ping()
    except RedisError:
        logger.exception("Queue check failed")
        queue = "unavailable"

    healthy = database == queue == "ok"
    if not healthy:
        response.status_code = 503
    return HealthResponse(status="ok" if healthy else "unavailable", database=database, queue=queue)
