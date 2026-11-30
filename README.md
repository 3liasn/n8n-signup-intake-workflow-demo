# Local n8n signup intake

A small, self-contained demo of a common “signup automation” job: a form posts JSON to an n8n webhook, n8n validates and stores the row, and a notification is written as a dry-run log line (a stand-in for Telegram or email — nothing is sent).

n8n orchestrates the flow. The actual validation and writes are a Python 3 standard-library helper (`intake.py`) so the business logic is easy to test without the editor.

![n8n workflow canvas: webhook → validate and store → success or error response](docs/workflow.png)

The screenshot is from a local n8n 2.49.8 editor with this workflow published. The editor binds to `127.0.0.1` only.

## What you get

- `workflows/signup-intake.json` — importable n8n workflow
- `intake.py` — validates `name` + `email` (optional `event`, `notes`), appends a CSV row, writes a `[DRY-RUN]` notification line, and optionally inserts into SQLite
- `scripts/start-n8n.sh` — starts n8n 2.49.8 on loopback with the settings this demo needs
- `scripts/handle-signup.sh` — same helper, for manual stdin tests without n8n
- Generated under `data/` (gitignored): `signups.csv`, `notifications.log`, `signups.db`

This is a local portfolio sample, not a production intake service. There is no live Telegram bot, no Google Sheets OAuth, and no public tunnel.

## Requirements

- Python 3.10+
- Node.js with `npx` (the start script pins `n8n@2.49.8`)
- The n8n process working directory should be this repo root (the start script does that for you)

n8n 2 disables the Execute Command node by default. The start script sets `NODES_EXCLUDE='[]'` so that node can run **on this local demo only**.

## How to run

```bash
./scripts/start-n8n.sh
```

Open [http://127.0.0.1:5678](http://127.0.0.1:5678) and create a local owner account the first time. n8n stores that account under `.n8n/` (gitignored). Do not commit it.

The script also exports `DEMO_C_ROOT` to this repo so the workflow can find `intake.py` and `data/` without hard-coded machine paths.

## Import and publish the workflow

1. In the n8n editor, open the menu and choose **Import from File**.
2. Select `workflows/signup-intake.json`.
3. Save the workflow, then **Publish** (n8n 2) so the production webhook is live.

The webhook path is `signup-demo`. With the default start script that is:

`POST http://127.0.0.1:5678/webhook/signup-demo`

### What the workflow does

1. **Signup Webhook** — accepts `POST` JSON (`responseMode: responseNode`).
2. **Validate and store** — Execute Command runs `intake.py` with the request body. The command always exits 0 so n8n can read stdout even when the helper rejects the payload.
3. **Intake succeeded?** — checks whether stdout contains `"ok": true`.
4. **Respond success** — HTTP 200 and the helper’s JSON.
5. **Respond error** — HTTP 400 and the helper’s JSON (`{"ok":false,"error":"..."}`).

## Test the webhook

Valid signup (creates one CSV row, one log line, one SQLite row):

```bash
curl -sS -w '\nHTTP %{http_code}\n' \
  -X POST http://127.0.0.1:5678/webhook/signup-demo \
  -H 'Content-Type: application/json' \
  -d '{"name":"Ada Lovelace","email":"ada@example.com","event":"Analytical Engine","notes":"first programmer"}'
```

Invalid email (HTTP 400, no new row):

```bash
curl -sS -w '\nHTTP %{http_code}\n' \
  -X POST http://127.0.0.1:5678/webhook/signup-demo \
  -H 'Content-Type: application/json' \
  -d '{"name":"No Email","email":"not-an-email"}'
```

You can also run the helper without n8n:

```bash
echo '{"name":"Ada Lovelace","email":"ada@example.com","event":"Analytical Engine"}' \
  | ./scripts/handle-signup.sh
```

## Sample output

A valid `POST` returns HTTP 200 and JSON like:

```json
{
  "ok": true,
  "received_at": "2026-11-30T04:53:57.199346+00:00",
  "name": "Ada Lovelace",
  "email": "ada@example.com",
  "event": "Analytical Engine",
  "notes": "first programmer"
}
```

An invalid `POST` returns HTTP 400 and does not append to the CSV, log, or database:

```json
{"ok":false,"error":"invalid or missing required field: email"}
```

`data/signups.csv`:

```csv
received_at,name,email,event,notes
2026-11-30T04:53:57.199346+00:00,Ada Lovelace,ada@example.com,Analytical Engine,first programmer
```

`data/notifications.log`:

```text
[DRY-RUN] Would notify signup for name=Ada Lovelace email=ada@example.com event=Analytical Engine
```

`received_at` is a timezone-aware UTC timestamp. To swap the dry-run log for a real notifier later (Telegram, email, a sheet API), keep `intake.py` as the validation step and replace only the notification side.

## Tests

```bash
python3 -m pytest
ruff check intake.py tests
```

The tests cover valid appends, rejected email/name (no files written), the dry-run log line, optional SQLite, and a write failure that still returns JSON on stdout.

## License

This demo is provided as-is for portfolio review.
