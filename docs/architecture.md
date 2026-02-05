# Architecture Overview

## Core Flow
1. Ingest documents and structured intake data
2. Extract a normalized business profile with evidence links
3. Maintain a structured grant catalog and eligibility rules
4. Match businesses to grants and score eligibility
5. Draft application fields and narratives
6. Audit claims against evidence
7. Submit automatically when possible or export an application package

## Services
- `services/grants-api`
  - Stores businesses, documents, grants, eligibility rules, and applications
  - Orchestrates workflows by enqueueing tasks to the agent workers
  - Handles lightweight document extraction for text/CSV in V1
  - Hosts application templates and audit reports

- `services/agents`
  - Research agent: grant ingestion + normalization
  - Matching agent: eligibility scoring
  - Writing agent: application drafting
  - Audit agent: evidence validation

- `apps/web`
  - User dashboard for uploads, matches, drafts, and status

- `packages/shared`
  - Shared Pydantic schemas for cross-service consistency
