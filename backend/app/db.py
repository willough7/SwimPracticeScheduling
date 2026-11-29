"""The database connection.

engine:  knows how to reach the database (which one comes from DATABASE_URL)
Session: one conversation with it; each request gets its own through get_db
Base:    every table class in models.py inherits from this
"""

import os
from collections.abc import Iterator

from sqlalchemy import Engine, MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# SQLite file in backend/ by default; production sets DATABASE_URL to Postgres
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./swim.db")


def make_engine(url: str, **kwargs) -> Engine:
    """Tests call this too, with their own in-memory database."""
    if (url.startswith("sqlite")):
        # FastAPI runs routes on several threads, and SQLite refuses by
        # default to share a connection between threads
        kwargs.setdefault("connect_args", {"check_same_thread": False})
    engine = create_engine(url, **kwargs)

    if (url.startswith("sqlite")):
        # SQLite ignores foreign keys (and so ON DELETE CASCADE) unless told
        # otherwise, on every new connection. Postgres always enforces them.
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(dbapi_connection, _connection_record):
            dbapi_connection.execute("PRAGMA foreign_keys = ON")

    return engine


engine = make_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    # Names for constraints the models don't name themselves (primary keys,
    # foreign keys, ...), e.g. "fk_assignments_swimmer_id_swimmers". Without
    # them the database makes up its own names, which differ between SQLite and
    # Postgres, and a migration can't drop a constraint it can't name.
    metadata = MetaData(naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


def get_db() -> Iterator[Session]:
    """A FastAPI dependency: routes take `db: Session = Depends(get_db)`.
    The `with` block closes the session when the request is done, even if
    the route raised an error."""
    with SessionLocal() as session:
        yield session
