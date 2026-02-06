# PLAYBOOK

Last updated: 2026-02-06 (local)

## Session Checklist (Plan -> Do -> Verify -> Document -> Improve)
1. Plan
- Read `README.md` + service docs + env examples.
- Capture baseline: `git status`, key file map, available tests/checks.
- Update `docs/codex/STATUS.md` before major edits.

2. Do
- Implement smallest reversible chunk for highest-priority P0/P1 item.
- Prefer direct, testable fixes over broad refactors.

3. Verify
- Run the best available checks for touched services.
- If checks are missing, add minimal tests for changed logic.
- Record exact commands and key outputs in `WORKLOG.md`.

4. Document
- Append worklog entry after each meaningful action chunk.
- Update `STATUS.md` + `IMPROVEMENTS.md` to reflect progress and remaining risk.
- Update `NOTES.md` when run/test instructions or gotchas change.

5. Improve
- Record process optimizations and bottlenecks in this playbook.
- Add/adjust helper scripts to remove repeated manual steps.

## Battallion Workstream Template
Use these scopes for broad tasks:
- Scout: map files/modules and identify touch points.
- Historian: backfill worklog from git/doc evidence.
- QA: run checks, isolate failures, define minimal regression tests.
- Builder: implement prioritized P0/P1 fixes.
- Researcher: only when blocked by unknown external behavior/spec.

## Quality Gates
- Must pass relevant tests/checks for touched code.
- Must update `docs/codex/WORKLOG.md` and `docs/codex/STATUS.md`.
- Must keep changes reversible and scoped.

## Speed Improvements Identified
- Added `scripts/codex_log.sh` to reduce manual worklog formatting overhead.
- Added grants-api unit tests so key correctness fixes can be validated without full infra spin-up.
- Added Hatch metadata settings allowing direct references for service-local editable installs.

## Session Retro Notes
- What worked:
  - Tight fix scope plus immediate regression tests kept risk low.
  - Service-local installs (`cd service && pip install -e ".[dev]"`) were reliable after metadata fix.
- What slowed work:
  - Shell quoting mistake during manual worklog append.
  - Root-level multi-service pip command is still cwd-sensitive for local path references.
- Next automation target:
  - Add a root setup script that installs shared package and services in a deterministic order.
