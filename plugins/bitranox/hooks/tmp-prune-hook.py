"""SessionStart + Stop hook: start a detached temp-dir prune at most once an hour, machine-wide.

The pruning itself, and what it counts as dead, is `tmp_prune.py`. This hook only decides whether
one should start now: on SessionStart, and on every Stop so a session that runs for days still
triggers it. One timestamp file shared by every session on the machine throttles it, so ten open
sessions still prune once an hour, not ten times.

The `tmp_prune` config knob (`bitranox:meta-memory-settings`) chooses the mode: `on` deletes, `dry-run` only logs
what would go, `off` starts nothing. Each run appends one JSON line to
`~/.claude/self-improve-audit/tmp-prune.log.jsonl`.

It prints nothing: SessionStart stdout would be injected into the session's context. Every failure
exits 0, because a cleanup chore must never wedge a turn.
"""

import enum
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lazy_load import lazy_module
import tmp_prune  # noqa: E402 - needs the sys.path line above

if TYPE_CHECKING:
    import subprocess
else:
    subprocess = lazy_module("subprocess")

WORKER = Path(__file__).resolve().with_name("tmp_prune.py")


class Mode(enum.StrEnum):
    """The `tmp_prune` knob. The values are the strings the config file holds."""
    ON = "on"
    DRY_RUN = "dry-run"
    OFF = "off"


DEFAULT_MODE = Mode.ON  # DEFAULT_CONFIG["tmp_prune"] in self_improve_signals
# What a value outside the vocabulary runs as: the mode that deletes nothing. The documented
# default would turn a typo meant as dry-run ("dry_run") into deletion.
UNKNOWN_MODE = Mode.OFF


def parse_mode(raw: object) -> Mode:
    """`raw` as a Mode. A value outside the vocabulary (a hand-edited "On" or "dry_run") is named
    on stderr and runs as OFF: it used to stop pruning with no word to anyone, and a hook must
    never refuse a turn over a knob."""
    try:
        return Mode(raw)
    except ValueError:
        print(
            "tmp-prune-hook: unknown tmp_prune mode %r (expected one of %s); pruning is off"
            % (raw, ", ".join(m.value for m in Mode)),
            file=sys.stderr,
        )
        return UNKNOWN_MODE


def worker_argv(*, mode: Mode, state_dir: Path, session_id: str | None) -> list[str]:
    argv = [sys.executable, str(WORKER), "--release-slot", "--state-dir", str(state_dir)]
    if mode == Mode.ON:
        argv.append("--apply")
    if session_id:
        argv += ["--keep-session", session_id]
    return argv


def spawn_detached(argv: list[str]) -> None:
    """Start the worker so it outlives this hook and is never part of the session's process group."""
    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(argv, **kwargs)  # type: ignore[call-overload]  # noqa: S603 - our own interpreter and script


def _session_id(payload: str) -> str | None:
    try:
        event = json.loads(payload)
    except ValueError:
        return None
    sid = event.get("session_id") if isinstance(event, dict) else None
    return sid if isinstance(sid, str) and sid else None


def run(
    payload: str,
    *,
    mode: Mode | str,
    state_dir: Path,
    now: float,
    spawn: Callable[[list[str]], None] = spawn_detached,
) -> None:
    """Start one prune when the mode allows it and the machine-wide slot is free."""
    mode = parse_mode(mode)
    if mode == Mode.OFF:
        return
    if not tmp_prune.claim_slot(state_dir, now=now):
        return
    try:
        spawn(worker_argv(mode=mode, state_dir=state_dir, session_id=_session_id(payload)))
    except OSError:
        tmp_prune.release_slot(state_dir)  # nothing started, so nothing will release it


def _configured_mode() -> Mode:
    import self_improve_signals  # noqa: PLC0415 - large module, only needed once a hook actually runs

    return parse_mode(self_improve_signals.load_config().get("tmp_prune", DEFAULT_MODE.value))


def main() -> int:
    try:
        payload = sys.stdin.read()
        run(payload, mode=_configured_mode(), state_dir=tmp_prune.default_state_dir(), now=time.time())
    except Exception:  # noqa: BLE001, S110 - a cleanup chore must never fail a turn
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
