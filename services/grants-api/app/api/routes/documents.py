import asyncio
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.business import Document, Business
from app.schemas.document import DocumentRead, DocumentUpdate
from app.services.queue import QueueClient
from app.services.storage import StorageClient
from app.workflows.extraction import extract_document

router = APIRouter()
storage_client = StorageClient()
queue_client = QueueClient()


@router.post("/upload", response_model=DocumentRead)
async def upload_document(
    business_id: UUID = Form(...),
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db_session),
):
    business_result = await session.execute(select(Business).where(Business.id == business_id))
    business = business_result.scalar_one_or_none()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    # Determine file size without reading into memory
    file.file.seek(0, 2)
    size_bytes = file.file.tell()
    file.file.seek(0)

    stored = await asyncio.to_thread(
        storage_client.upload_fileobj,
        str(business_id),
        file.file,
        file.filename,
        file.content_type or "application/octet-stream",
    )

    document = Document(
        business_id=business_id,
        filename=file.filename,
        mime_type=file.content_type or "application/octet-stream",
        storage_key=stored.key,
        size_bytes=size_bytes,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    try:
        queue_client.enqueue("redtape_agents.tasks.extract_document", str(document.id))
    except Exception:
        # Queue is optional for local dev; extraction can be triggered manually.
        pass
    return document


@router.get("", response_model=list[DocumentRead])
async def list_documents(
    business_id: str | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    query = select(Document)
    if business_id:
        query = query.where(Document.business_id == business_id)
    result = await session.execute(query.limit(100))
    return list(result.scalars().all())


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(
    document_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.post("/{document_id}/extract", response_model=DocumentRead)
async def extract_document_route(
    document_id: UUID,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    document.extraction_status = "processing"
    session.add(document)
    await session.commit()
    await session.refresh(document)
    document = await extract_document(session, document)
    document.extracted_at = datetime.utcnow()
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document


@router.patch("/{document_id}", response_model=DocumentRead)
async def update_document(
    document_id: UUID,
    payload: DocumentUpdate,
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(document, key, value)
    if payload.extraction_status == "complete" and not document.extracted_at:
        document.extracted_at = datetime.utcnow()
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document
