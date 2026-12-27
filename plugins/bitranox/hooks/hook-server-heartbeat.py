#!/usr/bin/env python3
"""Warn once when a PreToolUse call ran without the bitranox hook server checking it.

The PreToolUse guards run in a resident MCP server (hook_server.py) that Claude Code calls as an
`mcp_tool` hook. When that server cannot start, dies mid-call or answers with an internal error,
Claude Code lets the call run unchecked (fail-open, the user's choice). This check makes that
visible: dispatched on UserPromptSubmit and on Stop, it reads the turn that just ran and adds one
systemMessage, "bitranox guards inactive: ...", naming how many calls went unchecked. Silent
otherwise, and silent whenever it cannot tell.

Evidence, per tool_use of a tool the server's hooks.json matcher sends to it (the matched set, read
from hooks.json through hook_registrations, never a second list):
- a PreToolUse `hook_non_blocking_error` attachment whose stderr is the text Claude Code writes
  for this server: `MCP server '<server>' not connected` (server never connected), or the bare
  `Connection closed` (server died mid-call, the record does not name the server);
- a PreToolUse `hook_cancelled` attachment whose `command` is `<server>/<tool>`;
- a matched call that ran, whose id is neither in the heartbeat's answered_ids nor named by a
  `hook_success` attachment for `<server>/<tool>`;
- a heartbeat whose last call ended with status error, when the turn ran a matched call.
The heartbeat is the server's per-session record, read through hook_server's own parser.

Decisions:
- The record texts are the ones the [87] spike measured (docs/plans/2026-12-05-mcp-tool-hook-spike.md,
  "Premises for [87]", item 10). Pinned by
  tests/test_hook_server_heartbeat.py::test_a_not_connected_attachment_warns_even_when_the_heartbeat_names_the_call
  and ::test_a_connection_closed_attachment_warns_when_the_plugin_has_no_other_mcp_tool_hook.
- A nameless `Connection closed` is this server's only while hooks.json registers no other
  PreToolUse mcp_tool hook: with a second one it could be that one's. Pinned by
  ::test_a_connection_closed_attachment_is_not_attributed_when_another_mcp_tool_hook_could_own_it.
  Hooks registered outside this plugin (user or project settings) are not visible here.
- A `hook_cancelled` attachment carries no stderr; it is matched by its `command`, which for an
  mcp_tool hook is `<server>/<tool>` as in the measured `hook_success` record (the cancelled shape
  itself was measured only for a command hook). Pinned by
  ::test_a_cancelled_call_to_the_server_warns_and_a_cancelled_command_hook_does_not.
- A matched call counts as checked when its id is in answered_ids OR a `hook_success` attachment
  for the server names it: answered_ids keeps only the last MAX_ANSWERED_IDS ids, and the
  transcript still shows a call the server answered before a restart. Pinned by
  ::test_a_matched_call_missing_from_answered_ids_warns,
  ::test_a_hook_success_naming_the_server_counts_as_answered_without_a_heartbeat,
  ::test_every_matched_call_answered_is_silent and
  ::test_a_server_killed_between_calls_and_restarted_is_silent.
- A call whose tool_result starts `<tool_use_error>` never ran (a validation failure fires no
  PreToolUse hook at all), so it is never reported. Pinned by
  ::test_a_call_that_failed_validation_never_ran_and_is_not_reported.
- So is a call whose tool_result starts with one of the other texts Claude Code 2.1.337 writes for
  a call that did not run (read from the CLI binary, _NOT_RUN_PREFIXES): `[Tool call skipped: `
  (three texts: the turn ended to deliver a message, the turn paused, another call's denial
  stopped the batch), `[Request interrupted by user for tool use]`, `[Tool call not run: ` and
  `[Tool call not completed: ` (four texts, an approval request left unanswered; each says the
  action did not run). Reporting them warned "did not check" for calls that never ran. Excluding
  one loses nothing: when PreToolUse did fire for it, the server's answer is in answered_ids or a
  failure attachment names it (failure attachments are counted whatever the result says), and
  when it did not fire, nothing ran. Texts that leave open whether the call ran (`[Tool call did
  not complete: `, `[Tool call interrupted: `) stay counted. Pinned by
  ::test_a_call_claude_code_records_as_not_run_is_not_reported (one case per text, string and
  list form) and ::test_a_call_that_may_have_run_is_still_reported.
- Status error is reported only for a turn that ran a matched call, and once per heartbeat write
  (keyed by its at_epoch): the status is the server's last outcome, not this turn's. Pinned by
  ::test_a_heartbeat_with_status_error_warns, ::test_no_matched_call_since_the_last_prompt_is_silent
  and ::test_a_status_error_is_reported_once.
- The turn is read backwards from EOF in READ_BLOCK pieces to the last typed prompt
  (transcript_turns.human_text, only a `user` record: a prompt queued mid-turn does not start a
  turn). A typed prompt with no assistant record after it is the prompt being submitted now, so
  the reader goes on to the one before. With no typed prompt in the file (a headless run) the turn
  starts at the top. Pinned by ::test_no_matched_call_since_the_last_prompt_is_silent,
  ::test_the_new_prompt_already_on_disk_does_not_hide_the_turn_before_it and
  ::test_a_prompt_queued_mid_turn_does_not_cut_the_turn.
- The main transcript is read at most TRANSCRIPT_BYTE_CAP bytes. When the cap runs out before the
  turn's prompt (a long autonomous turn), the records already read are the turn's newest ones,
  each read with every record after it, and they are reported as usual; reported.json keeps a
  call reported at Stop out of the next prompt's check, which reads the same part again. Calls
  in the part not read go unreported: fail-open stays visible for the newest 16 MiB, not for the
  whole turn. Pinned by
  ::test_a_failure_record_past_the_byte_cap_warns_at_turn_end_and_the_next_prompt_stays_silent,
  ::test_a_50_mb_transcript_is_read_in_bounded_time_and_memory and
  ::test_a_single_50_mb_line_is_read_in_bounded_memory (both also pin the time and memory bound).
- Rejected: staying silent when the cap runs out (the earlier rule, "not known = silent"): it hid
  exactly the long autonomous turn the Stop check exists for, even when the failure record was in
  the bytes that were read.
- With the cap reached, the subagent window starts at the oldest timestamp among the main records
  read, not at the unknown prompt: a subagent file last changed before it, and subagent records
  older than it, belong to the unread part of this turn or to an earlier turn. Reading every
  subagent file instead would report calls of earlier turns that answered_ids no longer holds.
  With no timestamp among the records read, every file is read (window start unknown), within
  SUBAGENT_BYTE_CAP. Pinned by ::test_past_the_byte_cap_subagents_are_read_from_the_oldest_main_record_read.
- Subagents write their calls and hook records to their own transcripts,
  `<transcript minus .jsonl>/subagents/agent-<id>.jsonl` or `.../subagents/workflows/<wf>/agent-<id>.jsonl`
  (both measured). Files changed since the turn's prompt are read, newest first, records older than
  the prompt skipped, all of them sharing SUBAGENT_BYTE_CAP; a file cut by that cap still
  contributes its tail, since every record after a call is read with it. Pinned by
  ::test_an_unanswered_bash_call_in_a_subagent_of_this_turn_warns and
  ::test_a_subagent_call_from_an_earlier_turn_is_silent.
- Each unchecked call (and each status-error heartbeat) is reported once: the reported keys are
  kept in `<session>.reported.json` beside the heartbeat, the last MAX_REPORTED of them, so the
  next prompt after a Stop that warned stays silent. Pinned by
  ::test_a_call_the_stop_check_reported_is_not_reported_again_on_the_next_prompt and
  ::test_the_reported_record_is_bounded_and_keeps_the_newest_keys.
- When the heartbeat directory cannot be written (read-only, full, or a file in its place), the
  server can record no answer there, so a call it denied (a deny leaves no `hook_success` record)
  looked unchecked and was warned about on every prompt, since reported.json could not be written
  either. The check learns this when its own reported.json write fails, on a turn that has
  something to report: it then reports only the calls a failure record names (they need no
  heartbeat) and says once per session "bitranox guards state unknown: the directory <dir> cannot
  be written (<type>) ...", instead of "did not check". Its records then go to a per-user
  fallback directory in the temp dir (fallback_dir): the reported keys as
  `<session>.reported.json` and the once-per-session marker `<session>.unwritable`. The silent
  path reads no fallback file. Pinned by
  ::test_an_unwritable_heartbeat_dir_is_named_once_per_session_instead_of_a_did_not_check_warning
  and ::test_an_unwritable_heartbeat_dir_still_reports_a_failure_record_once.
- Rejected for that case: the server recording its write failure for the check to read (it would
  need a second writable place shared by two processes; the check's own failed write is the same
  evidence, measured where the warning is decided), and an os.access test (it says writable for a
  full disk).
- A hook never wedges a turn: every read failure (missing, unreadable or odd transcript, hooks.json,
  heartbeat) answers silence, and main() exits 0. Pinned by ::test_an_unreadable_transcript_is_silent
  and ::test_main_is_silent_on_input_it_cannot_read.
- A session_id that is not a plain name builds no path (hook_server.heartbeat_path decides). Pinned
  by ::test_a_session_id_that_is_not_a_plain_name_builds_no_path.
- Files in the heartbeat directory older than PRUNE_AFTER_SECONDS (7 days) are deleted on every run;
  the server rewrites a live session's heartbeat on each call. Pinned by
  ::test_heartbeat_files_older_than_7_days_are_pruned.
- hook_server is imported inside check() (_import_hook_server), never at module top, and
  hook_registrations no longer imports it: a hook_server.py that is missing or fails to import
  (any Exception, SyntaxError included) means the server cannot start, and a top-level import made
  the check itself crash, so every prompt showed "bitranox hook hook-server-heartbeat.py failed
  (exit 1): Traceback ..." instead of the warning. Now the check answers "bitranox guards inactive:
  the hook server module hook_server.py cannot be loaded (<exception type>) ...", naming the type,
  never the traceback, and stays silent when hooks.json routes no PreToolUse call to the server.
  The per-prompt cost did not move (script time median 12.9-13.0 ms before, 13.1-13.3 ms after,
  three interleaved runs of 30-40 rounds, ranges overlapping). Pinned by
  ::test_a_hook_server_module_that_cannot_be_loaded_warns_once_per_session (SyntaxError,
  RuntimeError, ModuleNotFoundError, file missing; through hook_dispatch.py, as Claude Code runs it)
  and ::test_a_broken_hook_server_module_is_silent_when_hooks_json_routes_nothing_to_a_server.
- That warning is shown once per session through its own marker, `<sha256(session_id)[:32]>.unloadable`
  in state_dir, created with an exclusive open: the reported record's path and writer come from
  hook_server, which is exactly what failed. A hash, because the plain-name rule for a session id
  lives in hook_server too; the 7-day prune removes markers with the rest, so a session idle longer
  than that is warned again. Pinned by the first test above (the second event of the session is
  silent, another session warns).
- state_dir repeats hook_server.heartbeat_dir so the prune and the marker work without hook_server;
  the two are pinned equal by ::test_the_state_dir_the_check_prunes_is_the_servers_heartbeat_dir.
- Rejected: reporting a broken hook_server only when the turn ran a matched call (the server cannot
  start at all, so every guard is off from the first call, and the next prompt is the first chance
  to say so).
- Registered in dispatch.json on UserPromptSubmit AND Stop (user decision 2026-12-06), so a long
  autonomous turn or a `-p` run shows the warning at its end. Pinned by
  ::test_the_check_is_dispatched_on_user_prompt_submit_and_on_stop.
- Rejected: a timestamp-only check of the heartbeat (a server killed BETWEEN calls is restarted by
  the next call and misses nothing, so a gap in time is no evidence), and reading the whole
  transcript (unbounded time and memory on a long session).
"""

from __future__ import annotations

import contextlib
import enum
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, Final, TextIO

import claude_paths
from hook_event import parse_hook_event
from hook_registrations import HOOKS_JSON, TOOL_NAME, McpToolHook, mcp_tool_hooks
from lazy_load import lazy_module
from transcript_turns import human_text

if TYPE_CHECKING:
    import tempfile
else:
    tempfile = lazy_module("tempfile")

if TYPE_CHECKING:
    import hook_server  # imported by _import_hook_server at run time (see Decisions)

__all__ = ["HOOKS_JSON", "MAX_REPORTED", "PRUNE_AFTER_SECONDS", "READ_BLOCK", "SUBAGENT_BYTE_CAP",
           "TRANSCRIPT_BYTE_CAP", "Reported", "check", "fallback_dir", "main", "prune", "state_dir"]

READ_BLOCK: Final = 1024 * 1024
TRANSCRIPT_BYTE_CAP: Final = 16 * 1024 * 1024
SUBAGENT_BYTE_CAP: Final = 16 * 1024 * 1024
PRUNE_AFTER_SECONDS: Final = 7 * 24 * 3600
MAX_REPORTED: Final = 1000
REPORTED_VERSION: Final = 1
_REPORTED_SUFFIX: Final = ".reported.json"
_UNLOADABLE_SUFFIX: Final = ".unloadable"
_UNWRITABLE_SUFFIX: Final = ".unwritable"
_CONNECTION_CLOSED: Final = "Connection closed"
_TOOL_USE_ERROR: Final = "<tool_use_error>"
# The starts of the tool_result texts Claude Code 2.1.337 writes for a call that did not run
# (read from the CLI binary; the full texts are in the tests). See Decisions.
_NOT_RUN_PREFIXES: Final = (
    _TOOL_USE_ERROR,
    "[Tool call skipped: ",
    "[Request interrupted by user for tool use]",
    "[Tool call not run: ",
    "[Tool call not completed: ",
)
_PRE_TOOL_USE: Final = "PreToolUse"


class _Attachment(enum.StrEnum):
    """The hook attachment types this check reads."""

    SUCCESS = "hook_success"
    NON_BLOCKING_ERROR = "hook_non_blocking_error"
    CANCELLED = "hook_cancelled"


@dataclass(frozen=True, slots=True)
class Reported:
    """The keys already reported for one session, oldest first."""

    keys: tuple[str, ...]

    def to_json(self) -> str:
        return json.dumps({"version": REPORTED_VERSION, "keys": list(self.keys)}) + "\n"

    @classmethod
    def parse(cls, text: str) -> Reported | None:
        """The record, or None for anything of another shape.

        Examples:
            >>> Reported.parse(Reported(("a",)).to_json())
            Reported(keys=('a',))
            >>> Reported.parse('{"version": 1, "keys": [1]}') is None
            True
        """
        try:
            data = json.loads(text)
        except ValueError:
            return None
        if not isinstance(data, dict) or data.get("version") != REPORTED_VERSION:
            return None
        keys = data.get("keys")
        if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
            return None
        return cls(tuple(keys))

    def adding(self, new: list[str]) -> Reported:
        """This record with ``new`` appended, keeping the last MAX_REPORTED keys."""
        return Reported((*self.keys, *new)[-MAX_REPORTED:])


@dataclass(frozen=True, slots=True)
class _Server:
    """The server this plugin's PreToolUse mcp_tool hook calls, and what hooks.json says around it."""

    hooks: tuple[McpToolHook, ...]
    alone: bool  # no other PreToolUse mcp_tool hook could own a nameless failure record

    @property
    def names(self) -> frozenset[str]:
        return frozenset(hook.server for hook in self.hooks)

    @property
    def commands(self) -> frozenset[str]:
        return frozenset(f"{hook.server}/{hook.tool}" for hook in self.hooks)

    def matches(self, tool_name: str) -> bool:
        return any(hook.matches(tool_name) for hook in self.hooks)

    @classmethod
    def from_hooks(cls, hooks: list[McpToolHook]) -> _Server:
        pre = [hook for hook in hooks if hook.event == _PRE_TOOL_USE]
        ours = tuple(hook for hook in pre if hook.tool == TOOL_NAME)
        return cls(ours, alone=len(pre) == len(ours) and len({hook.server for hook in ours}) == 1)


@dataclass(slots=True)
class _Turn:
    """What the records of one turn show; filled while reading backwards."""

    calls: dict[str, str] = field(default_factory=dict)  # matched tool_use id -> tool name
    not_run: set[str] = field(default_factory=set)  # ids whose result says the call did not run
    answered: set[str] = field(default_factory=set)  # ids a hook_success for the server names
    failed: dict[str, str] = field(default_factory=dict)  # ids a failure record names -> tool name

    def ran(self) -> dict[str, str]:
        return {tid: name for tid, name in self.calls.items() if tid not in self.not_run}


@dataclass(frozen=True, slots=True)
class _Window:
    """Where the turn starts: the epoch of its prompt (None: unknown, read everything)."""

    start: float | None


class _CapReached(Exception):
    """The byte budget ran out before the reader found what it was looking for."""


@dataclass(slots=True)
class _Budget:
    left: int


# --- reading backwards ---------------------------------------------------------------------------


def _lines_backward(path: Path, budget: _Budget) -> Iterator[bytes]:
    """The lines of ``path`` from the last to the first, reading at most ``budget.left`` bytes.

    Raises:
        OSError: the file could not be read.
        _CapReached: the budget ran out before the start of the file.
    """
    with path.open("rb") as handle:
        position = handle.seek(0, os.SEEK_END)
        partial: list[bytes] = []  # pieces of the line cut by the last read, last piece first
        while position > 0:
            size = min(READ_BLOCK, position, budget.left)
            if size <= 0:
                raise _CapReached
            position -= size
            budget.left -= size
            handle.seek(position)
            block = handle.read(size)
            cut = block.rfind(b"\n")
            if cut < 0:
                partial.append(block)
                continue
            tail = b"".join([block[cut + 1:], *reversed(partial)])
            if tail.strip():
                yield tail
            lines = block[:cut].split(b"\n")
            partial = [lines[0]]
            yield from (line for line in reversed(lines[1:]) if line.strip())
        head = b"".join(reversed(partial))
        if head.strip():
            yield head


def _records_backward(path: Path, budget: _Budget) -> Iterator[dict[str, object]]:
    for line in _lines_backward(path, budget):
        try:
            record = json.loads(line)
        except ValueError:
            continue  # a line still being written, or not JSON
        if isinstance(record, dict):
            yield record


# --- one record ----------------------------------------------------------------------------------


def _blocks(record: dict[str, object]) -> list[dict[str, object]]:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def _result_text(block: dict[str, object]) -> str:
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    return ""


def _epoch(record: dict[str, object]) -> float | None:
    stamp = record.get("timestamp")
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return None


def _hook_failed(attachment: dict[str, object], server: _Server) -> bool:
    kind = attachment.get("type")
    if kind == _Attachment.CANCELLED:
        return attachment.get("command") in server.commands
    if kind != _Attachment.NON_BLOCKING_ERROR:
        return False
    stderr = attachment.get("stderr")
    if stderr == _CONNECTION_CLOSED:
        return server.alone and "command" not in attachment
    return any(stderr == f"MCP server '{name}' not connected" for name in server.names)


def _note_attachment(attachment: dict[str, object], server: _Server, turn: _Turn) -> None:
    tid = attachment.get("toolUseID")
    if attachment.get("hookEvent") != _PRE_TOOL_USE or not isinstance(tid, str):
        return
    if attachment.get("type") == _Attachment.SUCCESS:
        if attachment.get("command") in server.commands:
            turn.answered.add(tid)
    elif _hook_failed(attachment, server):
        hook_name = str(attachment.get("hookName") or "")
        turn.failed[tid] = hook_name.removeprefix(_PRE_TOOL_USE + ":") or "?"


def _note(record: dict[str, object], server: _Server, turn: _Turn) -> None:
    """Add what ``record`` shows about the server's calls to ``turn``."""
    kind = record.get("type")
    if kind == "attachment":
        attachment = record.get("attachment")
        if isinstance(attachment, dict):
            _note_attachment(attachment, server, turn)
        return
    for block in _blocks(record):
        if kind == "assistant" and block.get("type") == "tool_use":
            tid, name = block.get("id"), block.get("name")
            if isinstance(tid, str) and isinstance(name, str) and server.matches(name):
                turn.calls[tid] = name
        elif kind == "user" and block.get("type") == "tool_result":
            tid = block.get("tool_use_id")
            if isinstance(tid, str) and _result_text(block).lstrip().startswith(_NOT_RUN_PREFIXES):
                turn.not_run.add(tid)


# --- the turn ------------------------------------------------------------------------------------


@dataclass(slots=True)
class _MainScan:
    """Where the backwards read of the main transcript stands."""

    server: _Server
    turn: _Turn
    seen_assistant: bool = False
    skipped_current: bool = False
    oldest: float | None = None  # the earliest timestamp of a record noted so far

    def take(self, record: dict[str, object]) -> _Window | None:
        """Note one record; the turn's window when ``record`` is the prompt that starts it."""
        if record.get("type") == "user" and human_text(record):
            if self.seen_assistant or self.skipped_current:
                return _Window(_epoch(record))
            self.skipped_current = True  # the prompt being submitted now: its turn has not run
            return None
        self.seen_assistant = self.seen_assistant or record.get("type") == "assistant"
        stamp = _epoch(record)
        if stamp is not None:
            self.oldest = stamp if self.oldest is None else min(self.oldest, stamp)
        _note(record, self.server, self.turn)
        return None


def _read_main(path: Path, server: _Server, turn: _Turn) -> _Window:
    """Read the main transcript back to the turn's prompt; the window it found.

    When TRANSCRIPT_BYTE_CAP runs out before the prompt, what was read stays in ``turn`` (the
    turn's newest records, each with every record after it) and the window starts at the oldest
    timestamp read (see Decisions).

    Raises:
        OSError: the transcript could not be read.
    """
    scan = _MainScan(server, turn)
    try:
        for record in _records_backward(path, _Budget(TRANSCRIPT_BYTE_CAP)):
            window = scan.take(record)
            if window is not None:
                return window
    except _CapReached:
        return _Window(scan.oldest)
    return _Window(None)


def _subagent_files(transcript: Path, window: _Window) -> list[Path]:
    root = transcript.with_suffix("") / "subagents"
    found: list[tuple[float, Path]] = []
    for candidate in [*root.glob("agent-*.jsonl"), *root.glob("workflows/*/agent-*.jsonl")]:
        try:
            changed = candidate.stat().st_mtime
        except OSError:
            continue
        if window.start is None or changed >= window.start:
            found.append((changed, candidate))
    return [path for _changed, path in sorted(found, reverse=True)]


def _read_subagents(transcript: Path, window: _Window, server: _Server, turn: _Turn) -> None:
    budget = _Budget(SUBAGENT_BYTE_CAP)
    for path in _subagent_files(transcript, window):
        try:
            for record in _records_backward(path, budget):
                stamp = _epoch(record)
                if window.start is not None and stamp is not None and stamp < window.start:
                    break
                _note(record, server, turn)
        except (OSError, _CapReached):
            continue  # what was read is the file's newest records, each with what came after it


# --- the verdict ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Finding:
    calls: dict[str, str]  # unchecked tool_use id -> tool name
    status_error: str | None  # the key of a status-error heartbeat

    def keys(self) -> list[str]:
        return [*self.calls, *([self.status_error] if self.status_error else [])]

    def without(self, reported: Reported) -> _Finding:
        done = set(reported.keys)
        return _Finding({tid: name for tid, name in self.calls.items() if tid not in done},
                        self.status_error if self.status_error not in done else None)

    def only_failed(self, turn: _Turn) -> _Finding:
        """The calls a failure record names; what needs no heartbeat to judge."""
        return _Finding({tid: name for tid, name in self.calls.items() if tid in turn.failed}, None)


def _heartbeat(session_id: str, config: Path) -> hook_server.Heartbeat | None:
    path = hook_server.heartbeat_path(session_id, config)
    if path is None:
        return None
    try:
        return hook_server.parse_heartbeat(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


def _finding(turn: _Turn, beat: hook_server.Heartbeat | None) -> _Finding:
    answered = set(beat.answered_ids if beat else ()) | turn.answered
    ran = turn.ran()
    calls = {tid: name for tid, name in ran.items() if tid not in answered}
    calls.update(turn.failed)
    error = None
    if ran and beat is not None and beat.status is hook_server.HeartbeatStatus.ERROR:
        error = f"status-error@{beat.at_epoch!r}"
    return _Finding(calls, error)


def _message(finding: _Finding, server: _Server) -> str:
    names = ", ".join(sorted(server.names))
    parts = []
    if finding.calls:
        tally = ", ".join(f"{name} x{count}" for name, count in sorted(Counter(finding.calls.values()).items()))
        parts.append(f"the hook server {names} did not check {len(finding.calls)} tool call(s) ({tally}), "
                     "which ran without the bitranox PreToolUse guards.")
    if finding.status_error:
        parts.append(f"the hook server {names} answered its last call with an internal error.")
    return ("bitranox guards inactive: " + " Also ".join(parts) + " Check its state with /mcp; started with "
            f"claude --debug, its errors are in the debug log as 'MCP server \"{names}\" Server stderr'.")


def _unwritable_text(directory: Path, error: OSError) -> str:
    return (f"the directory {directory} cannot be written ({type(error).__name__}), so the hook server "
            "cannot record which tool calls it checked and this check cannot tell checked calls from "
            "unchecked ones. Make that directory writable or free disk space; the guards themselves still run.")


def _reported_path(session_id: str, config: Path) -> Path | None:
    beat = hook_server.heartbeat_path(session_id, config)
    return None if beat is None else beat.with_name(session_id + _REPORTED_SUFFIX)


def _read_reported(path: Path) -> Reported:
    try:
        return Reported.parse(path.read_text(encoding="utf-8")) or Reported(())
    except (OSError, UnicodeDecodeError):
        return Reported(())


def fallback_dir() -> Path:
    """Where the check keeps its own records when the heartbeat directory cannot be written.

    Per user: the temp dir is shared on Linux and macOS, and another user's directory of the same
    name would refuse every write.
    """
    user = str(os.getuid()) if hasattr(os, "getuid") else "user"
    return Path(tempfile.gettempdir()) / f"bitranox-hook-server-{user}"


def _session_key(session_id: str) -> str:
    """A file name for ``session_id`` that needs no plain-name rule (that rule lives in hook_server)."""
    import hashlib  # noqa: PLC0415 - only this failure branch needs it; at module top it cost ~1.5 ms per prompt

    return hashlib.sha256(session_id.encode("utf-8", "surrogatepass")).hexdigest()[:32]


def _create_marker(marker: Path, text: str) -> bool:
    """Create ``marker`` exclusively; False when it already existed (the message was shown before)."""
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        with marker.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except FileExistsError:
        return False
    except OSError:
        pass  # the message still shows; it may show again next time
    return True


def state_dir(config: Path) -> Path:
    """The directory of the server's heartbeats and of this check's own records, under ``config``.

    The same path as hook_server.heartbeat_dir, kept here so the check can prune and mark it when
    hook_server cannot be imported (pinned equal by a test).

    Examples:
        >>> state_dir(Path("cfg")).as_posix()
        'cfg/bitranox/hook-server'
    """
    return config / "bitranox" / "hook-server"


def prune(directory: Path, now: float) -> None:
    """Delete the regular files in ``directory`` last changed more than PRUNE_AFTER_SECONDS ago."""
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return
    for entry in entries:
        try:
            stale = now - entry.stat(follow_symlinks=False).st_mtime > PRUNE_AFTER_SECONDS
            if stale and entry.is_file(follow_symlinks=False):
                os.unlink(entry.path)
        except OSError:
            continue


def _read_turn(transcript: Path, server: _Server) -> _Turn | None:
    turn = _Turn()
    try:
        window = _read_main(transcript, server, turn)
    except OSError:
        return None
    _read_subagents(transcript, window, server, turn)
    return turn


def _import_hook_server() -> Exception | None:
    """Import hook_server into this module's namespace; the exception when it cannot be loaded."""
    global hook_server  # noqa: PLW0603 - bound here, not at module top, so a broken module cannot crash the check
    try:
        import hook_server  # noqa: PLC0415 - the module may be broken or missing; the check must survive it and say so
    except Exception as exc:  # noqa: BLE001 - any failure to load it (SyntaxError included) means the server cannot start
        return exc
    return None


def _unloadable(error: Exception, session_id: str, config: Path, hooks_json: Path) -> str | None:
    """The warning that hook_server cannot be loaded, once per session; None when already shown or moot."""
    server = _load_server(hooks_json)
    if server is None or not session_id:
        return None
    marker = state_dir(config) / (_session_key(session_id) + _UNLOADABLE_SUFFIX)
    if not _create_marker(marker, type(error).__name__ + "\n"):
        return None
    joined = ", ".join(sorted(server.names))
    return (f"bitranox guards inactive: the hook server module hook_server.py cannot be loaded "
            f"({type(error).__name__}), so the hook server {joined} cannot start and tool calls run "
            "without the bitranox PreToolUse guards. Update or reinstall the bitranox plugin; started "
            f"with claude --debug, the error is in the debug log as 'MCP server \"{joined}\" Server stderr'.")


def _load_server(hooks_json: Path) -> _Server | None:
    try:
        server = _Server.from_hooks(mcp_tool_hooks(hooks_json))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return server if server.hooks else None


def check(event: object, *, hooks_json: Path = HOOKS_JSON, config: Path | None = None,
          now: float | None = None, fallback: Path | None = None) -> str | None:
    """The systemMessage for the calls of this turn the hook server did not check, or None.

    ``event`` is the hook's stdin event (UserPromptSubmit or Stop). A call reported here is recorded
    and never reported again.
    """
    config = config or claude_paths.config_dir()
    prune(state_dir(config), time.time() if now is None else now)
    parsed = parse_hook_event(event) or {}
    session_id, transcript = parsed.get("session_id", ""), parsed.get("transcript_path", "")
    error = _import_hook_server()
    if error is not None:
        return _unloadable(error, session_id, config, hooks_json)
    reported_path = _reported_path(session_id, config) if session_id else None
    server = _load_server(hooks_json)
    if reported_path is None or not transcript or server is None:
        return None
    turn = _read_turn(Path(transcript), server)
    if turn is None:
        return None
    reported = _read_reported(reported_path)
    fresh = _finding(turn, _heartbeat(session_id, config)).without(reported)
    if not fresh.keys():
        return None
    # Only a turn with something to report reads the spare record (see Decisions): the silent path
    # stays as cheap as before.
    spare = (fallback or fallback_dir()) / (session_id + _REPORTED_SUFFIX)  # a plain name: reported_path is set
    reported = reported.adding(list(_read_reported(spare).keys))
    fresh = fresh.without(reported)
    if not fresh.keys():
        return None
    try:
        hook_server.write_atomically(reported_path, reported.adding(fresh.keys()).to_json())
    except OSError as exc:
        return _unwritable(fresh.only_failed(turn), server, exc, reported_path.parent, spare,
                           reported.adding(fresh.keys()))
    return _message(fresh, server)


def _unwritable(failed: _Finding, server: _Server, error: OSError, directory: Path, spare: Path,
                reported: Reported) -> str | None:
    """The message when the heartbeat directory cannot be written (see Decisions)."""
    prune(spare.parent, time.time())
    with contextlib.suppress(OSError):
        hook_server.write_atomically(spare, reported.to_json())
    marker = spare.with_name(spare.name.removesuffix(_REPORTED_SUFFIX) + _UNWRITABLE_SUFFIX)
    notice = _create_marker(marker, type(error).__name__ + "\n")
    text = _unwritable_text(directory, error)
    if failed.calls:
        return _message(failed, server) + (" Also, " + text if notice else "")
    return "bitranox guards state unknown: " + text if notice else None


def main(*, stdin: BinaryIO | None = None, stdout: TextIO | None = None, hooks_json: Path = HOOKS_JSON) -> int:
    """Read the hook event, print one systemMessage when calls went unchecked; always exit 0."""
    source = stdin if stdin is not None else sys.stdin.buffer
    sink = stdout if stdout is not None else sys.stdout
    try:
        event = json.loads(source.read() or b"null")
    except ValueError:
        return 0
    message = check(event, hooks_json=hooks_json)
    if message:
        sink.write(json.dumps({"systemMessage": message}) + "\n")
    return 0


def _guarded(entry: Callable[[], int]) -> int:
    try:
        return entry()
    except Exception:  # noqa: BLE001 - a broken check must never wedge a turn
        return 0


if __name__ == "__main__":
    sys.exit(_guarded(main))
