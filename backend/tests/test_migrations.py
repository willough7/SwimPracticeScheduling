"""Tests for the Alembic migrations in migrations/versions/.

The other tests build their tables straight from models.py (create_all in
conftest.py, which is fast). The real database is built by the migrations
instead, so these tests make sure the two agree: if someone edits models.py
and forgets to write a migration, test_migrations_match_the_models fails.
"""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from app.db import Base, make_engine

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def alembic_config(connection) -> Config:
    """Alembic's settings, pointed at the test's database instead of swim.db
    (migrations/env.py uses this connection when it's given one)."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["connection"] = connection
    return config


def test_migrations_match_the_models(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'migrated.db'}")
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")

        # The same comparison `alembic revision --autogenerate` makes:
        # an empty list means there's nothing left to write a migration for
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == []
    engine.dispose()


def test_migrations_can_be_undone_and_redone(tmp_path):
    # Every migration's downgrade() should undo its upgrade() cleanly
    engine = make_engine(f"sqlite:///{tmp_path / 'migrated.db'}")
    with engine.begin() as connection:
        config = alembic_config(connection)

        command.upgrade(config, "head")
        command.downgrade(config, "base")
        # only Alembic's own bookkeeping table is left
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}
        command.upgrade(config, "head")

    engine.dispose()
