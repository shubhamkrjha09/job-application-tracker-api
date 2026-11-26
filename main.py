# Kept so the existing start command (`uvicorn main:app`) keeps working on Render.
# The application now lives in the `app/` package.
from app.main import app  # noqa: F401
