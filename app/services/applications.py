"""Business logic for job applications. No FastAPI imports here, so it is easy to test.

Every function takes the owner's user id: a user can only ever see or change their own rows.
"""

from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ApplicationDB, ApplicationStatus
from app.schemas.application import ApplicationCreate, ApplicationUpdate


def _to_db_values(data: dict) -> dict:
    # HttpUrl is a pydantic type; the database stores plain text.
    if data.get("job_url") is not None:
        data["job_url"] = str(data["job_url"])
    return data


SortKey = Literal["created_at", "-created_at", "applied_on", "-applied_on", "company", "-company"]

_SORT_COLUMNS = {
    "created_at": ApplicationDB.created_at,
    "applied_on": ApplicationDB.applied_on,
    "company": ApplicationDB.company,
}


def list_applications(
    db: Session,
    user_id: int,
    status: ApplicationStatus | None = None,
    company: str | None = None,
    sort: SortKey = "-created_at",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ApplicationDB], int]:
    """Return one page of the user's applications and the total number that match."""
    query = select(ApplicationDB).where(ApplicationDB.user_id == user_id)
    if status is not None:
        query = query.where(ApplicationDB.status == status)
    if company:
        query = query.where(ApplicationDB.company.ilike(f"%{company}%"))

    total = db.scalar(select(func.count()).select_from(query.subquery()))

    column = _SORT_COLUMNS[sort.lstrip("-")]
    order = column.desc() if sort.startswith("-") else column.asc()
    # id as a tie-breaker keeps pages stable when many rows share the same sort value.
    tie_breaker = ApplicationDB.id.desc() if sort.startswith("-") else ApplicationDB.id.asc()
    rows = list(db.scalars(query.order_by(order, tie_breaker).limit(limit).offset(offset)))
    db.commit()  # end the read transaction now: frees the connection before the response is built
    return rows, total


def get_application(db: Session, user_id: int, application_id: int) -> ApplicationDB | None:
    return db.scalar(
        select(ApplicationDB).where(ApplicationDB.id == application_id, ApplicationDB.user_id == user_id)
    )


def create_application(db: Session, user_id: int, data: ApplicationCreate) -> ApplicationDB:
    values = _to_db_values(data.model_dump(exclude_none=True))
    row = ApplicationDB(**values, user_id=user_id, status=ApplicationStatus.APPLIED)
    db.add(row)
    db.commit()
    return row


def update_application(db: Session, row: ApplicationDB, changes: ApplicationUpdate) -> ApplicationDB:
    # exclude_unset: a field the client did not send is left as it is.
    for field, value in _to_db_values(changes.model_dump(exclude_unset=True)).items():
        setattr(row, field, value)
    db.commit()
    return row


def delete_application(db: Session, row: ApplicationDB) -> None:
    db.delete(row)
    db.commit()
