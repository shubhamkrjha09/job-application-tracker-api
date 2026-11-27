from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import ApplicationStatus
from app.schemas.application import Application, ApplicationCreate, ApplicationUpdate
from app.services import applications as service

router = APIRouter(prefix="/applications", tags=["applications"])


def _get_or_404(db: Session, application_id: int):
    row = service.get_application(db, application_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return row


@router.get("", response_model=list[Application])
def list_applications(status: ApplicationStatus | None = None, db: Session = Depends(get_db)):
    return service.list_applications(db, status)


@router.get("/{application_id}", response_model=Application)
def get_application(application_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, application_id)


@router.post("", status_code=201, response_model=Application)
def create_application(data: ApplicationCreate, db: Session = Depends(get_db)):
    return service.create_application(db, data)


@router.patch("/{application_id}", response_model=Application)
def update_application(application_id: int, data: ApplicationUpdate, db: Session = Depends(get_db)):
    row = _get_or_404(db, application_id)
    return service.update_application(db, row, data)


@router.delete("/{application_id}")
def delete_application(application_id: int, db: Session = Depends(get_db)):
    row = _get_or_404(db, application_id)
    service.delete_application(db, row)
    return {"message": "Application deleted"}
