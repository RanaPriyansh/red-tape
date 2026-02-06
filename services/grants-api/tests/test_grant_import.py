import pytest

from app.services.grant_import import import_grants_from_bytes


def test_import_grants_rejects_invalid_json_payload() -> None:
    with pytest.raises(ValueError, match="Invalid JSON payload"):
        import_grants_from_bytes("grants.json", b"{invalid-json")


def test_import_grants_accepts_wrapped_json_payload() -> None:
    payload = b'{"grants": [{"name": "Grant A", "sponsor": "Agency", "region": "Canada"}]}'
    parsed = import_grants_from_bytes("grants.json", payload)

    assert len(parsed) == 1
    assert parsed[0]["name"] == "Grant A"
    assert parsed[0]["sponsor"] == "Agency"
    assert parsed[0]["region"] == "Canada"
