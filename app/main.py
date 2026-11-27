from fastapi import FastAPI

from app.api.routes import applications, auth, health
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.logging import setup_logging
from app.core.middleware import register_middleware

# Tables are managed by Alembic migrations: run `alembic upgrade head` before starting the app.
setup_logging(settings.log_level)

app = FastAPI(title=settings.app_name)
register_error_handlers(app)
register_middleware(app)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(applications.router)


@app.get("/")
def home():
    return {"message": "Job Application Tracker API is live"}
