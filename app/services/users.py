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
    # Hash first: Argon2 is deliberately slow (~100 ms of CPU). Doing it before the first query
    # means no database connection is held while it runs.
    hashed = hash_password(data.password)
    if get_by_email(db, data.email) is not None:
        raise EmailAlreadyRegistered()
    user = UserDB(email=data.email.lower(), hashed_password=hashed)
    db.add(user)
    db.commit()
    return user


def authenticate(db: Session, email: str, password: str) -> int | None:
    """Return the user's id if the email and password match, else None."""
    user = get_by_email(db, email)
    user_id, hashed = (user.id, user.hashed_password) if user else (None, DUMMY_HASH)
    # Give the connection back to the pool before the slow Argon2 check. Under load, holding it
    # here exhausted the pool (found with the load test, see docs/perf.md).
    db.rollback()
    password_ok = verify_password(password, hashed)  # same work for unknown emails: no timing leak
    return user_id if user_id is not None and password_ok else None
