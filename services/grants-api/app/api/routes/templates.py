from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.grants import ApplicationTemplate

router = APIRouter()


class TemplateCreate(BaseModel):
    grant_id: UUID
    name: str = "default"
    required_fields: List[str] = []
    template_json: dict | None = None


@router.post("", response_model=dict)
async def create_template(
    payload: TemplateCreate,
    session: AsyncSession = Depends(get_db_session),
):
    template = ApplicationTemplate(
        grant_id=payload.grant_id,
        name=payload.name,
        required_fields=payload.required_fields,
        template_json=payload.template_json or {},
    )
    session.add(template)
    await session.commit()
    await session.refresh(template)
    return {
        "id": str(template.id),
        "grant_id": str(template.grant_id),
        "name": template.name,
        "required_fields": template.required_fields,
    }


@router.get("", response_model=list[dict])
async def list_templates(
    grant_id: UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    query = select(ApplicationTemplate)
    if grant_id:
        query = query.where(ApplicationTemplate.grant_id == grant_id)
    result = await session.execute(query.order_by(desc(ApplicationTemplate.created_at)).limit(100))
    templates = result.scalars().all()
    return [
        {
            "id": str(template.id),
            "grant_id": str(template.grant_id),
            "name": template.name,
            "required_fields": template.required_fields,
        }
        for template in templates
    ]


@router.get("/{template_id}", response_model=dict)
async def get_template(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(ApplicationTemplate).where(ApplicationTemplate.id == template_id))
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return {
        "id": str(template.id),
        "grant_id": str(template.grant_id),
        "name": template.name,
        "required_fields": template.required_fields,
        "template_json": template.template_json,
    }
