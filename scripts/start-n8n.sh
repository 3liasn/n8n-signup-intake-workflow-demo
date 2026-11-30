#!/usr/bin/env bash
# Start a local, loopback-only n8n for this demo. No tunnel, no public bind.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export DEMO_C_ROOT="$ROOT"
export N8N_USER_FOLDER="${N8N_USER_FOLDER:-$ROOT/.n8n}"
export N8N_PORT="${N8N_PORT:-5678}"
export N8N_HOST="${N8N_HOST:-127.0.0.1}"
export N8N_LISTEN_ADDRESS="${N8N_LISTEN_ADDRESS:-127.0.0.1}"
export N8N_PROTOCOL="${N8N_PROTOCOL:-http}"
export N8N_SECURE_COOKIE=false
export N8N_DIAGNOSTICS_ENABLED=false
export N8N_VERSION_NOTIFICATIONS_ENABLED=false
export N8N_PERSONALIZATION_ENABLED=false
export N8N_HIRING_BANNER_ENABLED=false
export N8N_TEMPLATES_ENABLED=false
export EXECUTIONS_DATA_PRUNE=true
export N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=true
# n8n 2 disables Execute Command by default; re-enable it for this local demo only.
export NODES_EXCLUDE='[]'
mkdir -p "$N8N_USER_FOLDER" "$ROOT/data"
cd "$ROOT"
echo "Starting n8n 2.49.8 on ${N8N_PROTOCOL}://${N8N_HOST}:${N8N_PORT} (user folder: $N8N_USER_FOLDER)"
exec npx --yes n8n@2.49.8 start
