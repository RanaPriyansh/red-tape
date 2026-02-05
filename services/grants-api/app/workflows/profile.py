import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.business import Business, Document

ALIASES = {
    "revenue": {"revenue", "annual_revenue", "gross_revenue", "total_revenue"},
    "employee_count": {"employees", "employee_count", "headcount", "staff"},
    "province": {"province", "state", "region"},
    "naics": {"naics", "naics_code"},
    "legal_name": {"legal_name", "registered_name"},
    "website": {"website", "url", "site"},
}


async def refresh_profile_from_documents(session: AsyncSession, business_id: UUID) -> Business | None:
    result = await session.execute(
        select(Business)
        .where(Business.id == business_id)
        .options(selectinload(Business.documents))
    )
    business = result.scalar_one_or_none()
    if not business:
        return None

    profile = dict(business.profile_json or {})

    for doc in business.documents:
        data = doc.extracted_json or {}
        _merge_from_json(profile, data)

    # Promote to top-level fields if missing
    if business.revenue is None:
        business.revenue = _to_int(profile.get("revenue"))
    if business.employee_count is None:
        business.employee_count = _to_int(profile.get("employee_count"))
    if business.province is None:
        business.province = profile.get("province")
    if business.naics is None:
        business.naics = profile.get("naics")
    if business.legal_name is None:
        business.legal_name = profile.get("legal_name")
    if business.website is None:
        business.website = profile.get("website")

    business.profile_json = profile
    session.add(business)
    await session.commit()
    await session.refresh(business)
    return business


def _merge_from_json(profile: dict[str, Any], data: dict[str, Any]) -> None:
    # direct keys
    for key, aliases in ALIASES.items():
        if key in profile:
            continue
        for alias in aliases:
            if alias in data and data[alias] not in (None, ""):
                profile[key] = data[alias]
                break

    # CSV-style rows
    rows = data.get("rows")
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            for raw_key, raw_val in row.items():
                norm = _norm(raw_key)
                for key, aliases in ALIASES.items():
                    if key in profile:
                        continue
                    if norm in aliases:
                        profile[key] = _normalize_value(key, raw_val)


def _norm(text: str) -> str:
    return re.sub(r"\s+", "_", text.strip().lower())


def _to_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    match = re.findall(r"\d+", str(value).replace(",", ""))
    if not match:
        return None
    try:
        return int(match[0])
    except ValueError:
        return None


def _normalize_value(key: str, value: Any) -> Any:
    if key in {"revenue", "employee_count"}:
        return _to_int(value)
    return value
