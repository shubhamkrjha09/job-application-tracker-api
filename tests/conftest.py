"""Test setup.

- Uses a separate database (TEST_DATABASE_URL, default `jobtracker_test`).
- Builds the schema once per run with the real Alembic migrations, so a broken migration fails the tests.
- Every test runs inside a transaction that is rolled back afterwards: tests can't see each other's data.
"""

import os

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+psycopg://shubhamkumarjha@localhost:5432/jobtracker_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL  # must be set before the app is imported
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 40

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import engine, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database_schema():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    yield


@pytest.fixture
def db_session():
    connection = engine.connect()
    outer = connection.begin()
    # The app calls commit(); with savepoints those commits stay inside `outer`.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


def _login(test_client: TestClient, email: str, password: str = "correct-horse-1") -> None:
    test_client.post("/auth/register", json={"email": email, "password": password})
    token = test_client.post("/auth/login", data={"username": email, "password": password}).json()[
        "access_token"
    ]
    test_client.headers["Authorization"] = f"Bearer {token}"


@pytest.fixture
def anon_client(db_session):
    """A client with no token."""
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client(db_session):
    """A client logged in as alice@example.com."""
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        _login(test_client, "alice@example.com")
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def other_client(db_session, client):
    """A second user (bob), sharing the same database session as `client`."""
    with TestClient(app) as test_client:
        _login(test_client, "bob@example.com")
        yield test_client


@pytest.fixture
def user(db_session):
    from app.schemas.user import UserCreate
    from app.services import users as user_service

    return user_service.register(db_session, UserCreate(email="svc@example.com", password="password123"))
