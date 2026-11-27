"""Business logic for job applications. No FastAPI imports here, so it is easy to test.

Every function takes the owner's user id: a user can only ever see or change their own rows.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ApplicationDB, ApplicationStatus
from app.schemas.application import ApplicationCreate, ApplicationUpdate


def _to_db_values(data: dict) -> dict:
    # HttpUrl is a pydantic type; the database stores plain text.
    if data.get("job_url") is not None:
        data["job_url"] = str(data["job_url"])
    return data


def list_applications(
    db: Session, user_id: int, status: ApplicationStatus | None = None
) -> list[ApplicationDB]:
    query = select(ApplicationDB).where(ApplicationDB.user_id == user_id)
    if status is not None:
        query = query.where(ApplicationDB.status == status)
    return list(db.scalars(query.order_by(ApplicationDB.id)))


def get_application(db: Session, user_id: int, application_id: int) -> ApplicationDB | None:
    return db.scalar(
        select(ApplicationDB).where(
            ApplicationDB.id == application_id, ApplicationDB.user_id == user_id
        )
    )


def create_application(db: Session, user_id: int, data: ApplicationCreate) -> ApplicationDB:
    values = _to_db_values(data.model_dump(exclude_none=True))
    row = ApplicationDB(**values, user_id=user_id, status=ApplicationStatus.APPLIED)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_application(db: Session, row: ApplicationDB, changes: ApplicationUpdate) -> ApplicationDB:
    # exclude_unset: a field the client did not send is left as it is.
    for field, value in _to_db_values(changes.model_dump(exclude_unset=True)).items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return row


def delete_application(db: Session, row: ApplicationDB) -> None:
    db.delete(row)
    db.commit()
