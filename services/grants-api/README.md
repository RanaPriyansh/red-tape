# Grants API

Backend API for the grant automation platform. Handles:
- Business intake and document uploads
- Grant catalog and eligibility rules
- Matching and application workflows
- Task orchestration for agent workers

## Local Dev

```bash
# From repo root
cd services/grants-api

# Install dependencies
pip install -e ".[dev]"

# Initialize database (choose one)
PYTHONPATH=. python -m app.db.init_db
# or with Alembic
alembic upgrade head

# Run API
PYTHONPATH=. python -m uvicorn app.main:app --reload --port 8001
```

## Environment

Copy `.env.example` to `.env` and set values.
