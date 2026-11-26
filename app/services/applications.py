"""Business logic for job applications. No FastAPI imports here, so it is easy to test."""

from sqlalchemy.orm import Session

from app.db.models import ApplicationDB
from app.schemas.application import ApplicationCreate, Status


def list_applications(db: Session, status: Status | None = None) -> list[ApplicationDB]:
    query = db.query(ApplicationDB)
    if status is not None:
        query = query.filter(ApplicationDB.status == status)
    return query.all()


def get_application(db: Session, application_id: int) -> ApplicationDB | None:
    return db.query(ApplicationDB).filter(ApplicationDB.id == application_id).first()


def create_application(db: Session, data: ApplicationCreate) -> ApplicationDB:
    row = ApplicationDB(company=data.company, role=data.role, status="Applied")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_status(db: Session, row: ApplicationDB, status: Status) -> ApplicationDB:
    row.status = status
    db.commit()
    db.refresh(row)
    return row


def delete_application(db: Session, row: ApplicationDB) -> None:
    db.delete(row)
    db.commit()
