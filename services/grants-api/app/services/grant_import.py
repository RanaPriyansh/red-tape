import csv
import io
import json
from dataclasses import dataclass
from datetime import datetime
from json import JSONDecodeError
from typing import Any

from app.models.grants import Grant, EligibilityRule


@dataclass
class GrantImportResult:
    grants: list[Grant]
    rules: list[EligibilityRule]


def import_grants_from_bytes(filename: str, data: bytes) -> list[dict[str, Any]]:
    name = filename.lower()
    if name.endswith(".json"):
        return _parse_json(data)
    if name.endswith(".csv"):
        return _parse_csv(data)
    raise ValueError("Unsupported file type")


def _parse_json(data: bytes) -> list[dict[str, Any]]:
    try:
        payload = json.loads(data.decode("utf-8"))
    except JSONDecodeError as exc:
        raise ValueError("Invalid JSON payload") from exc
    if isinstance(payload, dict) and "grants" in payload:
        grants = payload["grants"]
    else:
        grants = payload
    if not isinstance(grants, list):
        raise ValueError("JSON payload must be a list of grants or {grants: []}")
    return grants


def _parse_csv(data: bytes) -> list[dict[str, Any]]:
    text = data.decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))
    grants: list[dict[str, Any]] = []
    for row in reader:
        grants.append({k: (v or "").strip() for k, v in row.items()})
    return grants


def build_grant_entities(items: list[dict[str, Any]]) -> GrantImportResult:
    grants: list[Grant] = []
    rules: list[EligibilityRule] = []

    for item in items:
        deadline = parse_date(item.get("deadline"))
        grant = Grant(
            name=item.get("name") or "",
            sponsor=item.get("sponsor") or "",
            region=item.get("region") or "",
            status=item.get("status") or "active",
            deadline=deadline,
            url=item.get("url"),
            summary=item.get("summary"),
            requirements_json=item.get("requirements") or {},
        )
        grants.append(grant)

        for rule in item.get("rules", []) or []:
            rule_entity = EligibilityRule(
                grant_id=grant.id,
                rule_type=rule.get("rule_type", "hard"),
                rule_json=rule.get("rule_json", {}),
            )
            rules.append(rule_entity)

    return GrantImportResult(grants=grants, rules=rules)


def parse_date(raw: Any) -> datetime | None:
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw
    try:
        return datetime.fromisoformat(str(raw))
    except ValueError:
        return None
