import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://shubhamkumarjha@localhost:5432/jobtracker_test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import models  # noqa: E402,F401  (registers tables on Base)
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    return TestClient(app)
