# ROADMAP

Last updated: 2026-02-06 (local)

## M0 — Local Developer Flow Is Reliable
Acceptance criteria:
- Editable install works for each Python service from a clean virtualenv.
- Documented run steps are consistent with actual commands.
- At least one smoke check can run without external secrets.
Status: In progress

## M1 — Core Grants Flow Works End-to-End
Acceptance criteria:
- Business -> document upload -> profile refresh -> grant import -> matching -> application -> draft -> audit -> package flow executes on local infra.
- Critical edge-case errors return clean 4xx/5xx responses rather than unhandled tracebacks.
Status: In progress

## M2 — Reliability, Retries, Observability
Acceptance criteria:
- Queue/storage/API interactions have explicit retry/timeout/error policies.
- Health/status endpoints surface dependency readiness (DB/Redis/storage where appropriate).
- Structured logs include request or workflow correlation IDs.
Status: Planned

## M3 — Polish, Coverage, and Delivery Readiness
Acceptance criteria:
- Grants API/agents/web have baseline automated tests.
- CONTRIBUTING and codex process docs are enforced and current.
- CI checks run lint/typecheck/tests on each PR.
Status: Planned
