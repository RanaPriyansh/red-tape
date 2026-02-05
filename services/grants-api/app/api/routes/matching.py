from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.grants import GrantMatch, Grant

from app.db.session import get_db_session
from app.workflows.matching import match_business_to_grants

router = APIRouter()


class MatchRequest(BaseModel):
    business_id: UUID


@router.post("/run")
async def run_matching(
    payload: MatchRequest,
    session: AsyncSession = Depends(get_db_session),
):
    matches = await match_business_to_grants(session, payload.business_id)
    return {"business_id": payload.business_id, "matches": matches}


@router.get("/business/{business_id}")
async def list_matches_for_business(
    business_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(
        select(GrantMatch, Grant)
        .join(Grant, Grant.id == GrantMatch.grant_id)
        .where(GrantMatch.business_id == business_id)
        .limit(100)
    )
    rows = result.all()
    if not rows:
        return {"business_id": business_id, "matches": []}
    matches = []
    for match, grant in rows:
        matches.append(
            {
                "match_id": str(match.id),
                "grant_id": str(grant.id),
                "grant_name": grant.name,
                "score": match.score,
                "status": match.status,
                "rationale": match.rationale,
                "deadline": grant.deadline,
            }
        )
    return {"business_id": business_id, "matches": matches}
