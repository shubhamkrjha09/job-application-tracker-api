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


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
