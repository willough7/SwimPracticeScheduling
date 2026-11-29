import os

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import auth
from app import models  # noqa: F401  (importing it registers the tables on Base)
from app.db import Base, get_db, make_engine
from app.main import app

# Normally the tests use SQLite in memory: fast, and nothing to set up. Set
# TEST_DATABASE_URL to run them against Postgres instead, to catch anything
# that behaves differently there. EVERY TABLE IN THAT DATABASE IS WIPED, so
# never point it at a database with real data in it.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def postgres_engine():
    """With TEST_DATABASE_URL: one connection pool for the whole test run, and
    the tables built once (scope="session"), since a remote database is far
    slower to set up than SQLite in memory."""
    engine = make_engine(TEST_DATABASE_URL)
    # A database the migrations have run on has an alembic_version table. That
    # looks like a real one (like production), so refuse rather than wipe it.
    if (inspect(engine).has_table("alembic_version")):
        pytest.exit("TEST_DATABASE_URL points at a migrated database (it has an "
                    "alembic_version table). The tests wipe every table, so they "
                    "won't run there. Use an empty database just for testing.")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)   # leave it empty again
    engine.dispose()


@pytest.fixture(autouse=True)
def db(request) -> Session:
    """Every test starts with empty tables, so no test can see another's data,
    and swim.db is never touched.

    SQLite: "sqlite://" (no file name) is an in-memory database, made fresh for
    each test. Normally each connection to it would get a *different* empty
    database, so StaticPool makes everything share one connection: the routes
    (through get_db) and the test itself (through the session this fixture
    yields) see the same data.

    Postgres: the tables are emptied after each test instead.
    """
    if (TEST_DATABASE_URL):
        # getfixturevalue: use the session-wide fixture only in this case,
        # so SQLite runs never try to connect to Postgres
        engine = request.getfixturevalue("postgres_engine")
    else:
        engine = make_engine("sqlite://", poolclass=StaticPool)
        # CREATE TABLE for every class in models.py. Quicker than running the
        # migrations for every test; test_migrations.py checks they build the same tables.
        Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    # Routes ask for get_db; hand them a session on the test database instead
    def get_test_db():
        with TestSession() as session:
            yield session
    app.dependency_overrides[get_db] = get_test_db

    # The test can also use this session to look in the database directly
    with TestSession() as session:
        yield session
    # (The session is closed by now. That matters on Postgres: TRUNCATE would
    # wait forever for a session that still had the tables open.)

    app.dependency_overrides.pop(get_db, None)
    if (TEST_DATABASE_URL):
        # Empty every table in one statement. RESTART IDENTITY starts the ids
        # back at 1, which some tests rely on, like a brand-new database.
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        with engine.begin() as connection:
            connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    else:
        engine.dispose()   # closes the connection, which throws the in-memory database away


@pytest.fixture(autouse=True)
def clear_login_sessions():
    # Login sessions are still kept in memory (not in the database)
    auth.sessions.clear()


@pytest.fixture(autouse=True)
def logged_in_as_admin(request):
    """Most tests check what the API does, not who's allowed to do it, so they
    run as if an admin is logged in: require_admin is swapped for a stand-in
    that always says yes. Tests marked @pytest.mark.real_login (the login tests)
    skip this and go through the real check."""
    if (request.node.get_closest_marker("real_login")):
        yield
        return
    app.dependency_overrides[auth.require_admin] = lambda: "test-admin"
    yield
    # pop just this override, so the test database's override is left alone
    app.dependency_overrides.pop(auth.require_admin, None)
