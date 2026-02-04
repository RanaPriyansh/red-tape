from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class EvidenceItem(BaseModel):
    source: str
    location: str | None = None
    excerpt: str | None = None
    confidence: float | None = None


class BusinessProfile(BaseModel):
    name: str
    legal_name: str | None = None
    naics: str | None = None
    revenue: int | None = None
    employee_count: int | None = None
    province: str | None = None
    website: str | None = None
    incorporation_date: datetime | None = None
    certifications: List[str] = []
    evidence: List[EvidenceItem] = []


class GrantSummary(BaseModel):
    grant_id: str
    name: str
    sponsor: str
    region: str
    deadline: datetime | None = None
    max_funding: str | None = None
    tags: List[str] = []


class GrantEligibility(BaseModel):
    grant_id: str
    eligible: bool
    score: float | None = None
    reasons: List[str] = []
    missing_fields: List[str] = []
