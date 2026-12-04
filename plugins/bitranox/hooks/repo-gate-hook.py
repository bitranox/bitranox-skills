#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell): repo-gate.py's hook entry, which passes a command that cannot commit
or push before the gate is loaded.

repo-gate.py is the commit and push gate of this marketplace (see its docstring). It runs on every
Bash call, and in hook mode its first question is whether the command commits or pushes at all;
for nearly every call the answer is no and it exits 0. Loading it to ask that question was the
largest single cost of a Bash call's hooks: 368 ms in the dispatcher on the Windows VM, 32 ms on
Linux, measured for an `ls -la`. Most of it is the module itself, 4400 lines plus xml.etree,
tomllib, difflib and five helper modules only the gate uses. This script asks the same question
with the same predicate, `shell_text.is_gated_command`, and loads repo-gate.py only when the
answer is yes, handing it the event unchanged on stdin. The CLI modes (--ci, --pre-push,
--mirrors, ...) still run repo-gate.py itself.

Decisions:
- The test is exactly the one repo-gate's hook mode runs first: the event parses as JSON, then
  `is_gated_command(tool_input.command, tool_name)`. Anything that makes repo-gate pass before that
  point (unparsable input, an event that is not an object) passes here too. Pinned by
  tests/test_repo_gate_hook.py.
- Rejected: moving repo-gate.py's imports into the functions that use them. It keeps the module's
  4400 lines compiled or loaded on every call, and spreads function-local imports through a file
  whose tests patch its module attributes.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shell_text

__all__ = ["is_gated_event", "main"]

GATE: Final = Path(__file__).resolve().parent / "repo-gate.py"


def is_gated_event(text: str) -> bool:
    """Whether repo-gate's hook mode would go on to check this event rather than pass it at once.

    Examples:
        >>> is_gated_event('{"tool_name": "Bash", "tool_input": {"command": "ls -la"}}')
        False
        >>> is_gated_event('{"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}}')
        True
        >>> is_gated_event("not json")
        False
    """
    try:
        event = json.loads(text)
        tool_input = event.get("tool_input") or {}
        command = tool_input.get("command") or ""
        return bool(shell_text.is_gated_command(command, event.get("tool_name")))
    except Exception:  # noqa: BLE001 - repo-gate's hook mode passes on every such input, so this does
        return False


def _gate() -> ModuleType:
    spec = importlib.util.spec_from_file_location("repo_gate", GATE)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {GATE}")
    module = importlib.util.module_from_spec(spec)
    # Registered before it runs: its dataclasses resolve their module through sys.modules.
    sys.modules["repo_gate"] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    """Pass a command that cannot commit or push; hand any other event to repo-gate.py."""
    text = sys.stdin.read()
    if not is_gated_event(text):
        return 0
    gate = _gate()
    sys.stdin = io.StringIO(text)
    return int(gate.entry())


if __name__ == "__main__":
    sys.exit(main())
