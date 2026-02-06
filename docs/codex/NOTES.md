# NOTES

Last updated: 2026-02-06 (local)

## How To Run
- Infra:
  - `cd infra`
  - `docker compose up -d`
  Evidence: `README.md`, `infra/README.md`, `infra/docker-compose.yml`

- Grants API:
  - `cd services/grants-api`
  - `pip install -e ".[dev]"`
  - `PYTHONPATH=. python -m app.db.init_db` (or `alembic upgrade head`)
  - `PYTHONPATH=. python -m uvicorn app.main:app --reload --port 8001`
  Evidence: `services/grants-api/README.md`

- Agents worker:
  - `cd services/agents`
  - `pip install -e ".[dev]"`
  - `python -m redtape_agents.worker`
  Evidence: `services/agents/README.md`

- Web:
  - `cd apps/web`
  - `npm install`
  - `npm run dev`
  Evidence: `README.md`, `apps/web/package.json`

- Voice agent:
  - `cd services/voice-agent`
  - `pip install -e ".[dev]"`
  - `PYTHONPATH=src python -m uvicorn redtape.main:app --reload --port 8000`
  Evidence: `services/voice-agent/README.md`

## How To Test
- Voice-agent tests:
  - `cd services/voice-agent`
  - `PYTHONPATH=src python -m pytest tests/ -v`
  Evidence: `services/voice-agent/README.md`

- Grants API tests:
  - `cd services/grants-api`
  - `PYTHONPATH=. ../../.venv/bin/python -m pytest -q`
  Evidence: `services/grants-api/tests/test_grant_import.py`, `services/grants-api/tests/test_application_workflow.py`

- Agents tests:
  - `cd services/agents`
  - `../../.venv/bin/python -m pytest -q`
  Current result: no tests collected (exit code 5).

## Core Logic Locations
- API entry + routing: `services/grants-api/app/main.py`, `services/grants-api/app/api/router.py`
- Document extraction pipeline: `services/grants-api/app/api/routes/documents.py`, `services/grants-api/app/workflows/extraction.py`, `services/grants-api/app/services/extraction.py`
- Eligibility + matching: `services/grants-api/app/services/eligibility.py`, `services/grants-api/app/workflows/matching.py`
- Application draft/audit/package: `services/grants-api/app/api/routes/applications.py`, `services/grants-api/app/workflows/application.py`, `services/grants-api/app/services/audit.py`
- Agent job bridge: `services/agents/redtape_agents/tasks.py`
- Shared schemas: `packages/shared/src/redtape_shared/schemas.py`
- Voice-agent core: `services/voice-agent/src/redtape/`

## Environment Variables
- Grants API: `DATABASE_URL`, `REDIS_URL`, `S3_*`, `LOG_LEVEL`, `ENABLE_PORTAL_AUTOMATION`
  Evidence: `services/grants-api/.env.example`
- Agents: `REDIS_URL`, `GRANTS_API_URL`
  Evidence: `services/agents/.env.example`
- Web: `VITE_API_BASE_URL`
  Evidence: `apps/web/.env.example`
- Voice agent: `GEMINI_API_KEY`, `GEMINI_WS_URL`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `LOG_LEVEL`
  Evidence: `services/voice-agent/.env.example`

## Gotchas and Invariants
- `rg` is not installed in this environment; use `find`/`grep` alternatives.
  Evidence: `zsh:1: command not found: rg`
- Editable install for grants-api/agents now requires running pip from service directories if using existing `file:../../packages/shared` references.
  Evidence: `cd services/grants-api && ../../.venv/bin/pip install -e ".[dev]"` succeeded; root multi-`-e` pip command failed by resolving `/Users/priyansh/Documents/packages/shared`.
- Queue and storage dependencies are runtime-coupled to Redis and S3-compatible endpoints; local defaults assume infra services are available.
  Evidence: `services/grants-api/app/services/queue.py`, `services/grants-api/app/services/storage.py`, `.env.example` files.
- Binary document extraction is intentionally placeholder behavior for now.
  Evidence: `services/grants-api/app/services/extraction.py`
