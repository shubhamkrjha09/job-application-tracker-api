from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.db.models import ApplicationStatus


class Application(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    status: ApplicationStatus
    applied_on: date | None
    job_url: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ApplicationCreate(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    applied_on: date | None = None
    job_url: HttpUrl | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)


class ApplicationUpdate(BaseModel):
    """PATCH body: send only the fields you want to change."""

    status: ApplicationStatus | None = None
    applied_on: date | None = None
    job_url: HttpUrl | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to update")
        return self


class ApplicationPage(BaseModel):
    items: list[Application]
    total: int
    limit: int
    offset: int
