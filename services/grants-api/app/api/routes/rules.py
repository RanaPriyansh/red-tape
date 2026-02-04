from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.grants import EligibilityRule

router = APIRouter()


class RuleCreate(BaseModel):
    grant_id: UUID
    rule_type: str = "hard"
    rule_json: dict


@router.post("", response_model=dict)
async def create_rule(
    payload: RuleCreate,
    session: AsyncSession = Depends(get_db_session),
):
    rule = EligibilityRule(
        grant_id=payload.grant_id,
        rule_type=payload.rule_type,
        rule_json=payload.rule_json,
    )
    session.add(rule)
    await session.commit()
    await session.refresh(rule)
    return {
        "id": str(rule.id),
        "grant_id": str(rule.grant_id),
        "rule_type": rule.rule_type,
        "rule_json": rule.rule_json,
    }


@router.get("", response_model=list[dict])
async def list_rules(
    grant_id: UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    query = select(EligibilityRule)
    if grant_id:
        query = query.where(EligibilityRule.grant_id == grant_id)
    result = await session.execute(query.limit(100))
    rules = result.scalars().all()
    return [
        {
            "id": str(rule.id),
            "grant_id": str(rule.grant_id),
            "rule_type": rule.rule_type,
            "rule_json": rule.rule_json,
        }
        for rule in rules
    ]
