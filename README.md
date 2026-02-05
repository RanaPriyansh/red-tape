# Project Red Tape (Sovereign Treasury)

AI-driven grant automation platform for Canadian SMEs. The repo is a monorepo with separate services for the grant engine and the existing hold-for-you voice agent.

## Services

- `apps/web` — SvelteKit dashboard
- `services/grants-api` — FastAPI backend for intake, grants, matching, and workflows
- `services/agents` — Worker processes for research, matching, writing, and audit
- `services/voice-agent` — Original Twilio/Gemini hold agent (kept separate)
- `packages/shared` — Shared schemas and utilities
- `infra` — Local dev infrastructure (Postgres, Redis, MinIO)

## Quick Start (Local Dev)

```bash
# Start local infra
cd infra
# docker compose up -d

# API
cd ../services/grants-api
pip install -e ".[dev]"
PYTHONPATH=. python -m uvicorn app.main:app --reload --port 8001

# Agents
cd ../agents
pip install -e ".[dev]"
python -m redtape_agents.worker

# Web
cd ../../apps/web
npm install
npm run dev
```

Set `apps/web/.env` if you need a custom API base URL.

## MVP Flow

See `docs/mvp-flow.md` for the end-to-end MVP API flow.
Sample files:
- `docs/sample-grants.json`
- `docs/sample-template.json`

## Voice Agent

The original voice agent lives under `services/voice-agent` and can be run independently.
