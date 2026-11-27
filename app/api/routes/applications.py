from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import ApplicationStatus, UserDB
from app.db.session import get_db
from app.schemas.application import Application, ApplicationCreate, ApplicationPage, ApplicationUpdate
from app.services import applications as service
from app.services.applications import SortKey

router = APIRouter(
    prefix="/applications",
    tags=["applications"],
    dependencies=[Depends(get_current_user)],  # every route needs a valid token
)


def _get_or_404(db: Session, user: UserDB, application_id: int):
    # Another user's application is a 404, not a 403: don't reveal that it exists.
    row = service.get_application(db, user.id, application_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return row


@router.get("", response_model=ApplicationPage)
def list_applications(
    status: ApplicationStatus | None = None,
    company: str | None = Query(default=None, max_length=100, description="Case-insensitive search"),
    sort: SortKey = "-created_at",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: UserDB = Depends(get_current_user),
):
    items, total = service.list_applications(db, user.id, status, company, sort, limit, offset)
    return ApplicationPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{application_id}", response_model=Application)
def get_application(
    application_id: int, db: Session = Depends(get_db), user: UserDB = Depends(get_current_user)
):
    return _get_or_404(db, user, application_id)


@router.post("", status_code=201, response_model=Application)
def create_application(
    data: ApplicationCreate, db: Session = Depends(get_db), user: UserDB = Depends(get_current_user)
):
    return service.create_application(db, user.id, data)


@router.patch("/{application_id}", response_model=Application)
def update_application(
    application_id: int,
    data: ApplicationUpdate,
    db: Session = Depends(get_db),
    user: UserDB = Depends(get_current_user),
):
    row = _get_or_404(db, user, application_id)
    return service.update_application(db, row, data)


@router.delete("/{application_id}")
def delete_application(
    application_id: int, db: Session = Depends(get_db), user: UserDB = Depends(get_current_user)
):
    row = _get_or_404(db, user, application_id)
    service.delete_application(db, row)
    return {"message": "Application deleted"}
