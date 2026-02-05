import json
import logging
from pathlib import Path

import httpx

from redtape_agents.config import settings

logger = logging.getLogger("redtape_agents.tasks")

SOURCES_DIR = Path(__file__).resolve().parent / "sources"


def research_grants() -> dict:
    """Refresh grant catalog from local seed or external sources."""
    logger.info("Starting grant research job")
    seed_path = SOURCES_DIR / "grants_seed.json"
    if not seed_path.exists():
        return {"status": "missing_seed"}
    payload = json.loads(seed_path.read_text())
    with httpx.Client(timeout=30) as client:
        response = client.post(f"{settings.grants_api_url}/grants/batch", json=payload)
        response.raise_for_status()
    return {"status": "ok", "count": len(payload.get("grants", []))}


def extract_document(document_id: str) -> dict:
    """Trigger extraction for a document in the API."""
    logger.info("Extracting document %s", document_id)
    with httpx.Client(timeout=60) as client:
        response = client.post(f"{settings.grants_api_url}/documents/{document_id}/extract")
        response.raise_for_status()
    return {"document_id": document_id, "status": "ok"}


def match_business(business_id: str) -> dict:
    """Run matching pipeline for a business."""
    logger.info("Matching business %s", business_id)
    with httpx.Client(timeout=60) as client:
        response = client.post(
            f"{settings.grants_api_url}/matching/run",
            json={"business_id": business_id},
        )
        response.raise_for_status()
        data = response.json()
    return {"business_id": business_id, "status": "ok", "matches": data.get("matches", [])}


def draft_application(application_id: str) -> dict:
    """Placeholder: draft application fields and narratives."""
    logger.info("Drafting application %s", application_id)
    with httpx.Client(timeout=60) as client:
        response = client.post(f"{settings.grants_api_url}/applications/{application_id}/draft")
        response.raise_for_status()
        data = response.json()
    return {"application_id": application_id, "status": "ok", "draft_id": data.get("draft_id")}


def audit_application(application_id: str) -> dict:
    """Placeholder: verify evidence for application claims."""
    logger.info("Auditing application %s", application_id)
    with httpx.Client(timeout=60) as client:
        response = client.post(f"{settings.grants_api_url}/applications/{application_id}/audit")
        response.raise_for_status()
        data = response.json()
    return {"application_id": application_id, "status": "ok", "audit_id": data.get("audit_id")}
