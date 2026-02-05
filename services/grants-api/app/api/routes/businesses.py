from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.business import Business
from app.schemas.business import BusinessCreate, BusinessRead, BusinessUpdate
from app.workflows.profile import refresh_profile_from_documents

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


@router.get("/{business_id}", response_model=BusinessRead)
async def get_business(
    business_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Business).where(Business.id == business_id))
    business = result.scalar_one_or_none()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    return business


@router.patch("/{business_id}", response_model=BusinessRead)
async def update_business(
    business_id: UUID,
    payload: BusinessUpdate,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Business).where(Business.id == business_id))
    business = result.scalar_one_or_none()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(business, key, value)
    session.add(business)
    await session.commit()
    await session.refresh(business)
    return business


@router.post("/{business_id}/profile/refresh", response_model=BusinessRead)
async def refresh_profile(
    business_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    business = await refresh_profile_from_documents(session, business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    return business
