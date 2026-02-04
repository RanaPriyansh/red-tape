from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.business import Business
from app.schemas.business import BusinessCreate, BusinessRead

router = APIRouter()


@router.post("", response_model=BusinessRead)
async def create_business(
    payload: BusinessCreate,
    session: AsyncSession = Depends(get_db_session),
):
    business = Business(**payload.model_dump(exclude_unset=True))
    session.add(business)
    await session.commit()
    await session.refresh(business)
    return business


@router.get("", response_model=list[BusinessRead])
async def list_businesses(
    limit: int = 50,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Business).limit(limit))
    return list(result.scalars().all())
