import os

os.environ["DATABASE_URL"] = "postgresql+psycopg://shubhamkumarjha@localhost:5432/jobtracker_test"

import pytest
from fastapi.testclient import TestClient

from main import app
from database import engine, Base


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    return TestClient(app)