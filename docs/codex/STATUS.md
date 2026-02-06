# STATUS

Last updated: 2026-02-06 (local)

## What this project is
Project Red Tape is a monorepo for an AI-driven grant automation platform with an existing hold-on-line voice agent.
Evidence:
- `README.md`
- `docs/architecture.md`

## What works now (evidence-backed)
- Grants API boots as a FastAPI app and mounts domain routes for businesses, documents, grants, rules, templates, matching, applications, and workflows.
  Evidence: `services/grants-api/app/main.py`, `services/grants-api/app/api/router.py`
- Core grant pipeline logic is implemented:
  - document extraction workflow and placeholder extractors
  - business profile refresh from extracted document JSON
  - eligibility scoring and match persistence
  - application draft generation, audit generation, package ZIP export
  Evidence: `services/grants-api/app/workflows/extraction.py`, `services/grants-api/app/workflows/profile.py`, `services/grants-api/app/services/eligibility.py`, `services/grants-api/app/workflows/matching.py`, `services/grants-api/app/workflows/application.py`, `services/grants-api/app/services/audit.py`
- Agent worker task stubs can call API endpoints for research/import, extraction, matching, draft, and audit operations.
  Evidence: `services/agents/redtape_agents/tasks.py`, `services/agents/redtape_agents/worker.py`
- Web dashboard includes MVP actions to call API endpoints for business creation, document upload, grant import, matching, drafting, audit, and package download.
  Evidence: `apps/web/src/routes/+page.svelte`
- Local infra compose includes Postgres, Redis, and MinIO services.
  Evidence: `infra/docker-compose.yml`
- Voice-agent service includes implementation and tests for transcoding/session flow.
  Evidence: `services/voice-agent/src/redtape/*.py`, `services/voice-agent/tests/test_transcoder.py`, `services/voice-agent/tests/test_flow.py`
- Packaging metadata for direct local dependency references is now accepted for grants-api and agents service builds.
  Evidence: `services/grants-api/pyproject.toml`, `services/agents/pyproject.toml`, `cd services/grants-api && ../../.venv/bin/pip install -e ".[dev]"`, `cd services/agents && ../../.venv/bin/pip install -e ".[dev]"`
- Grants API now has targeted automated regression tests for import parsing and draft document timestamp serialization.
  Evidence: `services/grants-api/tests/test_grant_import.py`, `services/grants-api/tests/test_application_workflow.py`, `cd services/grants-api && PYTHONPATH=. ../../.venv/bin/python -m pytest -q` (4 passed)

## What is missing or unverified
- Agents and web automated tests are still missing.
  Evidence: `cd services/agents && ../../.venv/bin/python -m pytest -q` reported no tests; no web test files found in `apps/web`.
- CI automation config was not found in repository root scan.
  Evidence: `find . -maxdepth 3 -type f \( -name '.github*' -o -name '*.yml' -o -name '*.yaml' \)` returned only `infra/docker-compose.yml`.
- Monorepo-root bulk install command still fails when pip evaluates `file:../../packages/shared` from root context.
  Evidence: `./.venv/bin/pip install -e "./packages/shared" -e "./services/grants-api[dev]" ...` attempted `/Users/priyansh/Documents/packages/shared` and failed.
- End-to-end runtime against real infra (DB/queue/storage) is Unknown / needs verification in this session.

## Completion estimate
Estimated completion: 60-70% toward a production-ready grants platform.
Justification:
- Core MVP domain flows are implemented across API/agents/web.
- Key correctness hardening and grants-api test baseline were added this session.
- Hardening gaps remain in agents/web test coverage, root-level developer setup ergonomics, CI, and operational robustness.

## Top risks and mitigations
- Risk: Root-level one-command editable install is brittle due relative local dependency paths.
  Mitigation: Add a dedicated repo setup script or adjust dependency strategy to avoid cwd-dependent file references.
- Risk: Sparse automated tests for grants pipeline increases regression risk.
  Mitigation: Continue expanding tests to agents/web and route-level error paths.
- Risk: External dependencies (Redis, S3-compatible storage, DB) can fail and currently leak internal failures to clients.
  Mitigation: Improve input validation/error mapping and add graceful failure paths for optional queue/background operations.
