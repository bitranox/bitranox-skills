"""The hook scripts hooks.json registers, one row per script, dispatcher groups expanded.

A registration either launches one script through the shim, or launches hook_dispatch.py with the
scripts of its event as arguments, each optionally preceded by `--when=A|B`, the names that script
runs on. A row's matcher is the one the script effectively runs under: its `--when` when it has
one, else the registration's matcher. Code that asks "which scripts run on which event and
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

__all__ = [
    "DISPATCHER", "DispatchGroup", "Registration", "dispatch_groups", "filtered_scripts_of", "registrations",
    "scripts_of", "unreadable",
]

DISPATCHER: Final = "hook_dispatch.py"
HOOKS_JSON: Final = Path(__file__).resolve().parent / "hooks.json"
_SHIM: Final = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" --hook '
_ARG: Final = r'"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w.-]+\.py)"'
_WHEN: Final = r'"--when=([A-Za-z0-9_]+(?:\|[A-Za-z0-9_]+)*)"'
_FILTERED: Final = rf"(?:{_WHEN} )?{_ARG}"
_COMMAND: Final = re.compile(re.escape(_SHIM) + rf"({_ARG}(?: {_FILTERED})*)")
_DISPATCH_PREFIX: Final = _SHIM + f'"${{CLAUDE_PLUGIN_ROOT}}/hooks/{DISPATCHER}"'
_ARGS: Final = re.compile(_FILTERED)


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


def filtered_scripts_of(command: str) -> list[tuple[str, str]] | None:
    """The (script, `--when` value or "") pairs a registered command runs, or None when unreadable."""
    match = _COMMAND.fullmatch(command)
    if match is None:
        return None
    pairs = [(name, when) for when, name in _ARGS.findall(match.group(1))]
    if pairs[0] == (DISPATCHER, ""):
        return pairs[1:] or None
    return pairs if len(pairs) == 1 and not pairs[0][1] else None


def scripts_of(command: str) -> list[str] | None:
    """The scripts a registered command runs, or None when the command is neither known form."""
    pairs = filtered_scripts_of(command)
    return None if pairs is None else [name for name, _ in pairs]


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


@dataclass(frozen=True, slots=True)
class DispatchGroup:
    """One hook_dispatch.py registration: its event, its own matcher and its (script, `--when`) pairs."""

    event: str
    matcher: str
    scripts: tuple[tuple[str, str], ...]

    @property
    def argv(self) -> list[str]:
        """The dispatcher's arguments, `--when=` tokens included, as hooks.json passes them."""
        out: list[str] = []
        for script, when in self.scripts:
            out.extend([f"--when={when}", script] if when else [script])
        return out


def dispatch_groups(path: Path = HOOKS_JSON) -> list[DispatchGroup]:
    """Every hook_dispatch.py registration in hooks.json, in file order."""
    return [DispatchGroup(event, matcher, tuple(filtered_scripts_of(command) or ()))
            for event, matcher, command in _commands(path) if command.startswith(_DISPATCH_PREFIX)]


def registrations(path: Path = HOOKS_JSON) -> list[Registration]:
    """Every (event, matcher, script) hooks.json registers, in file order."""
    rows = []
    for event, matcher, command in _commands(path):
        pairs = filtered_scripts_of(command)
        dispatched = command.startswith(_DISPATCH_PREFIX)
        rows.extend(Registration(event, when or matcher, s, dispatched) for s, when in pairs or [])
    return rows


def unreadable(path: Path = HOOKS_JSON) -> list[tuple[str, str]]:
    """The (event, command) pairs that are neither a single-script nor a dispatcher registration."""
    return [(event, command) for event, _, command in _commands(path) if scripts_of(command) is None]
