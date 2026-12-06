"""The hook scripts hooks.json registers, one row per script, dispatcher groups expanded.

A registration either launches one script through the shim, or launches hook_dispatch.py with
`--event=<Event>`, whose scripts dispatch.json lists (each with an optional `when`, the names that
script runs on), or with the scripts as arguments, each optionally preceded by `--when=A|B`. A row's matcher is the one the script effectively runs under: its `--when` when it has
one, else the registration's matcher. Code that asks "which scripts run on which event and
tool" reads this module rather than parsing commands itself, so the two forms cannot be told apart
by accident: a reader that took the last `.py` of a command, or tested `command.endswith(...)`,
saw only one script of a dispatcher group and silently dropped the rest.

Decisions:
- A command that is neither form yields no row and is reported by `unreadable()`, rather than being
  guessed at: a reader that guesses turns a malformed registration into a plausible wrong answer.
  That includes an `--event` whose list dispatch.json lacks or malforms, or that names another
  event than the one it is registered under. Pinned by tests/test_hook_registrations.py.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hook_dispatch import listed_scripts

__all__ = [
    "DISPATCHER", "DISPATCH_JSON", "DispatchGroup", "McpToolHook", "Registration", "dispatch_groups", "filtered_scripts_of",
    "mcp_tool_hooks", "registrations", "scripts_of", "unreadable",
]

DISPATCHER: Final = "hook_dispatch.py"
HOOKS_JSON: Final = Path(__file__).resolve().parent / "hooks.json"
DISPATCH_JSON: Final = HOOKS_JSON.parent / "dispatch.json"
_SHIM: Final = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" --hook '
_ARG: Final = r'"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w.-]+\.py)"'
_WHEN: Final = r'"--when=([A-Za-z0-9_]+(?:\|[A-Za-z0-9_]+)*)"'
_FILTERED: Final = rf"(?:{_WHEN} )?{_ARG}"
_COMMAND: Final = re.compile(re.escape(_SHIM) + rf"({_ARG}(?: {_FILTERED})*)")
_DISPATCH_PREFIX: Final = _SHIM + f'"${{CLAUDE_PLUGIN_ROOT}}/hooks/{DISPATCHER}"'
_BY_EVENT: Final = re.compile(re.escape(_DISPATCH_PREFIX) + r' "--event=([A-Za-z]+)"')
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


def _listed_of(event_arg: str, event: str | None, dispatch: Path) -> list[tuple[str, str]] | None:
    if event is not None and event_arg != event:
        return None
    try:
        return listed_scripts(event_arg, dispatch)
    except ValueError:
        return None


def filtered_scripts_of(command: str, *, event: str | None = None,
                        dispatch: Path = DISPATCH_JSON) -> list[tuple[str, str]] | None:
    """The (script, `--when` value or "") pairs a registered command runs, or None when unreadable.

    ``event`` is the event the command is registered under: an `--event=` naming another one is
    unreadable. ``dispatch`` is the dispatch.json an `--event=` command reads.
    """
    by_event = _BY_EVENT.fullmatch(command)
    if by_event is not None:
        return _listed_of(by_event.group(1), event, dispatch)
    match = _COMMAND.fullmatch(command)
    if match is None:
        return None
    pairs = [(name, when) for when, name in _ARGS.findall(match.group(1))]
    if pairs[0] == (DISPATCHER, ""):
        return pairs[1:] or None
    return pairs if len(pairs) == 1 and not pairs[0][1] else None


def scripts_of(command: str, *, event: str | None = None, dispatch: Path = DISPATCH_JSON) -> list[str] | None:
    """The scripts a registered command runs, or None when the command is neither known form."""
    pairs = filtered_scripts_of(command, event=event, dispatch=dispatch)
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
    command_args: tuple[str, ...] = ()

    @property
    def argv(self) -> list[str]:
        """The dispatcher's arguments, `--when=` tokens included, as hooks.json passes them."""
        out: list[str] = []
        for script, when in self.scripts:
            out.extend([f"--when={when}", script] if when else [script])
        return out


def _command_args(command: str) -> tuple[str, ...]:
    """The arguments the command passes to hook_dispatch.py, `${CLAUDE_PLUGIN_ROOT}` paths as names."""
    rest = command[len(_DISPATCH_PREFIX):]
    return tuple(arg.rsplit("/", 1)[-1] for arg in re.findall(r'"([^"]*)"', rest))


def dispatch_groups(path: Path = HOOKS_JSON) -> list[DispatchGroup]:
    """Every hook_dispatch.py registration in hooks.json, in file order."""
    dispatch = path.parent / "dispatch.json"
    return [DispatchGroup(event, matcher, tuple(filtered_scripts_of(command, event=event, dispatch=dispatch) or ()),
                          _command_args(command))
            for event, matcher, command in _commands(path) if command.startswith(_DISPATCH_PREFIX)]


def registrations(path: Path = HOOKS_JSON) -> list[Registration]:
    """Every (event, matcher, script) hooks.json registers, in file order."""
    rows = []
    dispatch = path.parent / "dispatch.json"
    for event, matcher, command in _commands(path):
        pairs = filtered_scripts_of(command, event=event, dispatch=dispatch)
        dispatched = command.startswith(_DISPATCH_PREFIX)
        rows.extend(Registration(event, when or matcher, s, dispatched) for s, when in pairs or [])
    return rows


def unreadable(path: Path = HOOKS_JSON) -> list[tuple[str, str]]:
    """The (event, command) pairs that are neither a single-script nor a dispatcher registration."""
    dispatch = path.parent / "dispatch.json"
    return [(event, command) for event, _, command in _commands(path)
            if scripts_of(command, event=event, dispatch=dispatch) is None]


# Claude Code reads a matcher of only these characters as an exact name or a `|` list; any other
# character makes it an unanchored regex.
_PLAIN_MATCHER: Final = re.compile(r"[A-Za-z0-9_\-|, ]*")


@dataclass(frozen=True, slots=True)
class McpToolHook:
    """One `type: "mcp_tool"` handler: its event, its group's matcher, the server and the tool it calls."""

    event: str
    matcher: str
    server: str
    tool: str

    def matches(self, tool_name: str) -> bool:
        """True when the group's matcher sends a call of ``tool_name`` to this handler.

        Examples:
            >>> McpToolHook("PreToolUse", "Bash|Edit", "s", "t").matches("Edit")
            True
            >>> McpToolHook("PreToolUse", "Edit.*", "s", "t").matches("NotebookEdit")
            True
        """
        if self.matcher in ("", "*"):
            return True
        if _PLAIN_MATCHER.fullmatch(self.matcher):
            return tool_name in {part.strip() for part in self.matcher.split("|")}
        try:
            return re.search(self.matcher, tool_name) is not None
        except re.error:
            return False


def mcp_tool_hooks(path: Path = HOOKS_JSON) -> list[McpToolHook]:
    """Every `mcp_tool` handler hooks.json registers, in file order.

    A handler without a string `server` and `tool` yields no row: it names no tool to call.

    Raises:
        OSError: hooks.json could not be read.
        ValueError: hooks.json is not JSON.
    """
    rows = []
    for event, groups in _load(path).items():
        for group in groups:
            matcher = str(group.get("matcher") or "")
            for handler in group["hooks"]:
                server, tool = handler.get("server"), handler.get("tool")
                if handler.get("type") == "mcp_tool" and isinstance(server, str) and isinstance(tool, str):
                    rows.append(McpToolHook(event, matcher, server, tool))
    return rows
