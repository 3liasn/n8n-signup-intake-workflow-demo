"""Tests for intake.py local signup intake helper."""

import csv
import json
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import intake


def test_valid_append_twice_writes_header_once_and_two_rows(tmp_path: Path) -> None:
    """Verify that multiple valid calls append rows and write the CSV header only once."""
    csv_file = tmp_path / "data" / "signups.csv"
    log_file = tmp_path / "data" / "notifications.log"

    payload1 = {
        "name": "Ada Lovelace",
        "email": "ada@example.com",
        "event": "keynote",
        "notes": "First computer programmer",
    }
    payload2 = {
        "name": "Grace Hopper",
        "email": "grace@navy.mil",
    }

    # Call 1 via --json
    rc1 = intake.main(
        [
            "--csv",
            str(csv_file),
            "--log",
            str(log_file),
            "--json",
            json.dumps(payload1),
        ]
    )
    assert rc1 == 0

    # Call 2 via --file
    input_file = tmp_path / "input2.json"
    input_file.write_text(json.dumps(payload2), encoding="utf-8")
    rc2 = intake.main(
        [
            "--csv",
            str(csv_file),
            "--log",
            str(log_file),
            "--file",
            str(input_file),
        ]
    )
    assert rc2 == 0

    assert csv_file.exists()
    with csv_file.open("r", encoding="utf-8", newline="") as f:
        reader = list(csv.reader(f))

    assert len(reader) == 3
    header = reader[0]
    row1 = reader[1]
    row2 = reader[2]

    assert header == ["received_at", "name", "email", "event", "notes"]

    # Verify row 1
    assert row1[1] == "Ada Lovelace"
    assert row1[2] == "ada@example.com"
    assert row1[3] == "keynote"
    assert row1[4] == "First computer programmer"
    ts1 = datetime.fromisoformat(row1[0])
    assert ts1.tzinfo is not None

    # Verify row 2 (with optional defaults)
    assert row2[1] == "Grace Hopper"
    assert row2[2] == "grace@navy.mil"
    assert row2[3] == ""
    assert row2[4] == ""
    ts2 = datetime.fromisoformat(row2[0])
    assert ts2.tzinfo is not None


def test_invalid_email_fails_without_writing_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify that an invalid email fails with rc 1 and creates no output files."""
    csv_file = tmp_path / "signups.csv"
    log_file = tmp_path / "notifications.log"
    db_file = tmp_path / "signups.db"

    payload = {
        "name": "Alan Turing",
        "email": "invalid-email-address",
    }

    rc = intake.main(
        [
            "--csv",
            str(csv_file),
            "--log",
            str(log_file),
            "--sqlite",
            str(db_file),
            "--json",
            json.dumps(payload),
        ]
    )
    assert rc == 1

    captured = capsys.readouterr()
    res = json.loads(captured.out)
    assert res["ok"] is False
    assert "email" in res["error"]

    assert not csv_file.exists()
    assert not log_file.exists()
    assert not db_file.exists()


def test_missing_or_blank_name_fails_without_writing_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify missing or whitespace-only name fails with rc 1 and writes no files."""
    csv_file = tmp_path / "signups.csv"
    log_file = tmp_path / "notifications.log"

    for payload in [{"email": "user@example.com"}, {"name": "   ", "email": "user@example.com"}]:
        rc = intake.main(
            [
                "--csv",
                str(csv_file),
                "--log",
                str(log_file),
                "--json",
                json.dumps(payload),
            ]
        )
        assert rc == 1

        captured = capsys.readouterr()
        res = json.loads(captured.out)
        assert res["ok"] is False
        assert "name" in res["error"]

    assert not csv_file.exists()
    assert not log_file.exists()


def test_dry_run_log_line_format(tmp_path: Path) -> None:
    """Verify [DRY-RUN] line format in log file."""
    csv_file = tmp_path / "signups.csv"
    log_file = tmp_path / "notifications.log"

    payload = {
        "name": "Katherine Johnson",
        "email": "katherine@nasa.gov",
        "event": "orbital-launch",
    }

    rc = intake.main(
        [
            "--csv",
            str(csv_file),
            "--log",
            str(log_file),
            "--json",
            json.dumps(payload),
        ]
    )
    assert rc == 0

    assert log_file.exists()
    log_content = log_file.read_text(encoding="utf-8")
    lines = [line for line in log_content.splitlines() if line.strip()]
    assert len(lines) == 1

    log_entry = lines[0]
    assert log_entry.startswith("[DRY-RUN]")
    assert "Katherine Johnson" in log_entry
    assert "<katherine@nasa.gov>" in log_entry
    assert "event=orbital-launch" in log_entry


def test_optional_sqlite_insert(tmp_path: Path) -> None:
    """Verify optional SQLite insertion creates table and stores matching row."""
    csv_file = tmp_path / "signups.csv"
    log_file = tmp_path / "notifications.log"
    db_file = tmp_path / "nested" / "dir" / "signups.db"

    payload = {
        "name": "Margaret Hamilton",
        "email": "margaret@mit.edu",
        "event": "apollo-11",
        "notes": "Apollo flight software lead",
    }

    rc = intake.main(
        [
            "--csv",
            str(csv_file),
            "--log",
            str(log_file),
            "--sqlite",
            str(db_file),
            "--json",
            json.dumps(payload),
        ]
    )
    assert rc == 0
    assert db_file.exists()

    with sqlite3.connect(db_file) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(signups)")
        columns = [row[1] for row in cursor.fetchall()]
        assert columns == ["received_at", "name", "email", "event", "notes"]

        cursor.execute("SELECT received_at, name, email, event, notes FROM signups")
        rows = cursor.fetchall()
        assert len(rows) == 1
        rec_at, name, email, event, notes = rows[0]
        assert name == "Margaret Hamilton"
        assert email == "margaret@mit.edu"
        assert event == "apollo-11"
        assert notes == "Apollo flight software lead"
        ts = datetime.fromisoformat(rec_at)
        assert ts.tzinfo is not None


def test_subprocess_stdin_invocation(tmp_path: Path) -> None:
    """Verify subprocess invocation with stdin, mimicking n8n Execute Command node."""
    csv_file = tmp_path / "signups.csv"
    log_file = tmp_path / "notifications.log"
    script_path = Path(__file__).resolve().parent.parent / "intake.py"

    payload = {
        "name": "Barbara Liskov",
        "email": "barbara@mit.edu",
        "event": "turing-award",
        "notes": "Liskov substitution principle",
    }

    proc = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--csv",
            str(csv_file),
            "--log",
            str(log_file),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    res = json.loads(proc.stdout)
    assert res["ok"] is True
    assert res["name"] == "Barbara Liskov"
    assert res["email"] == "barbara@mit.edu"
    assert res["event"] == "turing-award"
    assert res["notes"] == "Liskov substitution principle"

    assert csv_file.exists()
    assert log_file.exists()
