from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMBase


class DocumentRead(ORMBase):
    id: UUID
    business_id: UUID
    filename: str
    mime_type: str
    storage_key: str
    size_bytes: int
    uploaded_at: datetime | None = None
