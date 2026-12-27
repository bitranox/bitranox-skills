"""End a process together with its descendants, on Linux, macOS and Windows.

A plain `Popen.kill()` ends only the direct child. A test run started through `uv run` is a
grandchild, and it would go on for minutes after the kill.

Decisions:
  - POSIX descendants come from one `ps -A` table, not from a process group of their own: the hook
    server ends a gate by killing the group the gate runs in, and a suite in its own group would
    outlive that. Pinned by test_the_child_stays_in_the_callers_process_group.
  - The parent is killed before its children, so it cannot start a replacement for one of them.

Not reached: a process whose own parent had already ended, which no longer hangs below the root.

Pure standard library.
"""

import contextlib
import os
import signal
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module

if TYPE_CHECKING:
    import subprocess
else:
    subprocess = lazy_module("subprocess")

__all__ = ["descendants", "end_tree", "run_bounded"]

_TABLE_TIMEOUT = 10


def _parents() -> dict[int, list[int]]:
    """parent pid -> child pids of every process, empty when `ps` cannot say."""
    try:
        # Two -o options: BSD ps reads the rest of "pid=,ppid=" as one column's header.
        out = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid="], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=_TABLE_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return {}
    children: dict[int, list[int]] = {}
    for line in out.stdout.splitlines():
        pid, _, ppid = line.strip().partition(" ")
        with contextlib.suppress(ValueError):
            children.setdefault(int(ppid), []).append(int(pid))
    return children


def descendants(pid: int) -> list[int]:
    """Every live process below ``pid``, nearest first (POSIX)."""
    children = _parents()
    found: list[int] = []
    todo = [pid]
    while todo:
        below = children.get(todo.pop(0), [])
        found += below
        todo += below
    return found


def end_tree(pid: int) -> None:
    """Kill ``pid`` and everything below it; a process that is already gone is no error."""
    if os.name == "nt":
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True,
                           timeout=_TABLE_TIMEOUT)
        return
    for target in [pid, *descendants(pid)]:
        with contextlib.suppress(OSError):
            os.kill(target, signal.SIGKILL)


def run_bounded(cmd: Sequence[str], *, cwd: str, env: Mapping[str, str] | None, output: Path,
                timeout: float | None) -> int | None:
    """Run ``cmd`` with stdout and stderr in the file ``output``; None when ``timeout`` ended it.

    A file, not a pipe: a process that survives the kill would hold a pipe open and the read of it
    would wait on that process.

    Raises:
        OSError: the command could not be started.
    """
    with output.open("wb") as sink:
        proc = subprocess.Popen(list(cmd), cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=sink,
                                stderr=subprocess.STDOUT)
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        finally:
            if proc.poll() is None:
                end_tree(proc.pid)
                proc.kill()  # taskkill may have failed, and the wait below has no limit
                proc.wait()
