from fastapi import FastAPI

from app.api.routes import applications, auth
from app.core.config import settings

# Tables are managed by Alembic migrations: run `alembic upgrade head` before starting the app.
app = FastAPI(title=settings.app_name)
app.include_router(auth.router)
app.include_router(applications.router)


@app.get("/")
def home():
    return {"message": "Job Application Tracker API is live"}
