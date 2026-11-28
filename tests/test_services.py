"""Unit tests for the service layer: no HTTP, just functions and a database session."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.models import ApplicationStatus
from app.schemas.application import ApplicationCreate, ApplicationUpdate
from app.services import applications as service


def test_create_sets_status_applied(db_session, user):
    row = service.create_application(db_session, user.id, ApplicationCreate(company="A", role="B"))
    assert row.id is not None
    assert row.status == ApplicationStatus.APPLIED


def test_create_stores_url_as_text(db_session, user):
    row = service.create_application(
        db_session, user.id, ApplicationCreate(company="A", role="B", job_url="https://example.com/x")
    )
    assert isinstance(row.job_url, str)


def test_update_leaves_unsent_fields(db_session, user):
    row = service.create_application(db_session, user.id, ApplicationCreate(company="A", role="B", notes="n"))
    service.update_application(db_session, row, ApplicationUpdate(status="Interview"))
    assert row.status == ApplicationStatus.INTERVIEW
    assert row.notes == "n"


def test_list_filters_by_status(db_session, user):
    a = service.create_application(db_session, user.id, ApplicationCreate(company="A", role="B"))
    service.create_application(db_session, user.id, ApplicationCreate(company="C", role="D"))
    service.update_application(db_session, a, ApplicationUpdate(status="Rejected"))
    rows, total = service.list_applications(db_session, user.id, ApplicationStatus.REJECTED)
    assert total == 1
    assert [r.company for r in rows] == ["A"]


def test_database_rejects_invalid_status(db_session, user):
    # The CHECK constraint protects the data even if code bypasses Pydantic.
    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO applications (user_id, company, role, status) VALUES (:u, 'A', 'B', 'Ghosted')"
            ),
            {"u": user.id},
        )


def test_list_only_returns_own_rows(db_session, user):
    from app.schemas.user import UserCreate
    from app.services import users as user_service

    other = user_service.register(db_session, UserCreate(email="other@example.com", password="password123"))
    service.create_application(db_session, user.id, ApplicationCreate(company="Mine", role="B"))
    service.create_application(db_session, other.id, ApplicationCreate(company="Theirs", role="B"))
    assert [r.company for r in service.list_applications(db_session, user.id)[0]] == ["Mine"]


def test_authenticate_returns_user_id_only_for_right_password(db_session, user):
    from app.services import users as user_service

    assert user_service.authenticate(db_session, "svc@example.com", "password123") == user.id
    assert user_service.authenticate(db_session, "SVC@example.com", "password123") == user.id
    assert user_service.authenticate(db_session, "svc@example.com", "wrong-password") is None
    assert user_service.authenticate(db_session, "nobody@example.com", "password123") is None
