"""Local signup intake handler for n8n Execute Command nodes."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

CSV_COLUMNS = ("received_at", "name", "email", "event", "notes")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Process a signup intake JSON payload.")
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument("--json", dest="json_str", help="JSON payload string.")
    source_group.add_argument("--file", dest="json_file", help="Path to a JSON payload file.")
    parser.add_argument(
        "--csv",
        default="data/signups.csv",
        help="Path to output CSV file (default: data/signups.csv).",
    )
    parser.add_argument(
        "--log",
        default="data/notifications.log",
        help="Path to dry-run notifications log file (default: data/notifications.log).",
    )
    parser.add_argument(
        "--sqlite",
        default=None,
        help="Optional path to SQLite database file.",
    )
    return parser


def _load_payload(args: argparse.Namespace) -> dict[str, object]:
    if args.json_str is not None:
        raw = args.json_str
    elif args.json_file is not None:
        raw = Path(args.json_file).read_text(encoding="utf-8")
    else:
        raw = sys.stdin.read()

    if not raw or not raw.strip():
        raise ValueError("empty JSON input")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc.msg}") from exc

    if not isinstance(data, dict):
        raise TypeError("JSON payload must be an object")

    return data


def _validate_payload(data: dict[str, object]) -> dict[str, str]:
    raw_name = data.get("name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise ValueError("missing or empty required field: name")
    name = raw_name.strip()

    raw_email = data.get("email")
    if not isinstance(raw_email, str) or not EMAIL_PATTERN.match(raw_email.strip()):
        raise ValueError("invalid or missing required field: email")
    email = raw_email.strip()

    raw_event = data.get("event")
    if raw_event is None:
        event = ""
    elif isinstance(raw_event, str):
        event = raw_event.strip()
    else:
        event = str(raw_event).strip()

    raw_notes = data.get("notes")
    if raw_notes is None:
        notes = ""
    elif isinstance(raw_notes, str):
        notes = raw_notes.strip()
    else:
        notes = str(raw_notes).strip()

    return {
        "name": name,
        "email": email,
        "event": event,
        "notes": notes,
    }


def _append_csv(csv_path: Path, row: dict[str, str]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if write_header:
            writer.writerow(CSV_COLUMNS)
        writer.writerow([row[col] for col in CSV_COLUMNS])


def _append_log(log_path: Path, row: dict[str, str]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    clean_name = " ".join(row["name"].splitlines())
    clean_email = " ".join(row["email"].splitlines())
    clean_event = " ".join(row["event"].splitlines())
    line = (
        f"[DRY-RUN] Would notify signup for name={clean_name} "
        f"email={clean_email} event={clean_event}\n"
    )
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(line)


def _insert_sqlite(db_path: Path, row: dict[str, str]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS signups (
                    received_at TEXT,
                    name TEXT,
                    email TEXT,
                    event TEXT,
                    notes TEXT
                )
                """
            )
            conn.execute(
                """
                INSERT INTO signups (received_at, name, email, event, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                tuple(row[col] for col in CSV_COLUMNS),
            )
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        payload = _load_payload(args)
        cleaned = _validate_payload(payload)
    except (OSError, TypeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1

    received_at = datetime.now(timezone.utc).isoformat()  # noqa: UP017
    row = {
        "received_at": received_at,
        "name": cleaned["name"],
        "email": cleaned["email"],
        "event": cleaned["event"],
        "notes": cleaned["notes"],
    }

    try:
        _append_csv(Path(args.csv), row)
        _append_log(Path(args.log), row)
        if args.sqlite:
            _insert_sqlite(Path(args.sqlite), row)
    except (OSError, sqlite3.Error) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1

    print(json.dumps({"ok": True, **row}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
