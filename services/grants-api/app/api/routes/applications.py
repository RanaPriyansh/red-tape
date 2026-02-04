from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.applications import Application
from app.schemas.application import ApplicationCreate, ApplicationRead

router = APIRouter()


@router.post("", response_model=ApplicationRead)
async def create_application(
    payload: ApplicationCreate,
    session: AsyncSession = Depends(get_db_session),
):
    application = Application(**payload.model_dump(exclude_unset=True))
    session.add(application)
    await session.commit()
    await session.refresh(application)
    return application


@router.get("", response_model=list[ApplicationRead])
async def list_applications(
    limit: int = 50,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Application).limit(limit))
    return list(result.scalars().all())
