from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import create_access_token
from app.db.models import UserDB
from app.db.session import get_db
from app.schemas.user import Token, User, UserCreate
from app.services import users as user_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201, response_model=User)
def register(data: UserCreate, db: Session = Depends(get_db)):
    try:
        return user_service.register(db, data)
    except user_service.EmailAlreadyRegistered:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from None


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # OAuth2 password flow: the email goes in the `username` field.
    user_id = user_service.authenticate(db, form.username, form.password)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user_id))


@router.get("/me", response_model=User)
def me(current_user: UserDB = Depends(get_current_user)):
    return current_user
