from alembic import command
from alembic.config import Config


def test_models_and_migrations_agree(database):
    command.check(Config("alembic.ini"))
