"""Run the hook scripts of one hook event in ONE Python process and merge their answers.

Usage (hooks.json, one registration per event that has two or more scripts):
    bash run-python.sh --hook hook_dispatch.py --event=<Event>
The scripts of <Event> are listed, in order, in dispatch.json beside this file:
    {"PostToolUse": [{"script": "validate-structured-files.py", "when": "Write|Edit"},
                     {"script": "context-watcher.py"}], ...}
The same list can be given as arguments instead (tests and benchmarks do):
    hook_dispatch.py [--when=A|B] <script>.py ...

A `when` (or `--when=A|B` before a script argument) filters that one script: it runs only when the
event's match field is exactly one of the names, the same test Claude Code applies to a matcher
written as a plain list. The match field is the one Claude Code matches a group's matcher against:
`tool_name` on the tool events, `source` on SessionStart, `trigger` on PreCompact and PostCompact.
A script with no `when` runs whenever the registration does.

Each script used to be its own registration, so one Bash tool call started 45 processes, each a
bash and a Python interpreter. On Windows a start costs about 0.3 s even after the launcher fix,
and the 45 of them saturate the CPU: the PreToolUse hooks of one Bash call took 5.9 s (median of
7, a 12-core Windows 11 VM). Run here, the same scripts took 2.4 s there, and 232 -> 159 ms on
Linux, because the interpreter starts once per group and shared modules (hook_event, shell_text,
...) are imported once instead of 41 times.

Each script runs as if it were its own process: `__name__ == "__main__"` (a fresh module that is
`sys.modules["__main__"]` while it runs), `sys.argv[0]` is the script, stdin holds the event JSON,
stdout and stderr are captured, `SystemExit` gives the exit code, and the cwd and environment are
restored afterwards. Its code comes from its `__pycache__` bytecode when that is current, written
there on first use the way an import writes it. An exception a script raises is that
script's own failure (exit 1), as it would be in a process; the other scripts still run. Only a
script inside this file's directory is run; the arguments are reduced to their file name.

The merged answer is one JSON object on stdout with exit 0, built the way Claude Code reads each
script's own answer:
- a script that exits 2 blocks: on PreToolUse the answer denies with permissionDecision "deny",
  on the events that take a top-level decision it is decision "block", and the reason is that
  script's own JSON reason or else its stderr. On PreToolUse, JSON is used rather than exit 2
  because Claude Code heads an exit-2 message with the whole hook command and shows a JSON deny's
  reason alone; on PostToolUse and Stop it heads a JSON block with the command too, which is why
  the command is kept short (see Decisions). An event with neither form (SessionStart, ...) keeps
  exit 2 and stderr.
- every refusal (a block, or a deny or block a script answers in JSON) is headed with the script
  that made it, `[bitranox: <script>.py]`: run alone, a script's exit-2 message was headed with its
  own command line, and the reader needs the name to report a false refusal or to find the guard.
- additionalContext is joined; the most restrictive permissionDecision wins (deny > ask > allow)
  with its reasons; decision "block", systemMessage, continue false and stopReason are kept.
- plain stdout of an exit-0 script becomes context only where Claude Code reads it as context
  (SessionStart, UserPromptSubmit); elsewhere it goes to stderr, which is the debug log.
- a script that fails (any exit code but 0 and 2) is named in systemMessage, so the user still
  sees it, as Claude Code's own "hook error" notice showed it for a script run alone.

BITRANOX_DISPATCH_REPORT=1 prints the per-script results as JSON instead (equivalence tests).

Decisions:
- One registration per event, its matcher the union of the names its scripts were registered
  under, and each script's own names in `--when`. A Bash call used to start five PreToolUse
  processes (the Bash group plus four single-script groups whose matchers also named Bash) and
  two PostToolUse ones; it now starts one of each. A new hook is an entry in dispatch.json under
  its event, never a new group in hooks.json. Pinned by
  tests/test_hook_dispatch.py::test_registered_groups_*,
  ::test_an_event_with_two_or_more_scripts_has_exactly_one_registration and
  tests/test_hook_registrations.py. Measured (wall time of every process an event starts, run in
  parallel as Claude Code runs them, median of 7 interleaved runs, old -> new): PreToolUse for a
  Bash `ls -la` 1249 -> 922 ms on the Windows VM and 180 -> 99 ms on Linux. The other events
  moved within the run-to-run spread (Edit, PostToolUse, UserPromptSubmit, Stop), except
  SessionStart: 734 -> 880 ms and 79 -> 109 ms, because its scripts now run one after another
  (session-start.py 241 ms and skill-listing-budget.py 124 ms in-process on Windows) where their
  processes used to overlap. A Bash call saves more than that on every call; SessionStart pays it
  once per session.
- The script list lives in dispatch.json, and the hooks.json command names only the event
  (`--event=PostToolUse`, about 110 characters). Seen live on 11.36.0 (2026-12-04): Claude Code
  heads a PostToolUse or Stop JSON block with `hook blocking error from command: "<command>"`, and
  with every script and `--when` in the command that header was about 1200 characters in front of
  the reason. Pinned by tests/test_hook_dispatch.py::test_every_registered_command_is_short and
  ::test_registered_groups_answer_as_separate_processes, which runs the registered arguments.
- Rejected: keeping the list in hooks.json (the header above), and a key of our own inside
  hooks.json, since nothing shows Claude Code accepts unknown keys there.
- A list that cannot be read (no dispatch.json, invalid JSON, no entry for the event, a malformed
  entry) or an `--event` that is not the event on stdin runs no script and says so in
  systemMessage: a registration mistake has to show. Pinned by
  tests/test_hook_dispatch.py::test_an_unusable_list_runs_nothing_and_says_so.
- Rejected: one registration per event with matcher "*". On PreToolUse every tool call would
  start a process, including Read, Grep and the other tools no hook watches. The union matcher
  keeps those at zero; PostToolUse has no matcher because context-watcher already ran on every
  tool there.
- Rejected: keeping one registration per old matcher group. Groups that share a tool each start
  their own interpreter, and on Windows the start is the dominant cost (0.3 s each).
- A `--when` that cannot be judged (a malformed value, or an event with no match field) fails
  that script (exit 1, named in systemMessage) rather than running or skipping it silently: a
  registration mistake has to show. Pinned by tests/test_hook_dispatch.py::test_when_*.
- Scripts load from bytecode: runpy compiled the source on every call, and the interpreter never
  caches a script it runs as __main__. Measured (repo-gate.py, 7 cold processes, median): compile
  97 ms against 3.5 ms from the .pyc on the Windows VM, 23 ms against 0.8 ms on Linux. Where the
  .pyc cannot be written (PYTHONDONTWRITEBYTECODE, a read-only directory) the loader compiles in
  memory, as before. Pinned by tests/test_hook_dispatch.py::test_a_script_loads_from_its_bytecode.
- Rejected: exit 2 for a block. On PreToolUse the error header would name the command, where a
  JSON deny shows only the reason.
- A refusal names its script. Measured live on 11.35.0 (a JSON deny from block-unbounded-find):
  without the label the message no longer said which guard refused. Pinned by
  tests/test_hook_dispatch.py::test_a_refusal_is_headed_with_the_script_that_made_it.
- The scripts run one after another, not in threads: they share sys.stdin/stdout, cwd and env,
  which this module swaps per script. Measured: the 41 Bash scripts take 112 ms in-process on
  Linux and 951 ms on the Windows VM, far below what the separate processes cost.
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import io
import json
import os
import re
import sys
import time
import traceback
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType, ModuleType
from typing import Final

__all__ = ["DISPATCH_LIST", "Answer", "HookRun", "listed_scripts", "main", "merge_runs", "run_script", "when_matches"]

BLOCK_RC: Final = 2
_HERE: Final = Path(__file__).resolve().parent
# Events whose plain (non-JSON) stdout Claude Code adds to the model's context.
_PLAIN_STDOUT_IS_CONTEXT: Final = frozenset({"SessionStart", "UserPromptSubmit"})
# Events that block through a top-level `decision: "block"` plus `reason`.
_TOP_LEVEL_DECISION: Final = frozenset({
    "UserPromptSubmit", "UserPromptExpansion", "PostToolUse", "PostToolUseFailure", "PostToolBatch",
    "Stop", "SubagentStop", "ConfigChange", "PreCompact",
})
_DECISION_RANK: Final = {"allow": 1, "ask": 2, "deny": 3}
_REPORT_ENV: Final = "BITRANOX_DISPATCH_REPORT"
# The payload field Claude Code matches a group's matcher against, for the events a `--when` can
# be written on. An event missing here has no such field this module knows of.
_MATCH_FIELD: Final = {
    "PreToolUse": "tool_name", "PostToolUse": "tool_name", "PostToolUseFailure": "tool_name",
    "PermissionRequest": "tool_name", "SessionStart": "source", "PreCompact": "trigger",
    "PostCompact": "trigger",
}
_WHEN: Final = "--when="
_EVENT: Final = "--event="
DISPATCH_LIST: Final = _HERE / "dispatch.json"
_ENTRY_KEYS: Final = frozenset({"script", "when"})
# A plain list of names: anything else Claude Code would read as a regex, which `--when` is not.
_WHEN_VALUE: Final = re.compile(r"[A-Za-z0-9_]+(?:\|[A-Za-z0-9_]+)*")


@dataclass(frozen=True, slots=True)
class HookRun:
    """What one script did: its exit code, its captured output and how long it took."""

    script: str
    rc: int
    stdout: str
    stderr: str
    seconds: float = 0.0


@dataclass(frozen=True, slots=True)
class Answer:
    """The dispatcher's own answer to Claude Code."""

    rc: int
    stdout: str
    stderr: str


@dataclass(slots=True)
class _Stream:
    """A text stream with a real `.buffer`, as a process's std streams have, and its bytes."""

    raw: io.BytesIO
    text: io.TextIOWrapper

    @classmethod
    def over(cls, data: bytes = b"") -> _Stream:
        raw = io.BytesIO(data)
        return cls(raw, io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=None))

    def value(self) -> str:
        self.text.flush()
        return self.raw.getvalue().decode("utf-8", errors="replace")


@contextlib.contextmanager
def _isolated(script: Path, payload: bytes) -> Iterator[tuple[_Stream, _Stream]]:
    """Give the script fresh std streams and argv; restore them, the cwd and the env afterwards."""
    saved_streams = (sys.stdin, sys.stdout, sys.stderr)
    saved_argv, saved_cwd, saved_env = list(sys.argv), os.getcwd(), dict(os.environ)
    out, err = _Stream.over(), _Stream.over()
    sys.stdin, sys.stdout, sys.stderr = _Stream.over(payload).text, out.text, err.text
    sys.argv = [str(script)]
    try:
        yield out, err
    finally:
        sys.stdin, sys.stdout, sys.stderr = saved_streams
        sys.argv = saved_argv
        with contextlib.suppress(OSError):
            os.chdir(saved_cwd)
        if os.environ != saved_env:
            os.environ.clear()
            os.environ.update(saved_env)


def _exit_code(code: object, err: io.TextIOWrapper) -> int:
    """Map a SystemExit code the way the interpreter does at process exit."""
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    err.write(f"{code}\n")
    return 1


def _code(script: Path) -> CodeType:
    """The script's code, from its `__pycache__` bytecode when that is current (see Decisions)."""
    code = importlib.machinery.SourceFileLoader("__main__", str(script)).get_code("__main__")
    if code is None:  # only a loader for a namespace or a module without code answers None
        raise ImportError(f"no code for {script.name}")
    return code


@contextlib.contextmanager
def _main_module(script: Path) -> Iterator[ModuleType]:
    """A fresh `__main__` module for the script, `sys.modules["__main__"]` while it runs.

    runpy.run_path did the same: a dataclass or a pickle in the script resolves its module through
    sys.modules, and would otherwise find the dispatcher's own __main__.
    """
    module = ModuleType("__main__")
    module.__dict__.update({"__file__": str(script), "__cached__": None, "__loader__": None,
                            "__package__": "", "__spec__": None})
    saved = sys.modules.get("__main__")
    sys.modules["__main__"] = module
    try:
        yield module
    finally:
        if saved is None:
            sys.modules.pop("__main__", None)
        else:
            sys.modules["__main__"] = saved


def run_script(script: Path, payload: bytes) -> HookRun:
    """Run one hook script in this process as if it were its own process."""
    start = time.perf_counter()
    rc = 0
    with _isolated(script, payload) as (out, err):
        try:
            with _main_module(script) as module:
                exec(_code(script), module.__dict__)  # noqa: S102 - running a hook script is this module's job; runpy did the same
        except SystemExit as exc:
            rc = _exit_code(exc.code, err.text)
        except KeyboardInterrupt:
            raise
        except BaseException:  # noqa: BLE001 - a crashing script is its own failure, as in a process
            traceback.print_exc(file=err.text)
            rc = 1
        stdout, stderr = out.value(), err.value()
    return HookRun(script.name, rc, stdout, stderr, time.perf_counter() - start)


def _missing(name: str) -> HookRun:
    return HookRun(name, 1, "", f"hook_dispatch: script not found: {name}\n")


def _resolve(name: str) -> Path | None:
    path = _HERE / Path(name).name
    return path if path.is_file() else None


def _parse_json(text: str) -> dict[str, object] | None:
    stripped = text.strip()
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return None
    try:
        value = json.loads(stripped)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _join(parts: Sequence[str]) -> str:
    return "\n\n".join(p for p in (s.strip() for s in parts) if p)


def _first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def _labelled(script: str, reason: str) -> str:
    """A refusal headed with the script that made it, so the reader can tell which guard it was."""
    text = reason.strip()
    return f"[bitranox: {script}] {text}" if text else f"[bitranox: {script}]"


@dataclass(slots=True)
class _Merged:
    """Everything collected from the scripts' answers before it becomes one answer."""

    event: str
    contexts: list[str] = field(default_factory=list)
    reasons_by_decision: dict[str, list[str]] = field(default_factory=dict)
    block_reasons: list[str] = field(default_factory=list)
    system_messages: list[str] = field(default_factory=list)
    stop_reasons: list[str] = field(default_factory=list)
    debug: list[str] = field(default_factory=list)
    keep_going: bool = True
    suppress_output: bool = False

    def add_json(self, data: dict[str, object], script: str) -> None:
        specific = data.get("hookSpecificOutput")
        if isinstance(specific, dict):
            self._add_specific(specific, script)
        if data.get("decision") == "block":
            self.block_reasons.append(_labelled(script, str(data.get("reason") or "")))
        message = data.get("systemMessage")
        if isinstance(message, str):
            self.system_messages.append(message)
        if data.get("continue") is False:
            self.keep_going = False
            self.stop_reasons.append(str(data.get("stopReason") or ""))
        if data.get("suppressOutput") is True:
            self.suppress_output = True

    def _add_specific(self, specific: dict[str, object], script: str) -> None:
        context = specific.get("additionalContext")
        if isinstance(context, str):
            self.contexts.append(context)
        decision = specific.get("permissionDecision")
        if isinstance(decision, str) and decision in _DECISION_RANK:
            reason = str(specific.get("permissionDecisionReason") or "")
            if decision == "deny":
                reason = _labelled(script, reason)
            self.reasons_by_decision.setdefault(decision, []).append(reason)

    def add_block(self, reason: str) -> None:
        """A script exited 2: record its (already labelled) reason in the form this event blocks with."""
        if self.event == "PreToolUse":
            self.reasons_by_decision.setdefault("deny", []).append(reason)
        else:
            self.block_reasons.append(reason)

    def answer(self) -> dict[str, object]:
        out: dict[str, object] = {}
        specific = self._specific()
        if specific:
            out["hookSpecificOutput"] = {"hookEventName": self.event, **specific}
        if self.block_reasons:
            out["decision"] = "block"
            out["reason"] = _join(self.block_reasons)
        if self.system_messages:
            out["systemMessage"] = _join(self.system_messages)
        if not self.keep_going:
            out["continue"] = False
            if _join(self.stop_reasons):
                out["stopReason"] = _join(self.stop_reasons)
        if self.suppress_output:
            out["suppressOutput"] = True
        return out

    def _specific(self) -> dict[str, object]:
        specific: dict[str, object] = {}
        if self.contexts:
            specific["additionalContext"] = _join(self.contexts)
        if self.reasons_by_decision:
            decision = max(self.reasons_by_decision, key=_DECISION_RANK.__getitem__)
            specific["permissionDecision"] = decision
            reason = _join(self.reasons_by_decision[decision])
            if reason:
                specific["permissionDecisionReason"] = reason
        return specific


def _block_reason(run: HookRun, data: dict[str, object] | None) -> str:
    """The message of a script that exited 2: its JSON reason when it gave one, else its stderr."""
    if data is not None:
        specific = data.get("hookSpecificOutput")
        if isinstance(specific, dict) and specific.get("permissionDecision") == "deny":
            return str(specific.get("permissionDecisionReason") or "") or run.stderr
        if data.get("decision") == "block" and data.get("reason"):
            return str(data["reason"])
    return run.stderr


def _without_decision(data: dict[str, object]) -> dict[str, object]:
    """The JSON of a script that exited 2, minus the decision fields the block already speaks for.

    Claude Code reads JSON on exit 2 too, but the block stands whatever permissionDecision says,
    and its message is already the reason taken by `_block_reason`; kept, it would appear twice.
    """
    rest = {k: v for k, v in data.items() if k not in ("decision", "reason")}
    specific = data.get("hookSpecificOutput")
    if isinstance(specific, dict):
        rest["hookSpecificOutput"] = {k: v for k, v in specific.items()
                                      if k not in ("permissionDecision", "permissionDecisionReason")}
    return rest


def _add_run(merged: _Merged, run: HookRun) -> None:
    data = _parse_json(run.stdout)
    if run.rc == BLOCK_RC:
        merged.add_block(_labelled(run.script, _block_reason(run, data)))
        if data is not None:
            merged.add_json(_without_decision(data), run.script)
        return
    if run.stderr.strip():
        merged.debug.append(f"[{run.script} rc={run.rc}] {run.stderr.strip()}")
    if run.rc != 0:
        if data is not None:
            merged.add_json(data, run.script)
            return
        merged.system_messages.append(
            f"bitranox hook {run.script} failed (exit {run.rc}): {_first_line(run.stderr)}")
        return
    if data is not None:
        merged.add_json(data, run.script)
    elif run.stdout.strip() and merged.event in _PLAIN_STDOUT_IS_CONTEXT:
        merged.contexts.append(run.stdout)
    elif run.stdout.strip():
        merged.debug.append(f"[{run.script} stdout] {run.stdout.strip()}")


def merge_runs(event: str, runs: Sequence[HookRun]) -> Answer:
    """Merge the scripts' results into the one answer Claude Code reads for the whole group."""
    blocks_by_json = event == "PreToolUse" or event in _TOP_LEVEL_DECISION
    blocking = [r for r in runs if r.rc == BLOCK_RC]
    if blocking and not blocks_by_json:
        return Answer(BLOCK_RC, "", _join([_labelled(r.script, r.stderr) for r in blocking]) + "\n")
    merged = _Merged(event)
    for run in runs:
        _add_run(merged, run)
    answer = merged.answer()
    stdout = json.dumps(answer, ensure_ascii=False) + "\n" if answer else ""
    stderr = "".join(line + "\n" for line in merged.debug)
    return Answer(0, stdout, stderr)


def _event_name(data: Mapping[str, object] | None) -> str:
    name = data.get("hook_event_name") if data else None
    return name if isinstance(name, str) else ""


def _named(argv: Sequence[str]) -> list[tuple[str, str | None]]:
    """The scripts argv names, each with the `--when=` value written just before it, or None.

    A `--when=` with no script after it (at the end, or before another `--when=`) comes back as a
    script named "" so it fails visibly.
    """
    named: list[tuple[str, str | None]] = []
    when: str | None = None
    for arg in argv:
        if arg.startswith(_WHEN):
            if when is not None:  # two filters in a row: the first one filters nothing
                named.append(("", when))
            when = arg[len(_WHEN):]
            continue
        named.append((arg, when))
        when = None
    if when is not None:
        named.append(("", when))
    return named


def when_matches(when: str, event: str, data: Mapping[str, object] | None) -> bool:
    """Whether a script filtered by ``when`` runs on this event.

    Raises:
        ValueError: ``when`` is not a plain `A|B` list, or ``event`` has no match field.

    Examples:
        >>> when_matches("Bash|PowerShell", "PreToolUse", {"tool_name": "Bash"})
        True
        >>> when_matches("Bash|PowerShell", "PreToolUse", {"tool_name": "BashOutput"})
        False
    """
    if _WHEN_VALUE.fullmatch(when) is None:
        raise ValueError(f"--when={when} is not a plain list of names (A|B)")
    field_name = _MATCH_FIELD.get(event)
    if field_name is None:
        raise ValueError(f"--when={when} on {event or 'an unnamed event'}, which has no match field")
    value = data.get(field_name) if data else None
    return isinstance(value, str) and value in when.split("|")


def _run_named(name: str, when: str | None, event: str, data: Mapping[str, object] | None,
               payload: bytes) -> HookRun | None:
    """Run one named script, or None when its `--when` leaves it out of this event."""
    if not name:
        return HookRun("hook_dispatch", 1, "", f"hook_dispatch: --when={when} has no script after it\n")
    label = Path(name).name
    if when is not None:
        try:
            if not when_matches(when, event, data):
                return None
        except ValueError as exc:
            return HookRun(label, 1, "", f"hook_dispatch: {exc}\n")
    script = _resolve(name)
    return run_script(script, payload) if script is not None else _missing(label)


def _entry(entry: object, event: str, source: str) -> tuple[str, str]:
    """One dispatch.json entry as a (script, when) pair; when is "" for a script with no filter."""
    if isinstance(entry, dict) and not set(entry) - _ENTRY_KEYS:
        script, when = entry.get("script"), entry.get("when", "")
        if isinstance(script, str) and script and isinstance(when, str) and ("when" not in entry or when):
            return script, when
    raise ValueError(f"{source} has a malformed entry under {event}: {json.dumps(entry)[:120]}")


def listed_scripts(event: str, path: Path = DISPATCH_LIST) -> list[tuple[str, str]]:
    """The (script, when) pairs dispatch.json lists for ``event``, in order; when is "" for none.

    Raises:
        ValueError: the file cannot be read or is not JSON, it lists no scripts for ``event``, or
            an entry is not {"script": <name>} with an optional non-empty "when".
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read {path.name}: {exc}") from None
    entries = data.get(event) if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{path.name} lists no scripts for {event or 'an unnamed event'}")
    return [_entry(entry, event, path.name) for entry in entries]


def _failure(message: str) -> HookRun:
    return HookRun("hook_dispatch", 1, "", f"hook_dispatch: {message}\n")


def _listed_names(args: Sequence[str], event: str) -> list[str] | HookRun:
    """The argv dispatch.json gives for `--event=X`, or the failure that stops every script."""
    listed = args[0][len(_EVENT):]
    if len(args) != 1:
        return _failure(f"--event takes no other arguments: {' '.join(args[1:])}")
    if listed != event:
        return _failure(f"registered for {listed}, called on {event or 'an unnamed event'}")
    try:
        pairs = listed_scripts(listed)
    except ValueError as exc:
        return _failure(str(exc))
    return [arg for script, when in pairs for arg in ([f"{_WHEN}{when}", script] if when else [script])]


def _report(runs: Sequence[HookRun]) -> str:
    return json.dumps([{"script": r.script, "rc": r.rc, "stdout": r.stdout, "stderr": r.stderr,
                        "ms": round(r.seconds * 1000, 1)} for r in runs], ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the scripts argv names, or dispatch.json lists, on this stdin; print the merged answer."""
    names: list[str] | HookRun = list(sys.argv[1:] if argv is None else argv)
    payload = sys.stdin.buffer.read()
    data = _parse_json(payload.decode("utf-8", errors="replace"))
    event = _event_name(data)
    if names and names[0].startswith(_EVENT):
        names = _listed_names(names, event)
    if isinstance(names, HookRun):
        runs = [names]
    else:
        runs = [run for name, when in _named(names)
                if (run := _run_named(name, when, event, data, payload)) is not None]
    if os.environ.get(_REPORT_ENV) == "1":
        sys.stdout.write(_report(runs))
        return 0
    answer = merge_runs(event, runs)
    sys.stdout.write(answer.stdout)
    sys.stderr.write(answer.stderr)
    return answer.rc


if __name__ == "__main__":
    sys.exit(main())
