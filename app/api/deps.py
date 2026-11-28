from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.models import UserDB
from app.db.session import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> UserDB:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user_id = decode_access_token(token)
    if user_id is None:
        raise unauthorized
    user = db.get(UserDB, user_id)
    if user is None:
        raise unauthorized
    # Detach the user (its loaded fields stay readable) and hand the connection back to the pool.
    # FastAPI runs the route in a separate thread call; without this, a request could hold a
    # connection while waiting for a free thread, and under load every connection ends up
    # parked like that (found with the load test, see docs/perf.md).
    db.expunge(user)
    db.rollback()
    return user
