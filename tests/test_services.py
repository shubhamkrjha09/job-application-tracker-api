"""Unit tests for the service layer: no HTTP, just functions and a database session."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.models import ApplicationStatus
from app.schemas.application import ApplicationCreate, ApplicationUpdate
from app.services import applications as service


def test_create_sets_status_applied(db_session):
    row = service.create_application(db_session, ApplicationCreate(company="A", role="B"))
    assert row.id is not None
    assert row.status == ApplicationStatus.APPLIED


def test_create_stores_url_as_text(db_session):
    row = service.create_application(
        db_session, ApplicationCreate(company="A", role="B", job_url="https://example.com/x")
    )
    assert isinstance(row.job_url, str)


def test_update_leaves_unsent_fields(db_session):
    row = service.create_application(db_session, ApplicationCreate(company="A", role="B", notes="n"))
    service.update_application(db_session, row, ApplicationUpdate(status="Interview"))
    assert row.status == ApplicationStatus.INTERVIEW
    assert row.notes == "n"


def test_list_filters_by_status(db_session):
    a = service.create_application(db_session, ApplicationCreate(company="A", role="B"))
    service.create_application(db_session, ApplicationCreate(company="C", role="D"))
    service.update_application(db_session, a, ApplicationUpdate(status="Rejected"))
    rows = service.list_applications(db_session, ApplicationStatus.REJECTED)
    assert [r.company for r in rows] == ["A"]


def test_database_rejects_invalid_status(db_session):
    # The CHECK constraint protects the data even if code bypasses Pydantic.
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("INSERT INTO applications (company, role, status) VALUES ('A', 'B', 'Ghosted')")
        )
