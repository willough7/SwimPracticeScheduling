"""Runs migrations. Alembic calls this for every alembic command.

It connects with the app's own engine (from app/db.py), so migrations always
go to the same database the server uses: DATABASE_URL, or swim.db by default.
Tests can hand it a connection of their own instead (see tests/test_migrations.py).
"""

from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401  (importing it registers the tables on Base)
from app.db import Base, engine

config = context.config
if (config.config_file_name is not None):
    # Logging settings from alembic.ini. disable_existing_loggers=False leaves
    # pytest's and the app's loggers alone when the tests run migrations.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# What the tables SHOULD look like. --autogenerate compares the database to
# this and writes a migration for the differences.
target_metadata = Base.metadata


def run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite can't change most things about an existing table (ALTER TABLE
        # is very limited there). In "batch" mode Alembic instead builds a new
        # table, copies the rows over, and swaps it in. Postgres doesn't need it.
        render_as_batch=(connection.dialect.name == "sqlite"),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL instead of running it."""
    context.configure(
        url=engine.url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")   # set by the tests
    if (connection is not None):
        run_migrations(connection)
    else:
        with engine.connect() as connection:
            run_migrations(connection)


if (context.is_offline_mode()):
    run_migrations_offline()
else:
    run_migrations_online()
