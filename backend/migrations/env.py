"""Alembic setup. The connection comes from the app settings, not from alembic.ini."""

from alembic import context

from app import models  # noqa: F401  (registers the tables)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import get_engine

configure_logging(get_settings().log_level)


def run_migrations() -> None:
    with get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported.")
run_migrations()
