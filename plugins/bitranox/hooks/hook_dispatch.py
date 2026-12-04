"""Run the hook scripts of one matcher group in ONE Python process and merge their answers.

Usage (hooks.json, one registration per matcher group of two or more scripts):
    bash run-python.sh --hook hook_dispatch.py ${CLAUDE_PLUGIN_ROOT}/hooks/<script>.py ...

Each script used to be its own registration, so one Bash tool call started 45 processes, each a
bash and a Python interpreter. On Windows a start costs about 0.3 s even after the launcher fix,
and the 45 of them saturate the CPU: the PreToolUse hooks of one Bash call took 5.9 s (median of
7, a 12-core Windows 11 VM). Run here, the same scripts took 2.4 s there, and 232 -> 159 ms on
Linux, because the interpreter starts once per group and shared modules (hook_event, shell_text,
...) are imported once instead of 41 times.

Each script runs as if it were its own process: `__name__ == "__main__"`, `sys.argv[0]` is the
script, stdin holds the event JSON, stdout and stderr are captured, `SystemExit` gives the exit
code, and the cwd and environment are restored afterwards. An exception a script raises is that
script's own failure (exit 1), as it would be in a process; the other scripts still run. Only a
script inside this file's directory is run; the arguments are reduced to their file name.

The merged answer is one JSON object on stdout with exit 0, built the way Claude Code reads each
script's own answer:
- a script that exits 2 blocks: on PreToolUse the answer denies with permissionDecision "deny",
  on the events that take a top-level decision it is decision "block", and the reason is that
  script's own JSON reason or else its stderr. JSON is used rather than exit 2 because Claude Code
  heads an exit-2 message with the whole hook command, which here would name every script of the
  group. An event with neither form (SessionStart, ...) keeps exit 2 and stderr.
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
- One registration per existing matcher group, scripts passed as arguments: every matcher stays
  as it was, hooks.json stays the one list of what runs where, and groups matching the same tool
  still run in parallel. Pinned by tests/test_hook_dispatch.py::test_registered_groups_*.
- Rejected: one registration per event with matcher "*" and the matching done here. Every tool
  call would start a process, including the tools no hook watches today.
- Rejected: exit 2 for a block. See above: the error header would list the whole group.
- A refusal names its script. Measured live on 11.35.0 (a JSON deny from block-unbounded-find):
  without the label the message no longer said which guard refused. Pinned by
  tests/test_hook_dispatch.py::test_a_refusal_is_headed_with_the_script_that_made_it.
- The scripts run one after another, not in threads: they share sys.stdin/stdout, cwd and env,
  which this module swaps per script. Measured: the 41 Bash scripts take 112 ms in-process on
  Linux and 951 ms on the Windows VM, far below what the separate processes cost.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import runpy
import sys
import time
import traceback
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

__all__ = ["HookRun", "Answer", "merge_runs", "run_script", "main"]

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


def run_script(script: Path, payload: bytes) -> HookRun:
    """Run one hook script in this process as if it were its own process."""
    start = time.perf_counter()
    rc = 0
    with _isolated(script, payload) as (out, err):
        try:
            runpy.run_path(str(script), run_name="__main__")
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


def _event_name(payload: bytes) -> str:
    data = _parse_json(payload.decode("utf-8", errors="replace"))
    name = data.get("hook_event_name") if data else None
    return name if isinstance(name, str) else ""


def _report(runs: Sequence[HookRun]) -> str:
    return json.dumps([{"script": r.script, "rc": r.rc, "stdout": r.stdout, "stderr": r.stderr,
                        "ms": round(r.seconds * 1000, 1)} for r in runs], ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Run every script named in argv against this process's stdin and print the merged answer."""
    names = list(sys.argv[1:] if argv is None else argv)
    payload = sys.stdin.buffer.read()
    runs = []
    for name in names:
        script = _resolve(name)
        runs.append(run_script(script, payload) if script is not None else _missing(name))
    if os.environ.get(_REPORT_ENV) == "1":
        sys.stdout.write(_report(runs))
        return 0
    answer = merge_runs(_event_name(payload), runs)
    sys.stdout.write(answer.stdout)
    sys.stderr.write(answer.stderr)
    return answer.rc


if __name__ == "__main__":
    sys.exit(main())
