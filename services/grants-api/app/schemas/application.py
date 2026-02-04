from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMBase


class ApplicationCreate(BaseModel):
    business_id: UUID
    grant_id: UUID
    submission_method: str | None = None


class ApplicationRead(ORMBase):
    id: UUID
    business_id: UUID
    grant_id: UUID
    status: str
    submission_method: str | None = None
    submitted_at: datetime | None = None
