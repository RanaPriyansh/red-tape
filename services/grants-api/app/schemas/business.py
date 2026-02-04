from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMBase


class BusinessCreate(BaseModel):
    name: str
    legal_name: str | None = None
    naics: str | None = None
    revenue: int | None = None
    employee_count: int | None = None
    province: str | None = None
    website: str | None = None
    profile_json: dict | None = None


class BusinessUpdate(BaseModel):
    name: str | None = None
    legal_name: str | None = None
    naics: str | None = None
    revenue: int | None = None
    employee_count: int | None = None
    province: str | None = None
    website: str | None = None
    profile_json: dict | None = None


class BusinessRead(ORMBase):
    id: UUID
    name: str
    legal_name: str | None = None
    naics: str | None = None
    revenue: int | None = None
    employee_count: int | None = None
    province: str | None = None
    website: str | None = None
    profile_json: dict | None = None
