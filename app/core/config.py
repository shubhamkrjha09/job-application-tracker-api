from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://localhost:5432/jobtracker"
    app_name: str = "Job Application Tracker API"
    log_level: str = "INFO"

    # Set a long random JWT_SECRET in every real environment
    # (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
    # HS256 needs at least 32 bytes of key; the app refuses to start with a shorter one.
    jwt_secret: str = Field(default="dev-only-insecure-secret-change-me-0000", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30


settings = Settings()
