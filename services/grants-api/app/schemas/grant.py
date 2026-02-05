from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMBase


class GrantCreate(BaseModel):
    name: str
    sponsor: str
    region: str
    status: str = "active"
    deadline: datetime | None = None
    url: str | None = None
    summary: str | None = None
    requirements_json: dict | None = None


class GrantRead(ORMBase):
    id: UUID
    name: str
    sponsor: str
    region: str
    status: str
    deadline: datetime | None = None
    url: str | None = None
    summary: str | None = None
    requirements_json: dict | None = None
