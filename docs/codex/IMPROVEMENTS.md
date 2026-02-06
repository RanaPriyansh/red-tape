# IMPROVEMENTS

Last updated: 2026-02-06 (local)

## P0 (correctness / data integrity / security)
- [x] Allow direct local dependency references in Hatch metadata for editable service installs.
  Evidence: `services/grants-api/pyproject.toml`, `services/agents/pyproject.toml`, successful `pip install -e ".[dev]"` from each service directory.
- [x] Harden grants import error handling so malformed JSON returns API 400 instead of unhandled errors.
  Evidence: `services/grants-api/app/services/grant_import.py`, `services/grants-api/tests/test_grant_import.py`.
- [x] Ensure application draft JSON payload never includes non-JSON-serializable values (e.g., raw `datetime`).
  Evidence: `services/grants-api/app/workflows/application.py`, `services/grants-api/tests/test_application_workflow.py`.

## P1 (reliability / UX / performance)
- [x] Validate `business_id` on document upload and return clear client errors for unknown business IDs.
  Evidence: `services/grants-api/app/api/routes/documents.py`.
- [x] Add grants-api unit tests for import parsing and draft payload serialization edge cases.
  Evidence: `services/grants-api/tests/test_grant_import.py`, `services/grants-api/tests/test_application_workflow.py`.
- [x] Add baseline check command(s) in docs/codex notes/playbook for repeatable session validation.
  Evidence: `docs/codex/NOTES.md`.
- [ ] Make root-level Python dependency setup deterministic (current multi-`-e` root install path resolution is brittle).
  Evidence: root pip invocation attempted `/Users/priyansh/Documents/packages/shared` and failed.

## P2 (refactor / maintainability)
- [ ] Replace mutable list defaults in shared Pydantic models with explicit factories.
  Evidence: `packages/shared/src/redtape_shared/schemas.py` uses `[]` defaults.
- [ ] Expand extraction beyond text/CSV/JSON placeholders for PDFs and office docs.
  Evidence: `services/grants-api/app/services/extraction.py` returns `"binary extraction pending"` for binaries.
- [ ] Add route-level response schemas for workflow endpoints currently returning untyped dict payloads.

## Active focus this session
1. Define a root-level setup script for repeatable Python service bootstrapping.
2. Add first agents test(s) around task request/response handling.
3. Add route-level tests for grants-api upload validation and import failure mapping.
