from typing import Any

from app.models.business import Business, Document


def build_audit_report(
    business: Business,
    documents: list[Document],
    required_fields: list[str],
) -> dict[str, Any]:
    profile = business.profile_json or {}
    combined = {
        **profile,
        "name": business.name,
        "legal_name": business.legal_name,
        "naics": business.naics,
        "revenue": business.revenue,
        "employee_count": business.employee_count,
        "province": business.province,
        "website": business.website,
    }

    missing_fields: list[str] = []
    for field in required_fields:
        value = _get_field(combined, field)
        if value is None or value == "" or value == []:
            missing_fields.append(field)

    has_docs = len(documents) > 0
    has_extracted_text = any(doc.extracted_text for doc in documents)
    if not has_docs:
        evidence_status = "missing"
    elif not has_extracted_text:
        evidence_status = "partial"
    else:
        evidence_status = "ok"

    notes: list[str] = []
    if missing_fields:
        notes.append("Missing required fields")
    if evidence_status != "ok":
        notes.append("Evidence extraction incomplete")

    return {
        "business_id": str(business.id),
        "required_fields": required_fields,
        "missing_fields": missing_fields,
        "evidence_status": evidence_status,
        "document_count": len(documents),
        "notes": notes,
    }


def _get_field(payload: dict[str, Any], path: str) -> Any:
    current: Any = payload
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current
