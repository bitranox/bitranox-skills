"""The hook scripts hooks.json registers, one row per script, dispatcher groups expanded.

A registration either launches one script through the shim, or launches hook_dispatch.py with the
scripts of its matcher group as arguments. Code that asks "which scripts run on which event and
tool" reads this module rather than parsing commands itself, so the two forms cannot be told apart
by accident: a reader that took the last `.py` of a command, or tested `command.endswith(...)`,
saw only one script of a dispatcher group and silently dropped the rest.

Decisions:
- A command that is neither form yields no row and is reported by `unreadable()`, rather than being
  guessed at: a reader that guesses turns a malformed registration into a plausible wrong answer.
  Pinned by tests/test_hook_registrations.py.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

__all__ = ["DISPATCHER", "Registration", "registrations", "scripts_of", "unreadable"]

DISPATCHER: Final = "hook_dispatch.py"
HOOKS_JSON: Final = Path(__file__).resolve().parent / "hooks.json"
_SHIM: Final = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" --hook '
_ARG: Final = r'"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w.-]+\.py)"'
_COMMAND: Final = re.compile(re.escape(_SHIM) + r"(%s(?: %s)*)" % (_ARG, _ARG))
_ARGS: Final = re.compile(_ARG)


@dataclass(frozen=True, slots=True)
class Registration:
    """One script registered on one event under one matcher."""

    event: str
    matcher: str
    script: str
    dispatched: bool

    @property
    def tools(self) -> frozenset[str]:
        """The names a plain `a|b|c` matcher lists; empty for a missing or `*` matcher."""
        if self.matcher in ("", "*"):
            return frozenset()
        return frozenset(part.strip() for part in self.matcher.split("|") if part.strip())


def scripts_of(command: str) -> list[str] | None:
    """The scripts a registered command runs, or None when the command is neither known form."""
    match = _COMMAND.fullmatch(command)
    if match is None:
        return None
    names = _ARGS.findall(match.group(1))
    if names[0] == DISPATCHER:
        return names[1:] or None
    return names if len(names) == 1 else None


def _load(path: Path) -> dict[str, list[dict[str, object]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["hooks"]


def _commands(path: Path) -> list[tuple[str, str, str]]:
    out = []
    for event, groups in _load(path).items():
        for group in groups:
            matcher = str(group.get("matcher") or "")
            for handler in group["hooks"]:
                out.append((event, matcher, str(handler.get("command") or "")))
    return out


def registrations(path: Path = HOOKS_JSON) -> list[Registration]:
    """Every (event, matcher, script) hooks.json registers, in file order."""
    rows = []
    for event, matcher, command in _commands(path):
        scripts = scripts_of(command)
        dispatched = command.startswith(_SHIM + '"${CLAUDE_PLUGIN_ROOT}/hooks/%s"' % DISPATCHER)
        rows.extend(Registration(event, matcher, s, dispatched) for s in scripts or [])
    return rows


def unreadable(path: Path = HOOKS_JSON) -> list[tuple[str, str]]:
    """The (event, command) pairs that are neither a single-script nor a dispatcher registration."""
    return [(event, command) for event, _, command in _commands(path) if scripts_of(command) is None]
