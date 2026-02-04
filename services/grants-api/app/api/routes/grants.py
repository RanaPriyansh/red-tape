from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.grants import Grant
from app.schemas.grant import GrantCreate, GrantRead

router = APIRouter()


@router.post("", response_model=GrantRead)
async def create_grant(
    payload: GrantCreate,
    session: AsyncSession = Depends(get_db_session),
):
    grant = Grant(**payload.model_dump(exclude_unset=True))
    session.add(grant)
    await session.commit()
    await session.refresh(grant)
    return grant


@router.get("", response_model=list[GrantRead])
async def list_grants(
    limit: int = 50,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Grant).limit(limit))
    return list(result.scalars().all())
