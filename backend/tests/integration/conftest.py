"""Runs against a real PostgreSQL, in a separate database whose name ends in _test."""

import os
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.api.dependencies import get_document_service
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.main import create_app
from app.processing.types import ReaderOptions
from app.services.documents import DocumentService
from app.services.processing import ProcessingService
from app.services.storage import FileStorage
from app.services.validation import ValidationService
from tests.invoice_records import VALIDATION_OPTIONS


@pytest.fixture(scope="session")
def database():
    main_settings = get_settings()
    test_name = f"{main_settings.postgres_db}_test"
    admin = create_engine(main_settings.database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{test_name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{test_name}"'))
    admin.dispose()

    previous = os.environ.get("POSTGRES_DB")
    os.environ["POSTGRES_DB"] = test_name
    for cached in (get_settings, get_engine, get_session_factory):
        cached.cache_clear()
    command.upgrade(Config("alembic.ini"), "head")
    yield
    get_engine().dispose()
    if previous is None:
        del os.environ["POSTGRES_DB"]
    else:
        os.environ["POSTGRES_DB"] = previous
    for cached in (get_settings, get_engine, get_session_factory):
        cached.cache_clear()


@pytest.fixture
def sessions(database):
    yield get_session_factory()
    names = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {names} CASCADE"))


@pytest.fixture
def storage(tmp_path):
    return FileStorage(tmp_path / "storage")


class FakeQueue:
    """Remembers jobs instead of sending them to Redis."""

    def __init__(self) -> None:
        self.jobs: list[uuid.UUID] = []

    def __call__(self, job_id: uuid.UUID, delay_seconds: int = 0) -> None:
        self.jobs.append(job_id)


@pytest.fixture
def queue():
    return FakeQueue()


@pytest.fixture
def processing(sessions, storage, queue):
    return ProcessingService(
        sessions=sessions,
        storage=storage,
        enqueue=queue,
        options=ReaderOptions(ocr_threads=2),
        max_attempts=3,
        stale_after_seconds=600,
        validation=ValidationService(VALIDATION_OPTIONS),
    )


@pytest.fixture
def run_jobs(processing, queue):
    def run() -> None:
        while queue.jobs:
            processing.run(queue.jobs.pop(0))

    return run


@pytest.fixture
def llm_enabled():
    return False


@pytest.fixture
def client(sessions, storage, queue, llm_enabled):
    app = create_app()

    def service():
        with sessions() as session:
            yield DocumentService(
                session,
                storage,
                queue,
                max_file_size_bytes=2 * 1024 * 1024,
                llm_enabled=llm_enabled,
            )

    app.dependency_overrides[get_document_service] = service
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def upload(client):
    def send(*paths):
        files = [("files", (path.name, path.read_bytes())) for path in paths]
        return client.post("/api/v1/documents", files=files)

    return send
