import io
import json
import zipfile
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from pydantic import BaseModel

from app.models.applications import Application, ApplicationDraft, ApplicationAudit
from app.models.business import Business
from app.models.grants import GrantMatch, Grant, ApplicationTemplate
from app.services.audit import build_audit_report
from app.models.business import Document
from app.schemas.application import ApplicationCreate, ApplicationRead
from app.workflows.application import build_application_draft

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


@router.get("/{application_id}", response_model=ApplicationRead)
async def get_application(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Application).where(Application.id == application_id))
    application = result.scalar_one_or_none()
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


class ApplicationFromMatch(BaseModel):
    match_id: UUID


@router.post("/from-match")
async def create_from_match(
    payload: ApplicationFromMatch,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(GrantMatch).where(GrantMatch.id == payload.match_id))
    match = result.scalar_one_or_none()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    application = Application(
        business_id=match.business_id,
        grant_id=match.grant_id,
        status="draft",
    )
    session.add(application)
    await session.commit()
    await session.refresh(application)
    return {"application_id": str(application.id)}


@router.post("/{application_id}/draft")
async def create_draft(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    draft = await build_application_draft(session, application_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Application not found")
    return {"draft_id": str(draft.id), "application_id": str(application_id)}


@router.get("/{application_id}/draft/latest")
async def get_latest_draft(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(
        select(ApplicationDraft)
        .where(ApplicationDraft.application_id == application_id)
        .order_by(desc(ApplicationDraft.created_at))
        .limit(1)
    )
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {"draft_id": str(draft.id), "content": draft.content_json}


@router.post("/{application_id}/audit")
async def run_audit(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    app_result = await session.execute(select(Application).where(Application.id == application_id))
    application = app_result.scalar_one_or_none()
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    business_result = await session.execute(
        select(Business).where(Business.id == application.business_id)
    )
    business = business_result.scalar_one_or_none()
    grant_result = await session.execute(select(Grant).where(Grant.id == application.grant_id))
    grant = grant_result.scalar_one_or_none()
    if not business or not grant:
        raise HTTPException(status_code=404, detail="Business or grant not found")

    docs_result = await session.execute(select(Document).where(Document.business_id == business.id))
    documents = list(docs_result.scalars().all())

    template_result = await session.execute(
        select(ApplicationTemplate)
        .where(ApplicationTemplate.grant_id == grant.id)
        .order_by(desc(ApplicationTemplate.created_at))
        .limit(1)
    )
    template = template_result.scalar_one_or_none()
    required_fields = list((grant.requirements_json or {}).get("required_fields", []))
    if template and template.required_fields:
        required_fields = template.required_fields
    report = build_audit_report(business, documents, required_fields)

    audit = ApplicationAudit(application_id=application.id, findings_json=report)
    application.status = "audited"
    session.add(application)
    session.add(audit)
    await session.commit()
    await session.refresh(audit)
    return {"audit_id": str(audit.id), "report": report}


@router.get("/{application_id}/audit/latest")
async def get_latest_audit(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(
        select(ApplicationAudit)
        .where(ApplicationAudit.application_id == application_id)
        .order_by(desc(ApplicationAudit.created_at))
        .limit(1)
    )
    audit = result.scalar_one_or_none()
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    return {"audit_id": str(audit.id), "report": audit.findings_json}


@router.get("/{application_id}/package")
async def download_package(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    # Grab latest draft or generate one
    result = await session.execute(
        select(ApplicationDraft)
        .where(ApplicationDraft.application_id == application_id)
        .order_by(desc(ApplicationDraft.created_at))
        .limit(1)
    )
    draft = result.scalar_one_or_none()
    if not draft:
        draft = await build_application_draft(session, application_id)
        if not draft:
            raise HTTPException(status_code=404, detail="Application not found")

    # Build evidence list
    app_result = await session.execute(select(Application).where(Application.id == application_id))
    application = app_result.scalar_one_or_none()
    documents: list[Document] = []
    business = None
    if application:
        docs_result = await session.execute(select(Document).where(Document.business_id == application.business_id))
        documents = list(docs_result.scalars().all())
        business_result = await session.execute(
            select(Business).where(Business.id == application.business_id)
        )
        business = business_result.scalar_one_or_none()

    evidence_payload = [
        {
            "id": str(doc.id),
            "filename": doc.filename,
            "mime_type": doc.mime_type,
            "storage_key": doc.storage_key,
            "extraction_status": doc.extraction_status,
        }
        for doc in documents
    ]

    audit_result = await session.execute(
        select(ApplicationAudit)
        .where(ApplicationAudit.application_id == application_id)
        .order_by(desc(ApplicationAudit.created_at))
        .limit(1)
    )
    audit = audit_result.scalar_one_or_none()

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("draft.json", json.dumps(draft.content_json, indent=2))
        if business:
            profile_payload = {
                "business_id": str(business.id),
                "name": business.name,
                "legal_name": business.legal_name,
                "naics": business.naics,
                "revenue": business.revenue,
                "employee_count": business.employee_count,
                "province": business.province,
                "website": business.website,
                "profile_json": business.profile_json,
            }
            archive.writestr("profile.json", json.dumps(profile_payload, indent=2))
        archive.writestr("evidence.json", json.dumps(evidence_payload, indent=2))
        if audit:
            archive.writestr("audit.json", json.dumps(audit.findings_json, indent=2))

    buffer.seek(0)
    filename = f"application_{application_id}.zip"
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
