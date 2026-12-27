"""A stdio MCP server that answers the bitranox PreToolUse hook from one resident Python process.

Started by the plugin's `.mcp.json` (server `hooks`, scoped `plugin:bitranox:hooks`) through the
launcher `hooks/hook-server` (a sh script; on Windows cmd.exe runs `hook-server.cmd` through
PATHEXT), which runs
    bash run-python.sh <hooks>/hook_server.py
with Git's bash on Windows. It speaks JSON-RPC 2.0 over its stdin and stdout, one message per
line (initialize, tools/list, tools/call, ping), and offers one tool, `pretooluse`. Claude Code
calls that tool as an `mcp_tool` hook with the event's fields substituted into the `input`
template (INPUT_FIELDS); the server rebuilds the event, runs dispatch.json's script list for it
through hook_dispatch's ResidentRunner, and answers the merged stdout, or "{}" for no opinion.
Every script keeps the answer it gives as a process: the runner runs each script's
`if __name__ == "__main__":` block under the same isolation, and an event the resident path must
not hold up runs as exactly that process (`hook_dispatch.py --event=<event>`).

Per call the server also writes a heartbeat, `<config dir>/bitranox/hook-server/<session>.json`,
which the UserPromptSubmit check reads to tell the user when a PreToolUse call went unchecked.

Decisions:
- fd 0 and fd 1 belong to the protocol alone. At start the server reads requests only from a
  private dup of the original fd 0 and writes replies only to a private dup of the original fd 1;
  fd 0 then points at os.devnull and fd 1 at stderr. A script that writes to fd 1, or starts a
  child that inherits it, writes to stderr; a child that reads stdin to EOF reads nothing.
  Pinned by tests/test_hook_server.py::test_output_on_fd_1_does_not_corrupt_the_json_rpc_stream
  and ::test_a_child_reading_stdin_to_eof_does_not_hold_the_next_request.
- The server's own stderr lines go to a private dup of fd 2 by os.write, never through
  sys.stderr: hook_dispatch swaps sys.std* per script, so a line written there from another
  thread would land in a script's captured output. Same tests as the next entry.
- The pipes are read and written as BYTES with explicit UTF-8 and LF, never through text-mode
  streams, which on Windows decode with the locale and write CRLF. Pinned by
  ::test_non_ascii_commands_answer_as_the_process_path (also run on the Windows dev VM).
- The rebuilt event is a typed HookCallInput: each INPUT_FIELDS value arrives as a string,
  `tool_input` as the compact JSON of the object, and a field that is absent or substituted as ""
  is DROPPED, so the rebuilt event has the key set of the stdin event (Claude Code substitutes an
  absent field as "", measured). Arguments of another shape are refused with isError. Pinned by
  ::test_an_absent_field_gives_a_rebuilt_event_with_the_same_keys,
  ::test_arguments_that_are_not_what_claude_code_sends_are_refused and, end to end over the input
  template, ::test_every_sample_event_projected_through_the_template_answers_as_the_process_path.
  The list carries every key a PreToolUse script or helper reads: pinned by
  ::test_every_event_key_a_pretooluse_script_reads_is_in_the_input_list and its planted control.
- Only a call whose hook_event_name is PreToolUse is served. The tool sits in the model's tool
  list, so its arguments can name any event, and dispatch.json's list for Stop or
  UserPromptSubmit would then run inside the server. Any other value, a case variant and an
  absent field included (hooks.json always sends it), answers isError with the fixed line
  "bitranox hook server: only PreToolUse is served": nothing is dispatched, no heartbeat is
  written, and the refused input never reaches the answer or stderr. Pinned by
  ::test_a_call_naming_an_event_other_than_pretooluse_is_refused_without_running_anything.
- "{}" means only "no opinion" (or hooks off). An internal failure answers isError with the one
  line "bitranox hook server: <ExceptionType> in <stage>", which Claude Code records as a
  non-blocking hook error: still fail-open, but visible. Pinned by
  ::test_a_raising_dispatch_answers_is_error_and_one_stderr_line_without_the_payload.
- A child dispatch of a gated event (a git commit or push, a gh pr create) that runs past
  CHILD_TIMEOUT_SECONDS answers a PreToolUse deny, not isError: isError lets the command run, and
  a slow gate would then pass everything unchecked. Every other failure stays fail-open, a timed
  out child of an ungated event and a gate child that crashed included. Pinned by
  ::test_a_gated_child_past_its_time_answers_deny,
  ::test_an_ungated_child_past_its_time_still_answers_is_error and
  ::test_a_gated_child_that_crashes_still_answers_is_error. (User decision 2026-12-14.)
  - Rejected: `onFailure: "block"` in hooks.json, which would refuse every matched tool call, in
    every repo, whenever this server fails to start or answer.
- Stderr carries the exception type and the stage only. Payload text, the scripts' collected
  stderr and tracebacks go there only under BITRANOX_HOOK_SERVER_DEBUG=1: Claude Code keeps an MCP
  server's stderr in its MCP log files even without --debug (measured). Pinned by
  ::test_a_secret_in_the_event_never_reaches_server_stderr_unless_debug_is_set.
- BITRANOX_HOOKS_OFF answers "{}" for every call: the server is started in run-python.sh's CLI
  mode, whose kill switch covers only hooks. Read once at start, like BITRANOX_HOOK_SERVER_DEBUG
  and the config dir: hook_dispatch clears and restores os.environ around every script, so a read
  from another thread could see it half-restored. Pinned by ::test_hooks_off_answers_no_opinion.
- A request line is capped at MAX_REQUEST_BYTES (64 MiB). A longer one is read on in 1 MiB pieces
  and discarded, keeping only its first and last bytes to find the request id, and answered
  isError "event too large to check". Pinned by
  ::test_a_request_line_over_the_cap_answers_is_error_without_growing_past_it.
- An answer whose text takes more than MAX_ANSWER_BYTES (8 MiB) in the reply line, JSON escapes
  counted, answers isError "answer too large to send" instead, and the heartbeat records an
  error. Claude Code reads a reply line past 16 MiB as "a message from the server was too large",
  REFUSES the tool call the hook was checking and closes the connection (measured, Claude Code
  2.1.337: a 16,777,210-byte line was read, a 16,777,260-byte one refused), so an oversized answer
  would block by accident; the bound keeps every failure fail-open and visible. The cost: a deny
  whose own text is that large is lost (no script writes one; Claude Code saves any output past
  10,000 characters to a file). Pinned by
  ::test_an_answer_over_the_cap_answers_is_error_instead_of_a_message_claude_code_refuses and
  ::test_the_answer_cap_stays_below_the_message_size_claude_code_was_measured_to_refuse.
- Every tools/call runs on its own worker thread (at most MAX_IN_FLIGHT at once), so the reader
  never waits for a dispatch: three subagents' calls were measured in flight together. The
  resident dispatch holds one lock, because hook_dispatch swaps process-wide state (std streams,
  argv, sys.path, cwd, environment). An event for which repo-gate-hook's `is_gated_event` is true
  (a commit or push gate takes minutes), and an event that cannot take the lock within
  LOCK_WAIT_SECONDS, runs instead as `hook_dispatch.py --event=<event>` in a child process with
  the event on its stdin, without the lock: the same answer as the command hook by construction,
  and no other call queues behind it toward the 600 s hook timeout. Pinned by
  ::test_a_gated_event_runs_in_a_child_process_while_a_second_request_is_answered and
  ::test_an_event_that_cannot_take_the_lock_in_time_runs_in_a_child_process.
- The event's cwd is applied for the dispatch (a missing one: its nearest existing ancestor) and
  the child gets it as its cwd; between events the server sits in a neutral dir, the plugin data
  dir or else home, never a session dir, since a process cwd locks a directory on Windows. Pinned
  by ::test_the_event_cwd_is_applied_a_removed_one_falls_back_and_the_server_waits_in_the_neutral_dir.
- The heartbeat is written only for a request whose hook_event_name is PreToolUse and that
  carries a tool_use_id; a session_id that is not a plain name (letters, digits, `_`, `-`, at
  most 128) builds no path. The record is versioned, written atomically (temp file + replace),
  and read through the one parser `parse_heartbeat`; `answered_ids` holds the last
  MAX_ANSWERED_IDS ids that got a real answer, `status` the last call's outcome. Pinned by
  ::test_the_heartbeat_is_written_only_for_a_pretooluse_request_with_a_tool_use_id,
  ::test_a_session_id_that_is_not_a_plain_name_builds_no_heartbeat_path and
  ::test_the_heartbeat_parser_refuses_a_record_of_another_shape.
- The server exits on stdin EOF (within 2 s, abandoning answers in flight and killing the child
  dispatches it started), on SIGTERM and on KeyboardInterrupt (Claude Code ends a server with
  SIGINT). A change to a module the server process itself runs makes it exit after answering, so
  Claude Code starts the new code on the next call. That set is computed in main(), before any
  script loads, as every hooks-dir module in sys.modules (hook_server, hook_dispatch and their
  import closure: claude_paths and hook_registrations today), never a hand list; it is the
  runner's keep set, so those modules are also never evicted under the running server. The answer
  that sees the change still runs on the old copies; only the next process loads the new ones.
  Pinned by ::test_closing_stdin_ends_the_process_within_2_s,
  ::test_a_changed_server_module_or_server_helper_answers_then_exits (one case per module of the
  closure) and ::test_a_changed_helper_only_the_scripts_import_reloads_without_a_restart.
- Rejected: a hand-listed keep set ({hook_dispatch, hook_server} was one): a helper the server
  imports (hook_registrations, claude_paths) was evicted on a change while the server kept running
  its old copy, and no restart was flagged.
- A malformed line, a notification and a message that is not a request get no reply; an unknown
  method gets JSON-RPC error -32601 (Claude Code sends `server/discover` before `initialize` and
  connects normally on that error, measured). Pinned by
  ::test_a_malformed_line_is_ignored_and_a_notification_gets_no_reply and
  ::test_initialize_tools_list_tools_call_and_ping.
- One extensionless command starts the server on every OS: `.mcp.json` names
  `${CLAUDE_PLUGIN_ROOT}/hooks/hook-server`. Claude Code starts a stdio server through cmd.exe on
  Windows, which applies PATHEXT and runs `hook-server.cmd` beside it; without a .cmd it reads the
  file's shebang and fails on `sh` (both measured on Claude Code 2.1.337 on the Windows dev VM).
  The .cmd takes bash from CLAUDE_CODE_GIT_BASH_PATH (the variable Claude Code itself reads for
  Git Bash), then from beside `git` on PATH, then from the Git for Windows install dirs, never a
  bare `bash`, which can be WSL's; with none it writes one stderr line and exits 1. Pinned by
  tests/test_hook_server_launchers.py, whose Windows tests run on the Windows dev VM.
- A plugin path that holds a space (a profile like `C:\\Users\\Max Muster`) starts the server: the
  launchers quote every path they build, and Claude Code's own cmd.exe command line for the
  `.mcp.json` command connected from such a dir (measured on Claude Code 2.1.337 on the Windows dev
  VM, with a no-.cmd arm in the same dir as the failing control; spike doc, "[87] as built").
  Pinned by tests/test_hook_server_launchers.py::test_the_cmd_launcher_starts_the_server_from_a_dir_whose_path_holds_a_space
  and ::test_the_sh_launcher_starts_the_server_from_a_dir_whose_path_holds_a_space.
- Rejected: reading requests with sys.stdin in text mode (CRLF and locale decoding on Windows),
  dispatching on the reader thread (one slow gate would stall every subagent), `onFailure:
  "block"` (a broken server would block every Bash call; the user chose fail-open plus a warning),
  and an unbounded answered_ids list (it would grow with every call of a long session).
"""

from __future__ import annotations

import contextlib
import enum
import importlib.util
import json
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, BinaryIO, Final

import claude_paths
from hook_dispatch import (
    RESIDENT_KEEP,
    Answer,
    ResidentRunner,
    dispatch_event,
    listed_scripts,
    modules_loaded_from,
)
from hook_registrations import TOOL_NAME
from lazy_load import lazy_module, lazy_re

if TYPE_CHECKING:
    import subprocess
    import tempfile
    import traceback
else:
    subprocess = lazy_module("subprocess")
    tempfile = lazy_module("tempfile")
    traceback = lazy_module("traceback")

__all__ = ["HEARTBEAT_VERSION", "INPUT_FIELDS", "LOCK_WAIT_SECONDS", "MAX_ANSWERED_IDS", "MAX_ANSWER_BYTES",
           "MAX_REQUEST_BYTES",
           "TOOL_DESCRIPTION", "TOOL_NAME", "Dispatched", "Heartbeat", "HeartbeatStatus", "HookCallInput",
           "ResidentDispatcher", "heartbeat_dir", "heartbeat_path", "main", "neutral_dir", "parse_heartbeat",
           "run_server", "write_atomically"]

_HERE: Final = Path(__file__).resolve().parent
PROTOCOL_VERSION: Final = "2025-06-18"
TOOL_DESCRIPTION: Final = "Internal: called by the bitranox PreToolUse hook. Never call it directly."
# The mcp_tool `input` fields, in the order hooks.json lists them; each value is "${<field>}".
INPUT_FIELDS: Final[tuple[str, ...]] = (
    "hook_event_name", "tool_name", "tool_input", "cwd", "session_id", "transcript_path",
    "permission_mode", "tool_use_id", "agent_id", "agent_type",
)
MAX_REQUEST_BYTES: Final = 64 * 1024 * 1024
# Claude Code refuses the checked tool call and drops the connection for a reply line past 16 MiB
# (measured); half of that leaves room for the envelope and a later, lower limit.
MAX_ANSWER_BYTES: Final = 8 * 1024 * 1024
_READ_PIECE: Final = 1024 * 1024
_ID_WINDOW: Final = 512
LOCK_WAIT_SECONDS: Final = 5.0
# Claude Code cancels an mcp_tool hook at 600 s, and the command then runs. A child dispatch is
# killed early enough to answer before that after up to two waits of LOCK_WAIT_SECONDS, and after
# repo-gate's own refusal (HOOK_DEADLINE_SECONDS).
CHILD_TIMEOUT_SECONDS: Final = 580.0
MAX_IN_FLIGHT: Final = 32
# Long enough for a gated child in flight: dropping its call would run its commit unchecked.
_RESTART_GRACE_SECONDS: Final = CHILD_TIMEOUT_SECONDS + 2 * LOCK_WAIT_SECONDS
HEARTBEAT_VERSION: Final = 1
MAX_ANSWERED_IDS: Final = 1000
_HOOKS_OFF_ENV: Final = "BITRANOX_HOOKS_OFF"
_DEBUG_ENV: Final = "BITRANOX_HOOK_SERVER_DEBUG"
_PREFIX: Final = "bitranox hook server"
_PLAIN_NAME: Final = lazy_re(r"[A-Za-z0-9_-]{1,128}")
_JSON_ID: Final = rb'(-?[0-9]{1,18}|"(?:[^"\\]|\\.){0,200}")'
_ID_AT_START: Final = lazy_re(rb'\A\s*\{\s*(?:"jsonrpc"\s*:\s*"2\.0"\s*,\s*)?"id"\s*:\s*' + _JSON_ID)
_ID_AT_END: Final = lazy_re(rb'"id"\s*:\s*' + _JSON_ID + rb"\s*\}\s*\Z")
_SERVED_EVENT: Final = "PreToolUse"
_METHOD_NOT_FOUND: Final = -32601
_INVALID_PARAMS: Final = -32602


# --- the event, as the scripts see it ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HookCallInput:
    """The hook event rebuilt from the substituted `input` fields; None is a field that was absent."""

    hook_event_name: str | None = None
    tool_name: str | None = None
    tool_input: dict[str, object] | None = None
    cwd: str | None = None
    session_id: str | None = None
    transcript_path: str | None = None
    permission_mode: str | None = None
    tool_use_id: str | None = None
    agent_id: str | None = None
    agent_type: str | None = None

    @classmethod
    def from_arguments(cls, arguments: object) -> HookCallInput:
        """Parse a tools/call `arguments` object.

        Raises:
            ValueError: ``arguments`` is not an object, a field is not a string, or `tool_input` is
                not the JSON of an object.
        """
        if not isinstance(arguments, dict):
            raise ValueError("arguments are not an object")
        texts: dict[str, str] = {}
        for name in INPUT_FIELDS:
            value = arguments.get(name)
            if value is None or value == "":
                continue
            if not isinstance(value, str):
                raise ValueError(f"{name} is not a string")
            texts[name] = value
        tool_input: dict[str, object] | None = None
        if "tool_input" in texts:
            try:
                parsed = json.loads(texts.pop("tool_input"))
            except ValueError:
                raise ValueError("tool_input is not JSON") from None  # never the input text itself
            if not isinstance(parsed, dict):
                raise ValueError("tool_input is not a JSON object")
            tool_input = parsed
        return cls(tool_input=tool_input, **texts)

    def event(self) -> dict[str, object]:
        """The event as a hook's stdin carries it, without the fields that were absent."""
        return {name: value for name in INPUT_FIELDS if (value := getattr(self, name)) is not None}

    def payload(self) -> bytes:
        return json.dumps(self.event(), ensure_ascii=False).encode("utf-8")


# --- heartbeat ---------------------------------------------------------------------------------


class HeartbeatStatus(enum.StrEnum):
    """The outcome of the last call the heartbeat records."""

    OK = "ok"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Heartbeat:
    """One session's heartbeat record, as written by the server and read by the UserPromptSubmit check."""

    version: int
    pid: int
    at_epoch: float
    status: HeartbeatStatus
    answered_ids: tuple[str, ...]

    def to_json(self) -> str:
        return json.dumps({"version": self.version, "pid": self.pid, "at_epoch": self.at_epoch,
                           "status": self.status.value, "answered_ids": list(self.answered_ids)}) + "\n"


_HEARTBEAT_KEYS: Final = frozenset({"version", "pid", "at_epoch", "status", "answered_ids"})


def heartbeat_dir(config: Path | None = None) -> Path:
    """The directory holding every session's heartbeat, under ``config`` (default: the Claude config dir).

    Examples:
        >>> heartbeat_dir(Path("cfg")).as_posix()
        'cfg/bitranox/hook-server'
    """
    return (config or claude_paths.config_dir()) / "bitranox" / "hook-server"


def heartbeat_path(session_id: str, config: Path | None = None) -> Path | None:
    """The heartbeat file of ``session_id``, or None when the id is not a plain name.

    Examples:
        >>> heartbeat_path("../x") is None
        True
        >>> heartbeat_path("abc-1", Path("cfg")).as_posix()
        'cfg/bitranox/hook-server/abc-1.json'
    """
    if not isinstance(session_id, str) or not _PLAIN_NAME.fullmatch(session_id):
        return None
    return heartbeat_dir(config) / f"{session_id}.json"


def parse_heartbeat(text: str) -> Heartbeat | None:
    """A heartbeat record of this version, or None for anything else (the one parser both sides use).

    Examples:
        >>> parse_heartbeat('{"version": 1, "pid": 2, "at_epoch": 3, "status": "ok", "answered_ids": []}').pid
        2
        >>> parse_heartbeat("{}") is None
        True
    """
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or set(data) != _HEARTBEAT_KEYS or data["version"] != HEARTBEAT_VERSION:
        return None
    pid, at, status, ids = data["pid"], data["at_epoch"], data["status"], data["answered_ids"]
    if not _is_int(pid) or not (_is_int(at) or isinstance(at, float)):
        return None
    if status not in tuple(HeartbeatStatus) or not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return None
    return Heartbeat(HEARTBEAT_VERSION, pid, float(at), HeartbeatStatus(status), tuple(ids))


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class _HeartbeatBook:
    """Writes each session's heartbeat; keeps its answered ids in memory after the first read."""

    def __init__(self, config: Path) -> None:
        self._config = config
        self._lock = threading.Lock()
        self._ids: dict[str, list[str]] = {}

    def record(self, call: HookCallInput, status: HeartbeatStatus) -> None:
        """Record one answered call.

        Raises:
            OSError: the record could not be written.
        """
        if call.hook_event_name != _SERVED_EVENT or not call.tool_use_id or call.session_id is None:
            return
        path = heartbeat_path(call.session_id, self._config)
        if path is None:
            return
        with self._lock:
            ids = self._ids.get(call.session_id)
            if ids is None:
                ids = self._ids[call.session_id] = list(_read_ids(path))
            if status is HeartbeatStatus.OK and call.tool_use_id not in ids:
                ids.append(call.tool_use_id)
                del ids[:-MAX_ANSWERED_IDS]
            beat = Heartbeat(HEARTBEAT_VERSION, os.getpid(), time.time(), status, tuple(ids))
            write_atomically(path, beat.to_json())


def _read_ids(path: Path) -> tuple[str, ...]:
    """The ids an earlier server of this session recorded, so a restart does not lose them."""
    try:
        beat = parse_heartbeat(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return ()
    return beat.answered_ids if beat is not None else ()


def write_atomically(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` as UTF-8 with LF through a temp file beside it, then replace.

    A reader sees the old file or the new one, never a half-written one.

    Raises:
        OSError: the directory could not be created or the file could not be written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp")
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


# --- the dispatch -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Dispatched:
    """A dispatch's answer, and whether the server must exit after sending it."""

    answer: Answer
    restart: bool = False


Dispatcher = Callable[[HookCallInput], Dispatched]


class _StageError(Exception):
    """A failure the stderr line names by its own stage."""

    stage = "dispatch"


class ChildDispatchFailed(_StageError):
    """The child dispatcher exited non-zero or ran out of time."""

    stage = "child"


class ChildTimedOut(ChildDispatchFailed):
    """The child dispatcher ran out of time."""


def _unchecked_deny(seconds: float) -> Answer:
    """Refuse a commit or push whose checks did not finish."""
    reason = (
        f"[bitranox: hook_server.py] BLOCKED: the checks of this commit or push did not finish within "
        f"{seconds:.0f} s, so it was not checked. Nothing in the command ran. Try again when the machine is "
        "less busy. In the bitranox-skills checkout, run the gate by hand first: "
        "bash githooks/pre-push < /dev/null. If it hangs every time, tell the user: starting Claude Code "
        "with BITRANOX_HOOKS_OFF=1 switches this plugin's hooks off.")
    return Answer(0, json.dumps({"hookSpecificOutput": {
        "hookEventName": _SERVED_EVENT, "permissionDecision": "deny",
        "permissionDecisionReason": reason}}), "")


def neutral_dir() -> Path:
    """Where the server waits between events: the plugin data dir, else home."""
    data = os.environ.get("CLAUDE_PLUGIN_DATA", "")
    if data.strip() and Path(data).is_dir():
        return Path(data)
    return Path.home()


def _existing_dir(cwd: str | None, fallback: Path) -> Path:
    """The event's cwd, or its nearest existing ancestor; ``fallback`` when it has none or is relative."""
    if not cwd:
        return fallback
    path = Path(cwd)
    if not path.is_absolute():
        return fallback
    return next((p for p in (path, *path.parents) if p.is_dir()), fallback)


class _Children:
    """The child dispatchers in flight, so the server can end them when it exits."""

    def __init__(self, hooks_dir: Path, env: Mapping[str, str], timeout: float) -> None:
        self._timeout = timeout
        self._script = hooks_dir / "hook_dispatch.py"
        self._env = dict(env)
        self._lock = threading.Lock()
        self._live: set[subprocess.Popen[bytes]] = set()

    def run(self, call: HookCallInput, cwd: Path) -> Answer:
        """`hook_dispatch.py --event=<event>` with the event on its stdin: today's command path.

        Raises:
            ChildTimedOut: it ran past the timeout.
            ChildDispatchFailed: it exited non-zero.
        """
        argv = [sys.executable, str(self._script), f"--event={call.hook_event_name or ''}"]
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=cwd, env=self._env, start_new_session=os.name == "posix")
        with self._lock:
            self._live.add(proc)
        try:
            out, err = proc.communicate(call.payload(), timeout=self._timeout)
        except subprocess.TimeoutExpired:
            _kill(proc)
            proc.communicate()
            raise ChildTimedOut("timed out") from None
        finally:
            with self._lock:
                self._live.discard(proc)
        if proc.returncode != 0:
            raise ChildDispatchFailed(f"exit {proc.returncode}")
        return Answer(0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"))

    def kill_all(self) -> None:
        with self._lock:
            live = list(self._live)
        for proc in live:
            _kill(proc)


def _kill(proc: subprocess.Popen[bytes]) -> None:
    """End a child dispatcher and, on POSIX, the process group it leads (a gate starts its own children)."""
    with contextlib.suppress(OSError):
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()


class ResidentDispatcher:
    """Answer an event through the ResidentRunner under one lock, or as a child dispatcher process."""

    def __init__(self, *, neutral: Path, hooks_dir: Path = _HERE, lock_wait: float = LOCK_WAIT_SECONDS,
                 keep: frozenset[str] = RESIDENT_KEEP, child_timeout: float = CHILD_TIMEOUT_SECONDS) -> None:
        self._neutral = neutral
        self._hooks_dir = hooks_dir
        self._lock_wait = lock_wait
        self._lock = threading.Lock()
        self._runner = ResidentRunner(hooks_dir=hooks_dir, keep=keep)
        self._child_timeout = child_timeout
        self._children = _Children(hooks_dir, os.environ, child_timeout)
        self._gate: ModuleType | None = None
        self._restart = False

    def preload(self) -> None:
        """Load every PreToolUse script now, so the first event does not pay for it."""
        try:
            scripts = [self._hooks_dir / name for name, _ in listed_scripts(_SERVED_EVENT)]
        except ValueError:
            return  # each event reports the unusable list itself
        with self._lock:
            self._runner.preload(scripts)
            os.chdir(self._neutral)

    def close(self) -> None:
        self._children.kill_all()

    def __call__(self, call: HookCallInput) -> Dispatched:
        cwd = _existing_dir(call.cwd, self._neutral)
        if not self._lock.acquire(timeout=self._lock_wait):
            return self._in_child(call, cwd)
        try:
            refreshed = self._runner.refresh()
            if refreshed.changed:
                self._gate = None
            self._restart = self._restart or refreshed.restart
            payload = call.payload()
            if not self._is_gated(payload):
                os.chdir(cwd)
                try:
                    return Dispatched(dispatch_event(payload, runner=self._runner.run), self._restart)
                finally:
                    os.chdir(self._neutral)
        finally:
            self._lock.release()
        return self._in_child(call, cwd)

    def _in_child(self, call: HookCallInput, cwd: Path) -> Dispatched:
        """Answer from a child process; a gated event whose child runs out of time is refused.

        The predicate is asked here, not passed in: an event also lands here because the lock was
        busy. It needs the lock only to load, and a lock still busy then leaves the failure open."""
        try:
            return Dispatched(self._children.run(call, cwd), self._restart)
        except ChildTimedOut:
            if self._gate is None and self._lock.acquire(timeout=self._lock_wait):
                try:
                    self._gate = self._load_gate()
                finally:
                    self._lock.release()
            gate = self._gate
            if gate is None or not gate.is_gated_event(call.payload().decode("utf-8", "replace")):
                raise
            return Dispatched(_unchecked_deny(self._child_timeout), self._restart)

    def _is_gated(self, payload: bytes) -> bool:
        """repo-gate-hook's own predicate: would the gate go on to check this event."""
        if self._gate is None:
            self._gate = self._load_gate()
        if self._gate is None:
            return False
        return bool(self._gate.is_gated_event(payload.decode("utf-8", "replace")))

    def _load_gate(self) -> ModuleType | None:
        path = self._hooks_dir / "repo-gate-hook.py"
        saved = list(sys.path)
        try:
            spec = importlib.util.spec_from_file_location("_bitranox_server_repo_gate_hook", path)
            if spec is None or spec.loader is None:
                return None
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except Exception:  # noqa: BLE001 - the resident dispatch then runs repo-gate-hook and names its failure
            return None
        finally:
            sys.path[:] = saved
        return module


# --- the protocol ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Settings:
    """What the server reads from its environment once, at start."""

    hooks_off: bool
    debug: bool
    config: Path

    @classmethod
    def from_environment(cls) -> _Settings:
        return cls(hooks_off=bool(os.environ.get(_HOOKS_OFF_ENV)), debug=os.environ.get(_DEBUG_ENV) == "1",
                   config=claude_paths.config_dir())


class _Log:
    """The server's own stderr lines, written to a private dup of fd 2."""

    def __init__(self, fd: int, debug: bool) -> None:
        self._fd = fd
        self.debug = debug

    def line(self, text: str) -> None:
        data = (text.rstrip("\n") + "\n").encode("utf-8", "replace")
        with contextlib.suppress(OSError):
            _write_all(self._fd, data)

    def failure(self, kind: str, stage: str, detail: str = "") -> str:
        message = f"{_PREFIX}: {kind} in {stage}"
        self.line(message)
        if self.debug and detail:
            self.line(detail)
        return message


class _Channel:
    """JSON-RPC replies, one line each, to a private dup of fd 1."""

    def __init__(self, fd: int) -> None:
        self._fd = fd
        self._lock = threading.Lock()

    def send(self, message: Mapping[str, object]) -> None:
        data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        with self._lock, contextlib.suppress(OSError):
            _write_all(self._fd, data)


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


@dataclass(slots=True)
class _TooLarge:
    """A request line past MAX_REQUEST_BYTES: only its edges are kept, to find its id."""

    head: bytes
    tail: bytes

    def request_id(self) -> int | str | None:
        for pattern, text in ((_ID_AT_END, self.tail), (_ID_AT_START, self.head)):
            match = pattern.search(text)
            if match:
                with contextlib.suppress(ValueError):
                    value = json.loads(match.group(1))
                    if _is_request_id(value):
                        return value
        return None


def _lines(stream: BinaryIO) -> Iterator[bytearray | _TooLarge]:
    """Each request line without its line ending, or _TooLarge; ends at EOF (a partial last line is dropped)."""
    while True:
        line = bytearray()
        large: _TooLarge | None = None
        while True:
            piece = stream.readline(_READ_PIECE)
            if not piece:
                return
            if large is not None:
                large.tail = (large.tail + piece)[-_ID_WINDOW:]
            else:
                line += piece
                if len(line) > MAX_REQUEST_BYTES + 2:
                    large = _TooLarge(bytes(line[:_ID_WINDOW]), bytes(line[-_ID_WINDOW:]))
                    line = bytearray()
            if piece.endswith(b"\n"):
                break
        if large is not None:
            large.tail = large.tail.rstrip(b"\r\n")
            yield large
            continue
        while line[-1:] in (b"\n", b"\r"):
            del line[-1:]
        if len(line) > MAX_REQUEST_BYTES:
            yield _TooLarge(bytes(line[:_ID_WINDOW]), bytes(line[-_ID_WINDOW:]))
        elif line.strip():
            yield line


def _is_request_id(value: object) -> bool:
    return isinstance(value, str) or (isinstance(value, int) and not isinstance(value, bool))


def _result(request_id: int | str, result: Mapping[str, object]) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: int | str, code: int, message: str) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _wire_bytes(text: str) -> int:
    """The bytes ``text`` takes inside a reply line, escapes included (as _Channel encodes it)."""
    return len(json.dumps(text, ensure_ascii=False).encode("utf-8"))


def _tool_text(text: str, *, is_error: bool = False) -> dict[str, object]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


_TOOL: Final = {
    "name": TOOL_NAME,
    "description": TOOL_DESCRIPTION,
    "inputSchema": {"type": "object", "properties": {name: {"type": "string"} for name in INPUT_FIELDS}},
}


@dataclass(slots=True)
class _Server:
    """Routes each request; runs every tools/call on its own worker thread."""

    dispatcher: Dispatcher
    channel: _Channel
    log: _Log
    book: _HeartbeatBook
    settings: _Settings
    _slots: threading.BoundedSemaphore = field(default_factory=lambda: threading.BoundedSemaphore(MAX_IN_FLIGHT))
    _active: int = 0
    _exiting: bool = False
    _active_lock: threading.Lock = field(default_factory=threading.Lock)

    def serve(self, stream: BinaryIO) -> None:
        """Answer requests until stdin ends."""
        for line in _lines(stream):
            if isinstance(line, _TooLarge):
                self._too_large(line)
                continue
            try:
                message = json.loads(line)
            except ValueError as exc:
                self.log.failure(type(exc).__name__, "read")
                continue
            self._route(message)

    def _too_large(self, line: _TooLarge) -> None:
        text = self.log.failure("event too large to check", "read").replace(" in read", "")
        request_id = line.request_id()
        if request_id is not None:
            self.channel.send(_result(request_id, _tool_text(text, is_error=True)))

    def _route(self, message: object) -> None:
        if not isinstance(message, dict) or "id" not in message or not _is_request_id(message["id"]):
            return  # a notification, a response, or not a request at all
        request_id, method, params = message["id"], message.get("method"), message.get("params")
        if method == "tools/call":
            self._slots.acquire()
            threading.Thread(target=self._work, args=(request_id, params), daemon=True).start()
        elif method == "initialize":
            wanted = params.get("protocolVersion") if isinstance(params, dict) else None
            self.channel.send(_result(request_id, {
                "protocolVersion": wanted if isinstance(wanted, str) else PROTOCOL_VERSION,
                "capabilities": {"tools": {}}, "serverInfo": {"name": "bitranox-hooks", "version": "1"}}))
        elif method == "tools/list":
            self.channel.send(_result(request_id, {"tools": [_TOOL]}))
        elif method == "ping":
            self.channel.send(_result(request_id, {}))
        else:
            self.channel.send(_error(request_id, _METHOD_NOT_FOUND, f"method not found: {str(method)[:80]}"))

    def _work(self, request_id: int | str, params: object) -> None:
        with self._active_lock:
            self._active += 1
        try:
            reply, restart = self._tool_call(request_id, params)
            self.channel.send(reply)
            if restart:
                self._exit_when_idle()
        finally:
            with self._active_lock:
                self._active -= 1
            self._slots.release()

    def _parse_call(self, request_id: int | str, params: object) -> HookCallInput | dict[str, object]:
        """The call a tools/call request carries, or the reply refusing it (nothing runs for a refusal)."""
        if not isinstance(params, dict) or params.get("name") != TOOL_NAME:
            return _error(request_id, _INVALID_PARAMS, f"unknown tool; this server offers {TOOL_NAME}")
        try:
            call = HookCallInput.from_arguments(params.get("arguments"))
        except ValueError as exc:
            return _result(request_id, _tool_text(self.log.failure(type(exc).__name__, "arguments", str(exc)),
                                                  is_error=True))
        if call.hook_event_name != _SERVED_EVENT:
            refused = self.log.failure(f"only {_SERVED_EVENT} is served", "arguments").replace(" in arguments", "")
            return _result(request_id, _tool_text(refused, is_error=True))
        return call

    def _tool_call(self, request_id: int | str, params: object) -> tuple[dict[str, object], bool]:
        call = self._parse_call(request_id, params)
        if not isinstance(call, HookCallInput):
            return call, False
        if self.settings.hooks_off:
            return _result(request_id, _tool_text("{}")), False
        try:
            dispatched = self.dispatcher(call)
        # A worker thread never gets a real Ctrl-C, so every failure here answers isError.
        except BaseException as exc:  # noqa: BLE001 - see the line above
            stage = exc.stage if isinstance(exc, _StageError) else "dispatch"
            text = self.log.failure(type(exc).__name__, stage, traceback.format_exc())
            self._beat(call, HeartbeatStatus.ERROR)
            return _result(request_id, _tool_text(text, is_error=True)), False
        answer = dispatched.answer
        if self.log.debug and answer.stderr.strip():
            self.log.line(answer.stderr)
        text = answer.stdout.strip() or "{}"
        if _wire_bytes(text) > MAX_ANSWER_BYTES:
            self._beat(call, HeartbeatStatus.ERROR)
            failed = self.log.failure("answer too large to send", "answer").replace(" in answer", "")
            return _result(request_id, _tool_text(failed, is_error=True)), dispatched.restart
        self._beat(call, HeartbeatStatus.OK)
        return _result(request_id, _tool_text(text)), dispatched.restart

    def _beat(self, call: HookCallInput, status: HeartbeatStatus) -> None:
        try:
            self.book.record(call, status)
        except OSError as exc:
            self.log.failure(type(exc).__name__, "heartbeat", str(exc))

    def _exit_when_idle(self) -> None:
        """Exit after this answer, once the other calls in flight are answered (bounded).

        One worker waits; a later one that also wants the restart leaves it to that one, so the wait
        for a long gate does not fill every slot."""
        with self._active_lock:
            if self._exiting:
                return
            self._exiting = True
        deadline = time.monotonic() + _RESTART_GRACE_SECONDS
        while time.monotonic() < deadline:
            with self._active_lock:
                if self._active <= 1:
                    break
            time.sleep(0.05)
        os._exit(0)


@dataclass(frozen=True, slots=True)
class _Stdio:
    """The protocol's private fds, taken before any script can touch fd 0, 1 or 2."""

    requests: BinaryIO
    replies: int
    errors: int


def _claim_stdio() -> _Stdio:
    """Move fd 0 and fd 1 aside: fd 0 reads os.devnull, fd 1 writes to stderr (see Decisions)."""
    with contextlib.suppress(OSError, ValueError):
        sys.stdout.flush()
    requests, replies, errors = os.dup(0), os.dup(1), os.dup(2)
    devnull = os.open(os.devnull, os.O_RDONLY)
    os.dup2(devnull, 0)
    os.close(devnull)
    os.dup2(2, 1)
    return _Stdio(os.fdopen(requests, "rb"), replies, errors)


def _raise_exit(signum: int, _frame: object) -> None:
    raise SystemExit(0)


def _install_signals() -> None:
    signal.signal(signal.SIGTERM, _raise_exit)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _raise_exit)


def run_server(dispatcher: Dispatcher, *, neutral_dir: Path, on_start: Callable[[], None] | None = None,
               on_stop: Callable[[], None] | None = None) -> int:
    """Serve JSON-RPC on this process's stdio until stdin ends; ``on_start`` runs on a background thread."""
    settings = _Settings.from_environment()
    stdio = _claim_stdio()
    os.chdir(neutral_dir)
    log = _Log(stdio.errors, settings.debug)
    server = _Server(dispatcher, _Channel(stdio.replies), log, _HeartbeatBook(settings.config), settings)
    _install_signals()
    if on_start is not None and not settings.hooks_off:
        threading.Thread(target=_guarded(on_start, log), daemon=True).start()
    try:
        server.serve(stdio.requests)
    except KeyboardInterrupt:
        pass
    finally:
        if on_stop is not None:
            on_stop()
    return 0


def _guarded(step: Callable[[], None], log: _Log) -> Callable[[], None]:
    def run() -> None:
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - a failed preload leaves each script to load on first use
            log.failure(type(exc).__name__, "preload", traceback.format_exc())
    return run


def main() -> int:
    """Start the server for the hooks dir this file is in."""
    neutral = neutral_dir()
    # Before any script loads, the hooks-dir modules in sys.modules are this process's own: kept
    # resident, and a change to one of them restarts the server (see Decisions).
    dispatcher = ResidentDispatcher(neutral=neutral, keep=RESIDENT_KEEP | modules_loaded_from(_HERE))
    return run_server(dispatcher, neutral_dir=neutral, on_start=dispatcher.preload, on_stop=dispatcher.close)


if __name__ == "__main__":
    sys.exit(main())
