import asyncio

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.business import Document
from app.schemas.document import DocumentRead
from app.services.storage import StorageClient

router = APIRouter()
storage_client = StorageClient()


@router.post("/upload", response_model=DocumentRead)
async def upload_document(
    business_id: str = Form(...),
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db_session),
):
    stored = await asyncio.to_thread(
        storage_client.upload_fileobj,
        business_id,
        file.file,
        file.filename,
        file.content_type or "application/octet-stream",
    )

    document = Document(
        business_id=business_id,
        filename=file.filename,
        mime_type=file.content_type or "application/octet-stream",
        storage_key=stored.key,
        size_bytes=0,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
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
