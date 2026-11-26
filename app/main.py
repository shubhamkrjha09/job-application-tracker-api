from fastapi import FastAPI

from app.api.routes import applications
from app.core.config import settings
from app.db import models  # noqa: F401  (registers tables on Base)
from app.db.session import Base, engine

# Temporary: tables are created on startup until Alembic migrations are added (next step).
Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.app_name)
app.include_router(applications.router)


@app.get("/")
def home():
    return {"message": "Job Application Tracker API is live"}
