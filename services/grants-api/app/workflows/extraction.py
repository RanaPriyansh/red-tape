from sqlalchemy.ext.asyncio import AsyncSession

from app.models.business import Document
from app.services.extraction import extract_document_bytes
from app.services.storage import StorageClient


async def extract_document(session: AsyncSession, document: Document) -> Document:
    """Download a document from storage, extract text/structure, and persist."""
    storage = StorageClient()
    data = storage.download_bytes(document.storage_key)
    result = extract_document_bytes(document.filename, document.mime_type, data)

    document.extracted_text = result.text
    document.extracted_json = result.data or {}
    document.extraction_status = "complete"

    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document
