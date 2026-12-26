#!/usr/bin/env python3
"""Which handover file does this session write? `handover-<session name>.md`.

Usage: session_handover.py        prints the bare file name; exit 0, or 2 when it cannot tell

The context-watcher hook puts the name into its save request, and the meta-context-watcher skill
runs this command for a handover the user asks for, where no hook text names the file. The session
id comes from the hook event or, on the command line, from CLAUDE_CODE_SESSION_ID.

Where the name comes from: Claude Code registers each running session as
`<config dir>/sessions/<pid>.json`, and a `/rename` writes `name` there with `nameSource: user`.

Decisions:
- Only a name with `nameSource: user` is used. Why: the other sources, `auto` and `derived`
  (measured 2026-12-26 over 25 records), are titles made from the task's text. They change while
  the session runs, so the file would change its name, and they would publish what the task is.
- Two live sessions with the same name both add their id. Why: the name alone would bring back the
  overwriting the per-session file exists to prevent.
- A registry that cannot be read is no error: the id names the file.
- Old files are never deleted here. Why: another session's record is not this one's to judge.

Pure standard library, ASCII only.
"""

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path

import checkpoint_names
import claude_paths
import process_liveness

__all__ = ["file_name", "main", "own_names", "registry_dir"]

_SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
_USER_GIVEN = "user"


def registry_dir() -> Path:
    """Claude Code's directory of running sessions."""
    return claude_paths.config_dir() / "sessions"


def file_name(session_id: str, sessions_dir: Path) -> str:
    """The bare name of the handover file session `session_id` writes. IMPURE (reads)."""
    records = _records(sessions_dir)
    name = _name_of(_current(records, session_id))
    return checkpoint_names.handover_name(name, session_id,
                                          with_id=_has_live_namesake(records, session_id, name))


def own_names(session_id: str, sessions_dir: Path) -> frozenset[str]:
    """Every handover name session `session_id` can have been told to write. IMPURE (reads).

    A `/rename`, or a namesake that started or ended, changes the answer of `file_name` between the
    write and the compaction, so a reader asks this instead.
    """
    record = _current(_records(sessions_dir), session_id)
    former = record.get("formerNames")
    names: list[object] = [_name_of(record)]
    for entry in former if isinstance(former, list) else []:
        if isinstance(entry, dict) and entry.get("sessionId") == session_id:
            names.append(entry.get("name"))
    made = {checkpoint_names.handover_name(name, session_id, with_id=with_id)
            for name in names for with_id in (False, True)}
    return frozenset(made | {checkpoint_names.handover_name("", session_id)})


def _records(sessions_dir: Path) -> list[Mapping[str, object]]:
    records: list[Mapping[str, object]] = []
    try:
        paths = sorted(p for p in sessions_dir.iterdir() if p.suffix == ".json")
    except OSError:
        return records
    for path in paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(payload, dict):
            records.append(payload)
    return records


def _current(records: list[Mapping[str, object]], session_id: str) -> Mapping[str, object]:
    """This session's record; a killed process can leave an older one beside the live one."""
    mine = [r for r in records if r.get("sessionId") == session_id]
    return max(mine, key=lambda r: (_is_live(r), _updated_at(r)), default={})


def _name_of(record: Mapping[str, object]) -> str:
    name = record.get("name")
    return name if isinstance(name, str) and record.get("nameSource") == _USER_GIVEN else ""


def _has_live_namesake(records: list[Mapping[str, object]], session_id: str, name: str) -> bool:
    part = checkpoint_names.session_part(name)
    # Case-insensitive, since two names differing only in case are one file on Windows and macOS.
    return bool(part) and any(
        r.get("sessionId") != session_id and _is_live(r)
        and checkpoint_names.session_part(_name_of(r)).lower() == part.lower() for r in records)


def _is_live(record: Mapping[str, object]) -> bool:
    pid, start = record.get("pid"), record.get("procStart")
    return isinstance(pid, int) and process_liveness.is_live(
        pid, str(start) if start is not None else None)


def _updated_at(record: Mapping[str, object]) -> float:
    value = record.get("updatedAt")
    return float(value) if isinstance(value, (int, float)) else 0.0


def main(argv: list[str]) -> int:
    """Print this session's handover file name."""
    if argv:
        print("usage: session_handover.py   (no arguments; prints this session's handover file "
              "name)", file=sys.stderr)
        return 0 if argv in (["-h"], ["--help"]) else 2
    session_id = os.environ.get(_SESSION_ENV, "").strip()
    if not session_id:
        print(f"{_SESSION_ENV} is not set, so the session is unknown: choose "
              "handover-<session name>.md yourself", file=sys.stderr)
        return 2
    print(file_name(session_id, registry_dir()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
