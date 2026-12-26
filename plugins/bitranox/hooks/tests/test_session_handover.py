"""Which handover file a session writes: `handover-<session name>.md`, or its id when unnamed.

Several sessions share one directory, so a fixed name lets each overwrite the other's file.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import checkpoint_names
import session_handover

HOOKS_DIR = Path(__file__).resolve().parent.parent
SID = "0a1b2c3d-1111-2222-3333-444455556666"
OTHER = "99999999-1111-2222-3333-444455556666"
DEAD_PID = 2 ** 22 + 1          # above Linux's largest pid_max, so no process holds it


def _record(directory, stem, **fields):
    directory.mkdir(parents=True, exist_ok=True)
    record = {"sessionId": SID, "pid": os.getpid(), "name": "alpha", "nameSource": "user", **fields}
    (directory / f"{stem}.json").write_text(json.dumps(record), encoding="utf-8")


@pytest.mark.parametrize(("name", "expected"), [
    ("skill-develop", "handover-skill-develop.md"),
    ("api_ebay", "handover-api_ebay.md"),
    ("My Session", "handover-My-Session.md"),
    ("a  /  b", "handover-a-b.md"),
    ("../../etc/passwd", "handover-etc-passwd.md"),
    ("x.prev", "handover-x-prev.md"),
    ("--x--", "handover-x.md"),
    ("Pr\u00fcfung", "handover-Pr-fung.md"),
    ("a\nb", "handover-a-b.md"),
    # nothing usable is left, so the id names the file
    ("", "handover-0a1b2c3d.md"), ("...", "handover-0a1b2c3d.md"),
    ("\u65e5\u672c", "handover-0a1b2c3d.md"), (None, "handover-0a1b2c3d.md"),
])
def test_the_file_name_from_a_session_name(name, expected):
    made = checkpoint_names.handover_name(name, SID)
    assert made == expected
    assert checkpoint_names.is_checkpoint_name(made)


def test_a_long_name_is_cut_and_keeps_no_trailing_dash():
    made = checkpoint_names.handover_name("a" * 59 + "-" + "b" * 200, SID)
    assert made == "handover-" + "a" * 59 + ".md"


def test_without_a_name_and_an_id_the_old_name_is_all_there_is():
    assert checkpoint_names.handover_name("", "") == "handover.md"


def test_the_backup_name_is_no_checkpoint():
    backup = checkpoint_names.backup_name("handover-alpha.md")
    assert backup == "handover-alpha.prev.md"
    assert not checkpoint_names.is_checkpoint_name(backup)


def test_a_name_the_user_gave_is_used(tmp_path):
    _record(tmp_path, "1")
    assert session_handover.file_name(SID, tmp_path) == "handover-alpha.md"


@pytest.mark.parametrize("source", ["auto", "derived", None])
def test_a_name_the_user_did_not_give_is_not_used(tmp_path, source):
    """An automatic title changes during the session and carries the text of the task."""
    _record(tmp_path, "1", nameSource=source)
    assert session_handover.file_name(SID, tmp_path) == "handover-0a1b2c3d.md"


def test_another_sessions_record_is_not_read_as_ours(tmp_path):
    _record(tmp_path, "1", sessionId=OTHER, name="beta")
    assert session_handover.file_name(SID, tmp_path) == "handover-0a1b2c3d.md"


def test_a_missing_registry_and_broken_records_fall_back_to_the_id(tmp_path):
    assert session_handover.file_name(SID, tmp_path / "none") == "handover-0a1b2c3d.md"
    (tmp_path / "1.json").write_text("{", encoding="utf-8")
    (tmp_path / "2.json").write_text("[]", encoding="utf-8")
    _record(tmp_path, "3", name=7)
    assert session_handover.file_name(SID, tmp_path) == "handover-0a1b2c3d.md"


def test_of_two_records_the_live_one_counts_before_the_newer(tmp_path):
    _record(tmp_path, "1", name="live", updatedAt=1)
    _record(tmp_path, "2", name="dead", updatedAt=9, pid=DEAD_PID)
    assert session_handover.file_name(SID, tmp_path) == "handover-live.md"


def test_of_two_live_records_the_newer_counts(tmp_path):
    _record(tmp_path, "1", name="older", updatedAt=1)
    _record(tmp_path, "2", name="newer", updatedAt=9)
    assert session_handover.file_name(SID, tmp_path) == "handover-newer.md"


def test_a_live_namesake_makes_the_name_carry_the_id(tmp_path):
    """Two live sessions with one name would overwrite each other again."""
    _record(tmp_path, "1")
    _record(tmp_path, "2", sessionId=OTHER, name="alpha")
    assert session_handover.file_name(SID, tmp_path) == "handover-alpha-0a1b2c3d.md"
    assert session_handover.file_name(OTHER, tmp_path) == "handover-alpha-99999999.md"


def test_a_dead_namesake_does_not(tmp_path):
    _record(tmp_path, "1")
    _record(tmp_path, "2", sessionId=OTHER, name="alpha", pid=DEAD_PID)
    assert session_handover.file_name(SID, tmp_path) == "handover-alpha.md"


def test_own_names_cover_a_rename(tmp_path):
    """A checkpoint written before a /rename is still this session's."""
    _record(tmp_path, "1", name="new", formerNames=[
        {"name": "old", "sessionId": SID}, {"name": "foreign", "sessionId": OTHER}, "junk"])
    own = session_handover.own_names(SID, tmp_path)
    assert {"handover-new.md", "handover-old.md", "handover-0a1b2c3d.md"} <= own
    assert "handover-foreign.md" not in own


def _run(tmp_path, *args, sid=SID):
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(tmp_path), "CLAUDE_CODE_SESSION_ID": sid}
    return subprocess.run([sys.executable, str(HOOKS_DIR / "session_handover.py"), *args],
                          env=env, cwd=tmp_path, capture_output=True, encoding="utf-8", check=False)


def test_the_command_prints_the_file_name(tmp_path):
    _record(tmp_path / "sessions", "1")
    done = _run(tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, "handover-alpha.md\n", "")


def test_the_command_without_a_session_id_refuses(tmp_path):
    done = _run(tmp_path, sid="")
    assert done.returncode == 2
    assert done.stdout == ""
    assert "CLAUDE_CODE_SESSION_ID" in done.stderr


def test_the_command_refuses_an_argument_it_does_not_know(tmp_path):
    assert _run(tmp_path, "--nonsense").returncode == 2
