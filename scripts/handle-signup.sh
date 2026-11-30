#!/usr/bin/env bash
# Read one JSON object from stdin and hand it to intake.py (CSV + dry-run log + SQLite).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec python3 "$ROOT/intake.py" \
  --csv "$ROOT/data/signups.csv" \
  --log "$ROOT/data/notifications.log" \
  --sqlite "$ROOT/data/signups.db"
