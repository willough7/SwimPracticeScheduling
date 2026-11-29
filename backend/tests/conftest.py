import pytest
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import auth
from app import models  # noqa: F401  (importing it registers the tables on Base)
from app.db import Base, get_db, make_engine
from app.main import app


@pytest.fixture(autouse=True)
def db() -> Session:
    """Every test gets its own brand-new, empty database, so no test can see
    another's data, and swim.db is never touched.

    "sqlite://" (no file name) is an in-memory database. Normally each
    connection to it would get a *different* empty database, so StaticPool
    makes everything share one connection: the routes (through get_db) and
    the test itself (through the session this fixture yields) see the same data.
    """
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

    app.dependency_overrides.pop(get_db, None)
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
