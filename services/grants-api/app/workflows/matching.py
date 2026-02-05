from typing import Sequence
from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.business import Business
from app.models.grants import Grant, GrantMatch
from app.services.eligibility import evaluate_rules


def _format_rationale(outcome) -> str:
    parts = []
    if outcome.passed:
        parts.append(f"passed: {', '.join(outcome.passed)}")
    if outcome.failed:
        parts.append(f"failed: {', '.join(outcome.failed)}")
    if outcome.missing:
        parts.append(f"missing: {', '.join(outcome.missing)}")
    return " | ".join(parts)


async def match_business_to_grants(session: AsyncSession, business_id: UUID) -> Sequence[dict]:
    """Run eligibility scoring and persist grant matches."""
    result = await session.execute(select(Business).where(Business.id == business_id))
    business = result.scalar_one_or_none()
    if not business:
        return []

    profile = business.profile_json or {}
    await session.execute(delete(GrantMatch).where(GrantMatch.business_id == business.id))
    grants_result = await session.execute(select(Grant).options(selectinload(Grant.rules)))
    grants = list(grants_result.scalars().all())

    matches: list[dict] = []
    for grant in grants:
        outcome = evaluate_rules(profile, grant.rules)
        match = GrantMatch(
            business_id=business.id,
            grant_id=grant.id,
            score=outcome.score,
            status="eligible" if outcome.eligible else "ineligible",
            rationale=_format_rationale(outcome),
        )
        session.add(match)
        matches.append(
            {
                "match_id": str(match.id),
                "grant_id": str(grant.id),
                "score": outcome.score,
                "eligible": outcome.eligible,
                "missing": outcome.missing,
                "failed": outcome.failed,
            }
        )

    await session.commit()
    return matches
