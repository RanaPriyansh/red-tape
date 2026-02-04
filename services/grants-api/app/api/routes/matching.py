from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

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
