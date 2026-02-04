from dataclasses import dataclass
from typing import Any

from app.models.grants import EligibilityRule


@dataclass
class EligibilityOutcome:
    eligible: bool
    score: float
    passed: list[str]
    failed: list[str]
    missing: list[str]


def evaluate_rules(profile: dict[str, Any], rules: list[EligibilityRule]) -> EligibilityOutcome:
    passed: list[str] = []
    failed: list[str] = []
    missing: list[str] = []
    hard_failed: list[str] = []
    hard_missing: list[str] = []

    if not rules:
        return EligibilityOutcome(eligible=False, score=0.0, passed=[], failed=[], missing=["no_rules"])

    for rule in rules:
        rule_json = rule.rule_json or {}
        field = rule_json.get("field")
        op = rule_json.get("op")
        value = rule_json.get("value")
        minimum = rule_json.get("min")
        maximum = rule_json.get("max")

        if not field:
            failed.append("invalid_rule")
            continue

        current = _get_field(profile, field)
        if current is None:
            missing.append(field)
            if rule.rule_type == "hard":
                hard_missing.append(field)
            continue

        if _evaluate_condition(current, op, value, minimum, maximum):
            passed.append(field)
        else:
            failed.append(field)
            if rule.rule_type == "hard":
                hard_failed.append(field)

    total = len(passed) + len(failed)
    score = (len(passed) / total) if total else 0.0
    eligible = not hard_failed and not hard_missing
    return EligibilityOutcome(eligible=eligible, score=score, passed=passed, failed=failed, missing=missing)


def _get_field(profile: dict[str, Any], path: str) -> Any:
    current: Any = profile
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _evaluate_condition(current: Any, op: str | None, value: Any, minimum: Any, maximum: Any) -> bool:
    if op in (None, "eq"):
        return current == value
    if op == "in":
        if isinstance(current, list):
            return any(item in (value or []) for item in current)
        return current in (value or [])
    if op == "gte":
        return current >= value
    if op == "lte":
        return current <= value
    if op == "between":
        if minimum is None or maximum is None:
            return False
        return minimum <= current <= maximum
    if op == "exists":
        return current is not None
    return False
