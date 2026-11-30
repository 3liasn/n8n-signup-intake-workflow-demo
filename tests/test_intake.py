from __future__ import annotations

import csv
import json
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import intake

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "intake.py"


def test_valid_append_writes_header_once_and_two_rows(tmp_path: Path, capsys) -> None:
    csv_path = tmp_path / "nested" / "signups.csv"
    log_path = tmp_path / "nested" / "notifications.log"
    payload_file = tmp_path / "second.json"

    first_payload = json.dumps(
        {
            "name": "  Ada Lovelace  ",
            "email": "ada@example.com",
            "event": "Launch Webinar",
            "notes": "VIP guest",
        }
    )
    rc1 = intake.main(
        [
            "--json",
            first_payload,
            "--csv",
            str(csv_path),
            "--log",
            str(log_path),
        ]
    )
    out1 = json.loads(capsys.readouterr().out)
    assert rc1 == 0
    assert out1["ok"] is True
    assert out1["name"] == "Ada Lovelace"
    assert out1["email"] == "ada@example.com"

    payload_file.write_text(
        json.dumps({"name": "Grace Hopper", "email": "grace@navy.mil"}),
        encoding="utf-8",
    )
    rc2 = intake.main(
        [
            "--file",
            str(payload_file),
            "--csv",
            str(csv_path),
            "--log",
            str(log_path),
        ]
    )
    out2 = json.loads(capsys.readouterr().out)
    assert rc2 == 0
    assert out2["ok"] is True

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))

    assert len(rows) == 3
    assert rows[0] == ["received_at", "name", "email", "event", "notes"]
    assert rows[1][1:] == ["Ada Lovelace", "ada@example.com", "Launch Webinar", "VIP guest"]
    assert rows[2][1:] == ["Grace Hopper", "grace@navy.mil", "", ""]

    for row in rows[1:]:
        parsed_dt = datetime.fromisoformat(row[0])
        assert parsed_dt.tzinfo is not None


def test_invalid_email_exits_1_and_writes_no_files(tmp_path: Path) -> None:
    csv_path = tmp_path / "out" / "signups.csv"
    log_path = tmp_path / "out" / "notifications.log"
    db_path = tmp_path / "out" / "signups.db"

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--json",
            json.dumps({"name": "Ada", "email": "not-an-email"}),
            "--csv",
            str(csv_path),
            "--log",
            str(log_path),
            "--sqlite",
            str(db_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    body = json.loads(proc.stdout)
    assert body["ok"] is False
    assert isinstance(body["error"], str) and "email" in body["error"].lower()
    assert not csv_path.exists()
    assert not log_path.exists()
    assert not db_path.exists()


def test_missing_name_exits_1_and_writes_no_files(tmp_path: Path) -> None:
    csv_path = tmp_path / "out" / "signups.csv"
    log_path = tmp_path / "out" / "notifications.log"
    db_path = tmp_path / "out" / "signups.db"

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--csv",
            str(csv_path),
            "--log",
            str(log_path),
            "--sqlite",
            str(db_path),
        ],
        input=json.dumps({"name": "   ", "email": "ada@example.com"}),
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    body = json.loads(proc.stdout)
    assert body["ok"] is False
    assert isinstance(body["error"], str) and "name" in body["error"].lower()
    assert not csv_path.exists()
    assert not log_path.exists()
    assert not db_path.exists()


def test_dry_run_log_line(tmp_path: Path) -> None:
    csv_path = tmp_path / "signups.csv"
    log_path = tmp_path / "notifications.log"

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--csv",
            str(csv_path),
            "--log",
            str(log_path),
        ],
        input=json.dumps(
            {
                "name": "Linus Torvalds",
                "email": "linus@kernel.org",
                "event": "Kernel Summit",
            }
        ),
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("[DRY-RUN]")
    assert "Linus Torvalds" in lines[0]
    assert "linus@kernel.org" in lines[0]
    assert "Kernel Summit" in lines[0]


def test_optional_sqlite_insert(tmp_path: Path) -> None:
    csv_path = tmp_path / "signups.csv"
    log_path = tmp_path / "notifications.log"
    db_path = tmp_path / "db" / "signups.sqlite"

    rc = intake.main(
        [
            "--json",
            json.dumps(
                {
                    "name": "Margaret Hamilton",
                    "email": "margaret@apollo.org",
                    "event": "Moon Landing",
                    "notes": "Flight software",
                }
            ),
            "--csv",
            str(csv_path),
            "--log",
            str(log_path),
            "--sqlite",
            str(db_path),
        ]
    )
    assert rc == 0
    assert db_path.exists()

    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.execute(
            "SELECT received_at, name, email, event, notes FROM signups"
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    assert len(rows) == 1
    received_at, name, email, event, notes = rows[0]
    assert datetime.fromisoformat(received_at).tzinfo is not None
    assert (name, email, event, notes) == (
        "Margaret Hamilton",
        "margaret@apollo.org",
        "Moon Landing",
        "Flight software",
    )


def test_write_failure_returns_json_error(tmp_path: Path) -> None:
    csv_as_dir = tmp_path / "not-a-file"
    csv_as_dir.mkdir()
    log_path = tmp_path / "notifications.log"

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--json",
            json.dumps({"name": "Ada", "email": "ada@example.com"}),
            "--csv",
            str(csv_as_dir),
            "--log",
            str(log_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    body = json.loads(proc.stdout)
    assert body["ok"] is False
    assert isinstance(body["error"], str) and body["error"]
    assert not log_path.exists()
