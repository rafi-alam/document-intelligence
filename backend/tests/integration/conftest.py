"""Runs against a real PostgreSQL, in a separate database whose name ends in _test."""

import hashlib
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.api.dependencies import CurrentUser, SessionDep, get_document_service, get_embedder
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.main import create_app
from app.models import User, UserSession
from app.models.enums import UserRole
from app.processing.types import ReaderOptions
from app.services.documents import DocumentService
from app.services.invoice_extraction import InvoiceExtractionService
from app.services.processing import ProcessingService
from app.services.search_index import SearchIndexService, add_index_jobs
from app.services.storage import FileStorage
from app.services.validation import ValidationService
from tests.fake_model import FakeModel, invoice, invoices, sheet
from tests.invoice_records import VALIDATION_OPTIONS
from tests.sample_files import COLUMNS, FIELDS, digital_pdf, workbook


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
        search_index=SearchIndexService(get_embedder),
    )


@pytest.fixture
def run_jobs(processing, queue):
    def run() -> None:
        while queue.jobs:
            processing.run(queue.jobs.pop(0))

    return run


@pytest.fixture
def index_pages(sessions, queue, run_jobs):
    """What the scheduler and the worker do for semantic search. Uses the real model."""

    def index() -> None:
        with sessions() as session:
            queue.jobs.extend(add_index_jobs(session))
        run_jobs()

    return index


@pytest.fixture
def llm_enabled():
    return False


@pytest.fixture
def add_user(sessions):
    """Add a user who is signed in already, and return the headers for requests."""

    def add(username="rafi", role=UserRole.EDITOR, lifetime=timedelta(hours=1)):
        token = secrets.token_urlsafe()
        user = User(username=username, role=role, password_hash="not used")
        with sessions() as session:
            session.add(user)
            session.flush()
            session.add(
                UserSession(
                    user_id=user.id,
                    token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                    expires_at=datetime.now(UTC) + lifetime,
                )
            )
            session.commit()
        return {"Authorization": f"Bearer {token}"}

    return add


@pytest.fixture
def stranger(storage, queue, llm_enabled, database):
    """A client that is not signed in."""
    app = create_app()

    def service(session: SessionDep, user: CurrentUser):
        return DocumentService(
            session,
            storage,
            queue,
            max_file_size_bytes=2 * 1024 * 1024,
            llm_enabled=llm_enabled,
            user_id=user.id,
        )

    app.dependency_overrides[get_document_service] = service
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(stranger, add_user):
    stranger.headers.update(add_user())
    return stranger


@pytest.fixture
def upload(client):
    def send(*paths):
        files = [("files", (path.name, path.read_bytes())) for path in paths]
        return client.post("/api/v1/documents", files=files)

    return send


@pytest.fixture
def model(processing):
    """The language model of the worker. Tests that use it also need llm_enabled."""
    fake = FakeModel()
    processing._invoice_extraction = InvoiceExtractionService(fake, part_characters=12_000)
    return fake


@pytest.fixture
def add_pdf(tmp_path, upload, run_jobs, model):
    """Process a PDF that shows FIELDS with these changes."""

    def add(name="a.pdf", **changes):
        fields = {**FIELDS, **changes}
        fields = {key: value for key, value in fields.items() if value is not None}
        rows = [(key, value) for key, value in fields.items()]
        # The name makes the contents, and so the fingerprint, different.
        path = digital_pdf(tmp_path / name, rows=[*rows, ("File", name)])
        model.replies.append(invoices(invoice(**fields)))
        document_id = upload(path).json()["results"][0]["document"]["id"]
        run_jobs()
        return document_id

    return add


@pytest.fixture
def add_list(tmp_path, upload, run_jobs, model):
    def add(*rows, name="list.xlsx"):
        path = workbook(tmp_path / name, {"S": [list(FIELDS), *rows]})
        model.replies.append(sheet("one_row_per_invoice", **COLUMNS))
        document_id = upload(path).json()["results"][0]["document"]["id"]
        run_jobs()
        return document_id

    return add
