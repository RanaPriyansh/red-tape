from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMBase


class GrantMatchRead(ORMBase):
    id: UUID
    business_id: UUID
    grant_id: UUID
    score: float
    status: str
    rationale: str | None = None
