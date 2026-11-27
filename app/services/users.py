from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.db.models import UserDB
from app.schemas.user import UserCreate


class EmailAlreadyRegistered(Exception):
    pass


def get_by_email(db: Session, email: str) -> UserDB | None:
    return db.scalar(select(UserDB).where(UserDB.email == email.lower()))


def register(db: Session, data: UserCreate) -> UserDB:
    if get_by_email(db, data.email) is not None:
        raise EmailAlreadyRegistered()
    user = UserDB(email=data.email.lower(), hashed_password=hash_password(data.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> UserDB | None:
    user = get_by_email(db, email)
    if user is None:
        verify_password(password, DUMMY_HASH)  # same work as a real check: no timing leak
        return None
    return user if verify_password(password, user.hashed_password) else None
