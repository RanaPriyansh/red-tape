from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.grants import Grant, EligibilityRule
from app.schemas.grant import GrantCreate, GrantRead
from app.services.grant_import import import_grants_from_bytes, parse_date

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


@router.get("/{grant_id}", response_model=GrantRead)
async def get_grant(
    grant_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Grant).where(Grant.id == grant_id))
    grant = result.scalar_one_or_none()
    if not grant:
        raise HTTPException(status_code=404, detail="Grant not found")
    return grant


class GrantBatch(BaseModel):
    grants: List[GrantCreate]


@router.post("/batch", response_model=list[GrantRead])
async def create_grants_batch(
    payload: GrantBatch,
    session: AsyncSession = Depends(get_db_session),
):
    grants: list[Grant] = []
    for item in payload.grants:
        grant = Grant(**item.model_dump(exclude_unset=True))
        session.add(grant)
        grants.append(grant)
    await session.commit()
    for grant in grants:
        await session.refresh(grant)
    return grants


@router.post("/import", response_model=list[GrantRead])
async def import_grants(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db_session),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="File name required")
    raw = await file.read()
    try:
        items = import_grants_from_bytes(file.filename, raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created: list[Grant] = []
    for item in items:
        grant = Grant(
            name=item.get("name") or "",
            sponsor=item.get("sponsor") or "",
            region=item.get("region") or "",
            status=item.get("status") or "active",
            deadline=parse_date(item.get("deadline")),
            url=item.get("url"),
            summary=item.get("summary"),
            requirements_json=item.get("requirements") or {},
        )
        session.add(grant)
        await session.flush()
        created.append(grant)

        for rule in item.get("rules", []) or []:
            rule_entity = EligibilityRule(
                grant_id=grant.id,
                rule_type=rule.get("rule_type", "hard"),
                rule_json=rule.get("rule_json", {}),
            )
            session.add(rule_entity)

    await session.commit()
    for grant in created:
        await session.refresh(grant)
    return created
