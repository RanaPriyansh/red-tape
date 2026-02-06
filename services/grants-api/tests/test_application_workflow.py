from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.workflows.application import _document_payload


def test_document_payload_serializes_extracted_at_to_isoformat() -> None:
    extracted_at = datetime(2026, 2, 6, 10, 0, tzinfo=timezone.utc)
    doc = SimpleNamespace(
        id=uuid4(),
        filename="proof.pdf",
        mime_type="application/pdf",
        storage_key="businesses/1/proof.pdf",
        extraction_status="complete",
        extracted_at=extracted_at,
    )

    payload = _document_payload(doc)

    assert payload["extracted_at"] == extracted_at.isoformat()


def test_document_payload_keeps_null_extracted_at() -> None:
    doc = SimpleNamespace(
        id=uuid4(),
        filename="proof.pdf",
        mime_type="application/pdf",
        storage_key="businesses/1/proof.pdf",
        extraction_status="pending",
        extracted_at=None,
    )

    payload = _document_payload(doc)

    assert payload["extracted_at"] is None
