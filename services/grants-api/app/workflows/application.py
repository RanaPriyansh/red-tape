from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.applications import Application, ApplicationDraft
from app.models.business import Business, Document
from app.models.grants import Grant, ApplicationTemplate
from app.services.eligibility import evaluate_rules


def _document_payload(doc: Document) -> dict:
    return {
        "id": str(doc.id),
        "filename": doc.filename,
        "mime_type": doc.mime_type,
        "storage_key": doc.storage_key,
        "extraction_status": doc.extraction_status,
        "extracted_at": doc.extracted_at.isoformat() if doc.extracted_at else None,
    }


async def build_application_draft(session: AsyncSession, application_id: UUID) -> ApplicationDraft | None:
    result = await session.execute(
        select(Application)
        .where(Application.id == application_id)
    )
    application = result.scalar_one_or_none()
    if not application:
        return None

    business_result = await session.execute(
        select(Business)
        .where(Business.id == application.business_id)
        .options(selectinload(Business.documents))
    )
    business = business_result.scalar_one_or_none()
    grant_result = await session.execute(select(Grant).where(Grant.id == application.grant_id).options(selectinload(Grant.rules)))
    grant = grant_result.scalar_one_or_none()
    if not business or not grant:
        return None

    profile = business.profile_json or {}
    outcome = evaluate_rules(profile, grant.rules)
    template_result = await session.execute(
        select(ApplicationTemplate)
        .where(ApplicationTemplate.grant_id == grant.id)
        .order_by(ApplicationTemplate.created_at.desc())
        .limit(1)
    )
    template = template_result.scalar_one_or_none()

    requirements = grant.requirements_json or {}
    required_fields = list(requirements.get("required_fields", []))
    template_payload = None
    if template:
        if template.required_fields:
            required_fields = template.required_fields
        template_payload = template.template_json

    draft_payload = {
        "generated_at": datetime.utcnow().isoformat(),
        "application_id": str(application.id),
        "grant": {
            "id": str(grant.id),
            "name": grant.name,
            "sponsor": grant.sponsor,
            "region": grant.region,
            "deadline": grant.deadline.isoformat() if grant.deadline else None,
            "summary": grant.summary,
        },
        "business": {
            "id": str(business.id),
            "name": business.name,
            "legal_name": business.legal_name,
            "naics": business.naics,
            "revenue": business.revenue,
            "employee_count": business.employee_count,
            "province": business.province,
            "website": business.website,
            "profile": profile,
        },
        "eligibility": {
            "eligible": outcome.eligible,
            "score": outcome.score,
            "missing": outcome.missing,
            "failed": outcome.failed,
        },
        "required_fields": required_fields,
        "template": template_payload,
        "documents": [_document_payload(doc) for doc in business.documents],
        "notes": "MVP draft. Narrative and form mapping to be added.",
    }

    application.status = "drafted"
    draft = ApplicationDraft(application_id=application.id, content_json=draft_payload)
    session.add(application)
    session.add(draft)
    await session.commit()
    await session.refresh(draft)
    return draft
