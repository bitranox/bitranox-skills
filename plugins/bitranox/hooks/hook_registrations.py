"""The hook scripts hooks.json registers, one row per script, dispatcher groups expanded.

A registration either launches one script through the shim, or launches hook_dispatch.py with
`--event=<Event>`, whose scripts dispatch.json lists (each with an optional `when`, the names that
script runs on), or with the scripts as arguments, each optionally preceded by `--when=A|B`, or
is the `mcp_tool` handler that calls the plugin's hook server (HOOK_SERVER, tool TOOL_NAME),
which runs dispatch.json's list for the event it is registered under, exactly as `--event=<Event>` does. A row's matcher is the one the script effectively runs under:
its `--when` when it has one, else the registration's matcher. Code that asks "which scripts run on which event and
tool" reads this module rather than parsing commands itself, so the two forms cannot be told apart
by accident: a reader that took the last `.py` of a command, or tested `command.endswith(...)`,
saw only one script of a dispatcher group and silently dropped the rest.

Decisions:
- A command that is neither form yields no row and is reported by `unreadable()`, rather than being
  guessed at: a reader that guesses turns a malformed registration into a plausible wrong answer.
  That includes an `--event` whose list dispatch.json lacks or malforms, or that names another
  event than the one it is registered under. Pinned by tests/test_hook_registrations.py.
- The hook server's `mcp_tool` handler yields the same rows and the same DispatchGroup as the
  `--event=<Event>` command it replaced (command_args `--event=<Event>`), so every reader keeps
  asking one question whichever form runs the list. An `mcp_tool` handler naming another server
  or tool is unreadable, reported as `mcp_tool <server>/<tool>`. Pinned by
  ::test_the_hook_server_mcp_tool_handler_expands_like_the_event_command_it_replaces and
  ::test_an_mcp_tool_handler_the_hook_server_does_not_serve_is_reported_unreadable.
- TOOL_NAME, the tool the server offers, is defined here and hook_server imports it, never the
  other way round: the heartbeat check reads hooks.json through this module, and a hook_server.py
  that cannot be imported must not take this module down with it. Pinned by
  tests/test_hook_server_heartbeat.py::test_a_hook_server_module_that_cannot_be_loaded_warns_once_per_session.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hook_dispatch import listed_scripts
from lazy_load import lazy_re

__all__ = [
    "DISPATCHER", "DISPATCH_JSON", "HOOKS_JSON", "HOOK_SERVER", "DispatchGroup", "McpToolHook", "Registration", "dispatch_groups", "filtered_scripts_of",
    "TOOL_NAME", "mcp_tool_hooks", "registrations", "scripts_of", "unreadable",
]

DISPATCHER: Final = "hook_dispatch.py"
HOOKS_JSON: Final = Path(__file__).resolve().parent / "hooks.json"
DISPATCH_JSON: Final = HOOKS_JSON.parent / "dispatch.json"
# The plugin's .mcp.json server `hooks`, by the scoped name an mcp_tool handler must use.
HOOK_SERVER: Final = "plugin:bitranox:hooks"
# The one tool that server offers; hook_server imports it from here (see Decisions).
TOOL_NAME: Final = "pretooluse"
_SHIM: Final = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" --hook '
_ARG: Final = r'"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w.-]+\.py)"'
_WHEN: Final = r'"--when=([A-Za-z0-9_]+(?:\|[A-Za-z0-9_]+)*)"'
_FILTERED: Final = rf"(?:{_WHEN} )?{_ARG}"
_COMMAND: Final = lazy_re(re.escape(_SHIM) + rf"({_ARG}(?: {_FILTERED})*)")
_DISPATCH_PREFIX: Final = _SHIM + f'"${{CLAUDE_PLUGIN_ROOT}}/hooks/{DISPATCHER}"'
_BY_EVENT: Final = lazy_re(re.escape(_DISPATCH_PREFIX) + r' "--event=([A-Za-z]+)"')
_ARGS: Final = lazy_re(_FILTERED)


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


@dataclass(frozen=True, slots=True)
class _Handler:
    """One handler of hooks.json: a command line, or the hook server's mcp_tool call (`served`)."""

    event: str
    matcher: str
    command: str
    served: bool = False

    def pairs(self, dispatch: Path) -> list[tuple[str, str]] | None:
        """The (script, `--when`) pairs this handler runs, or None when it is unreadable."""
        if self.served:
            return _listed_of(self.event, self.event, dispatch)
        return filtered_scripts_of(self.command, event=self.event, dispatch=dispatch)

    @property
    def dispatched(self) -> bool:
        return self.served or self.command.startswith(_DISPATCH_PREFIX)


def _handlers(path: Path) -> list[_Handler]:
    out = []
    for event, groups in _load(path).items():
        for group in groups:
            matcher = str(group.get("matcher") or "")
            for handler in group["hooks"]:
                if handler.get("type") != "mcp_tool":
                    out.append(_Handler(event, matcher, str(handler.get("command") or "")))
                    continue
                server, tool = handler.get("server"), handler.get("tool")
                served = server == HOOK_SERVER and tool == TOOL_NAME
                out.append(_Handler(event, matcher, f"mcp_tool {server}/{tool}", served))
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
    groups = []
    for handler in _handlers(path):
        if handler.served and (pairs := handler.pairs(dispatch)) is not None:
            groups.append(DispatchGroup(handler.event, handler.matcher, tuple(pairs), (f"--event={handler.event}",)))
        elif handler.command.startswith(_DISPATCH_PREFIX):
            groups.append(DispatchGroup(handler.event, handler.matcher, tuple(handler.pairs(dispatch) or ()),
                                        _command_args(handler.command)))
    return groups


def registrations(path: Path = HOOKS_JSON) -> list[Registration]:
    """Every (event, matcher, script) hooks.json registers, in file order."""
    rows = []
    dispatch = path.parent / "dispatch.json"
    for handler in _handlers(path):
        rows.extend(Registration(handler.event, when or handler.matcher, script, handler.dispatched)
                    for script, when in handler.pairs(dispatch) or [])
    return rows


def unreadable(path: Path = HOOKS_JSON) -> list[tuple[str, str]]:
    """The (event, command) pairs that are neither a single-script nor a dispatcher registration.

    An unreadable mcp_tool handler is reported as `mcp_tool <server>/<tool>`.
    """
    dispatch = path.parent / "dispatch.json"
    return [(handler.event, handler.command) for handler in _handlers(path) if handler.pairs(dispatch) is None]


# Claude Code reads a matcher of only these characters as an exact name or a `|` list; any other
# character makes it an unanchored regex.
_PLAIN_MATCHER: Final = lazy_re(r"[A-Za-z0-9_\-|, ]*")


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
