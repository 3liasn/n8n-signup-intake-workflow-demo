#!/usr/bin/env python3
"""Local signup intake helper for n8n Execute Command node."""

import argparse
import contextlib
import csv
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def fail(error_msg: str) -> int:
    """Print error JSON to stdout and return exit code 1."""
    sys.stdout.write(json.dumps({"ok": False, "error": error_msg}) + "\n")
    return 1


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Local signup intake helper for n8n Execute Command node"
    )
    parser.add_argument(
        "--csv",
        default="data/signups.csv",
        help="Path to CSV file (default: data/signups.csv)",
    )
    parser.add_argument(
        "--log",
        default="data/notifications.log",
        help="Path to notification log (default: data/notifications.log)",
    )
    parser.add_argument(
        "--sqlite",
        default=None,
        help="Optional SQLite database path",
    )
    parser.add_argument(
        "--json",
        dest="json_str",
        default=None,
        help="Input JSON payload string",
    )
    parser.add_argument(
        "--file",
        dest="file_path",
        default=None,
        help="Input JSON file path",
    )
    return parser


def load_payload(args: argparse.Namespace) -> tuple[dict | None, str | None]:
    """Load JSON payload from string, file, or stdin."""
    raw_text = None
    try:
        if args.json_str is not None:
            raw_text = args.json_str
        elif args.file_path is not None:
            raw_text = Path(args.file_path).read_text(encoding="utf-8")
        else:
            raw_text = sys.stdin.read()

        if not raw_text or not raw_text.strip():
            return None, "Empty input payload"

        data = json.loads(raw_text)
        if not isinstance(data, dict):
            return None, "Payload must be a JSON object"
        return data, None
    except json.JSONDecodeError as err:
        return None, f"Invalid JSON syntax: {err}"
    except OSError as err:
        return None, f"Failed to read input: {err}"


def main(argv: list[str] | None = None) -> int:
    """Entry point for intake helper."""
    parser = build_parser()
    args = parser.parse_args(argv)

    payload, err = load_payload(args)
    if err is not None or payload is None:
        return fail(err or "Invalid payload")

    name_val = payload.get("name")
    if not isinstance(name_val, str) or not name_val.strip():
        return fail("missing or empty required field: name")
    name = name_val.strip()

    email_val = payload.get("email")
    if not isinstance(email_val, str) or not EMAIL_REGEX.match(email_val.strip()):
        return fail("invalid or missing required field: email")
    email = email_val.strip()

    event_val = payload.get("event")
    event = str(event_val).strip() if event_val is not None else ""

    notes_val = payload.get("notes")
    notes = str(notes_val).strip() if notes_val is not None else ""

    received_at = datetime.now(timezone.utc).isoformat()  # noqa: UP017

    # 1. Append CSV
    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["received_at", "name", "email", "event", "notes"])
        writer.writerow([received_at, name, email, event, notes])

    # 2. Append Dry-Run Log
    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    safe_name = name.replace("\r", " ").replace("\n", " ")
    safe_email = email.replace("\r", " ").replace("\n", " ")
    safe_event = event.replace("\r", " ").replace("\n", " ")
    event_label = safe_event if safe_event else "none"
    log_line = (
        f"[DRY-RUN] Notification for {safe_name} <{safe_email}> "
        f"(event={event_label}) at {received_at}\n"
    )
    with log_path.open("a", encoding="utf-8") as f:
        f.write(log_line)

    # 3. Optional SQLite Insert
    if args.sqlite:
        db_path = Path(args.sqlite)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS signups ("
                "received_at TEXT, name TEXT, email TEXT, event TEXT, notes TEXT)"
            )
            conn.execute(
                "INSERT INTO signups (received_at, name, email, event, notes) "
                "VALUES (?, ?, ?, ?, ?)",
                (received_at, name, email, event, notes),
            )

    result = {
        "ok": True,
        "received_at": received_at,
        "name": name,
        "email": email,
        "event": event,
        "notes": notes,
    }
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
