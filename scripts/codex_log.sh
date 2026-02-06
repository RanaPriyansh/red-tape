#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORKLOG_PATH="$ROOT_DIR/docs/codex/WORKLOG.md"

usage() {
  cat <<'USAGE'
Usage:
  scripts/codex_log.sh "Title" \
    --did "what was done" \
    --commands "command list" \
    --outputs "key outputs" \
    --files "files touched" \
    --decisions "why" \
    --risks "risks or assumptions" \
    --next "next action"

Notes:
- All flags are optional except title.
- Missing values default to "Unknown / needs verification".
USAGE
}

if [[ ! -f "$WORKLOG_PATH" ]]; then
  echo "Missing worklog file: $WORKLOG_PATH" >&2
  exit 1
fi

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

title="$1"
shift

did="Unknown / needs verification"
commands="Unknown / needs verification"
outputs="Unknown / needs verification"
files="Unknown / needs verification"
decisions="Unknown / needs verification"
risks="Unknown / needs verification"
next_step="Unknown / needs verification"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --did)
      did="$2"
      shift 2
      ;;
    --commands)
      commands="$2"
      shift 2
      ;;
    --outputs)
      outputs="$2"
      shift 2
      ;;
    --files)
      files="$2"
      shift 2
      ;;
    --decisions)
      decisions="$2"
      shift 2
      ;;
    --risks)
      risks="$2"
      shift 2
      ;;
    --next)
      next_step="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

branch="$(git -C "$ROOT_DIR" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "Unknown / needs verification")"
commit="$(git -C "$ROOT_DIR" rev-parse --short HEAD 2>/dev/null || echo "no-commit")"
timestamp="$(date '+%Y-%m-%d %H:%M')"

cat >> "$WORKLOG_PATH" <<EOF_ENTRY

$timestamp (local) — $title
Did:
- $did
Evidence:
Commands: $commands
Key outputs: $outputs
Files touched: $files
Git: $branch, $commit
Decisions:
- $decisions
Risks / Assumptions:
- $risks
Next:
- $next_step
EOF_ENTRY

echo "Appended worklog entry to $WORKLOG_PATH"
