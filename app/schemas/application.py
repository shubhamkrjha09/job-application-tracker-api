from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["Applied", "Interview", "Offer", "Rejected"]


class Application(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    status: Status


class ApplicationCreate(BaseModel):
    company: str = Field(min_length=1)
    role: str = Field(min_length=1)


class ApplicationUpdate(BaseModel):
    status: Status
