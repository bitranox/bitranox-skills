# /// script
# requires-python = ">=3.14"
# dependencies = ["pydantic-core"]
# ///
"""Replay every real Bash command in a Claude Code transcript corpus through a guard predicate,
and report BOTH how often it fires and how often it was RIGHT.

Why: a PreToolUse guard is written against the shapes its author thought of, and its unit tests
prove exactly that - it fires on the hazard and stays quiet on the counter-examples someone
imagined. Neither says whether it is QUIET in the wild, and neither says whether the times it
speaks are times worth speaking. Both have been measured wrong here on shipped hooks: one arm
fired on 7.8% of 60,517 real commands because routine nested-sub-repo work is structurally
identical to the hazard, and a later version was checked only for its RATE, leaving 131 of 344
firings with nothing to warn about.

So this reports rate and PRECISION as separate numbers, because the first does not answer the
second. Precision here means: of the calls the guard would have spoken on, how many were actually
refused by a gate - the only ones where speaking earlier would have saved anybody anything.

The cwd is not optional. A guard that resolves paths answers differently per session directory, so
a replay that drops it measures a different question than the one the guard is asked at runtime.
Each call is replayed with the cwd its record carries.

A predicate's SECOND argument is filled by the NAME of its second parameter, never by arity: name
it `cwd` to receive the call's directory, or `tool_name` to receive the tool being replayed. Any
other name is left at its default. A KEYWORD-ONLY parameter with one of those names is filled by
keyword, so `notice(command, *, cwd=None)` is measured on the reading production gives it. Arity alone once handed a CWD to a `notice(command, tool_name)`
hook, which did not crash - it measured a reading production never uses and reported a rate for it.
The report's `forwarded_second_arg` states which one a run actually used.

READ THE PRECISION FIGURE FOR WHAT IT ASKS. It answers one question: of the calls this guard would
have spoken on, how many did a GATE actually refuse? That is the right question for a guard whose
whole point is a command that cannot succeed as written, and the WRONG question for one whose
hazard is something else - a warning about a plausible-but-wrong result is never followed by a
block, so it scores 0% here while being perfectly useful. A 0% is a prompt to ask what this
guard's hazard actually looks like in the record, not a verdict. For those, use `--sample` and
read the firings.

The RATE, by contrast, means the same thing for every guard: how much of ordinary work it speaks
on. That is the number that decides whether people start ignoring the channel.

Run:
  `uv run scripts/guard_replay.py --module ../../hooks/my-guard.py`
  `uv run scripts/guard_replay.py --module ../../hooks/my-guard.py --func notice --sample 5 --json`
  `uv run scripts/guard_replay.py --module g.py --root ~/.claude/projects --tool Bash`

Exit codes: 0 it fired at least once, 1 it never fired (loud on purpose - a guard that cannot
speak and a corpus you never really read print the same otherwise), 2 could not measure: a usage
error or an internal crash (an unknown tool, a field no call carries, a bad --block-pattern, a
module that will not import), nothing was replayed (no files, or no calls of that tool), or the
predicate raised on at least one command - that run is a defect report, not a measurement,
whatever it fired on. The last two say which in `data.inconclusive` ("nothing replayed" /
"predicate raised") and on stderr.

`--json` prints `{ok, command, data, skipped}` on every exit, 2 included; `ok` is false exactly
when the exit is 2, so a never-fired run (exit 1) is `ok: true`.
"""

import fnmatch
import importlib.util
import inspect
import json
import os
import re
import sys
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from _claude_config import projects_dir
from _cli_envelope import EXIT_ERROR, EnvelopeArgumentParser, emit, guarded
from corpus_prompts import iter_transcript_lines

__all__ = [
    "DEFAULT_BLOCK_PATTERN",
    "INCONCLUSIVE_NOTHING_REPLAYED",
    "INCONCLUSIVE_PREDICATE_RAISED",
    "TOOL_PAYLOAD",
    "Call",
    "UnreadableField",
    "UnsupportedTool",
    "UsageError",
    "classify",
    "exit_code",
    "extract_calls",
    "inconclusive_reason",
    "is_gate_block",
    "load_predicate",
    "main",
    "payload_field",
    "replay",
    "write_firings",
]

try:                                                     # fast path when available (uv run installs it)
    import pydantic_core

    def _loads(raw):
        """pydantic-core reads; a str holding a lone surrogate, which it refuses as a TypeError,
        and a value nested past its ~200 levels are read by the stdlib instead."""
        try:
            return pydantic_core.from_json(raw, allow_inf_nan=False)
        except TypeError:
            return json.loads(raw)
        except ValueError as exc:
            if not str(exc).startswith("recursion limit exceeded"):
                raise
            return json.loads(raw)

    def _dumps(obj):
        """pydantic-core writes; a value it cannot (a lone surrogate, nesting past its writer's
        limit) is written by the stdlib."""
        try:
            return pydantic_core.to_json(obj, indent=2).decode()
        except ValueError:
            return json.dumps(obj, indent=2, ensure_ascii=False)
except ModuleNotFoundError:                              # stdlib fallback so the script runs anywhere
    import json as _json

    def _loads(raw):
        return _json.loads(raw)

    def _dumps(obj):
        return _json.dumps(obj, indent=2, ensure_ascii=False)


class UsageError(Exception):
    """A caller mistake worth naming, rather than an AttributeError from three frames deep."""


# Why a run did not measure anything, carried in data.inconclusive beside exit 2: a guard that
# crashed on real commands has not been measured, and a caller gating on 0 must not read a run that
# was 99 percent crashes as a pass - nor confuse it with an empty corpus or a usage error.
INCONCLUSIVE_NOTHING_REPLAYED = "nothing replayed"
INCONCLUSIVE_PREDICATE_RAISED = "predicate raised"


# What Claude Code writes into a tool_result when a PreToolUse hook refuses the call. It is the
# DEFAULT rather than the definition: a block recorded some other way would be counted as an
# ordinary failure and quietly deflate precision, so `--block-pattern` exists to widen it and the
# report always states which pattern produced the number.
DEFAULT_BLOCK_PATTERN = r"PreToolUse"


def is_gate_block(error_text, pattern: str = DEFAULT_BLOCK_PATTERN) -> bool:
    """True when this tool_result is a GATE refusing the call, not a command that ran and failed.

    The distinction is the whole point of the precision figure. A non-zero exit means the command
    executed; a guard speaking earlier would have saved nobody from it.
    """
    if not error_text:
        return False
    return bool(re.search(pattern, error_text))


class UnsupportedTool(ValueError):
    """A tool name whose payload field the extractor does not know.

    Raised rather than answered with an empty list, because the caller cannot tell those apart and
    reports the wrong one: before this existed, `--tool Write` exited 3 saying "found no Write
    calls", which blames the corpus for an emptiness the extractor caused.
    """


# Which field of a tool_use `input` carries the text a guard would judge. A guard about what gets
# WRITTEN is judged on the text about to land, so Edit contributes `new_string` and not the text
# it replaces.
TOOL_PAYLOAD = {
    "Bash": "command",
    "Write": "content",
    "Edit": "new_string",
}


def payload_field(tool: str) -> str:
    """The input field to read for `tool`, or refuse naming what is known."""
    try:
        return TOOL_PAYLOAD[tool]
    except KeyError:
        raise UnsupportedTool(
            "cannot read %r calls: no payload field is known for that tool. Known tools: %s."
            % (tool, ", ".join(sorted(TOOL_PAYLOAD)))
        ) from None


class UnreadableField(ValueError):
    """`--field` names a key that NO call of the tool carries.

    The same trap as `UnsupportedTool` one level down: a mistyped `--field comand` dropped every
    call and exited 3 saying "found no Bash calls", which blames the corpus for a typo.
    """


def _records(text: str):
    """Each JSONL record's text. Split on newline ONLY: U+2028, U+2029, form feed and the other
    separators `str.splitlines` honours are legal raw inside a JSON string, and splitting on them
    cuts a real command in two and drops it as unparseable."""
    return text.split("\n")


def _extract(text: str, tool: str, field: str, transcript: str | None = None):
    """`(calls, calls_without_field)` for one transcript - see `extract_calls`.

    `transcript` is carried onto every call unchanged, so a written firing names the file it came
    from (for a person tracing it by hand); `_extract` is the only place that knows which file a
    call came from.
    """
    return _extract_lines(_records(text), tool, field, transcript)


def _extract_lines(lines, tool: str, field: str, transcript: str | None = None):
    """`_extract` over lines arriving one at a time, so a transcript is never held whole."""
    scan = _CallScan(tool, field, transcript)
    calls = list(scan.calls(lines))
    return calls, scan.without_field


@dataclass(slots=True)
class Call:
    """One recorded tool call: its tool_use `id`, the `command` (the input field replayed), the
    `cwd` its record carried, the `error` text of a failed result, and the `transcript` it came from.

    `id` is None for a call recorded without one, and such a call is never deduplicated. `cwd` is
    None when the record carried none. `error` stays None for a call that succeeded AND for one
    whose result never arrived (an interrupted session): only a result marked `is_error` fills it.
    `transcript` is None when a caller handed in text with no file behind it.

    The same call shows up in two outputs, each with its own key set: a `--sample` entry
    (`sample_data`) and a `--firings` line (`firing_data`).
    """

    id: str | None
    command: str
    cwd: str | None = None
    error: str | None = None
    transcript: str | None = None

    def sample_data(self) -> dict[str, str | None]:
        """The report's `samples` entry: what a person spot-checking a firing reads."""
        return {"command": self.command, "cwd": self.cwd, "error": self.error}

    def firing_data(self) -> dict[str, str | None]:
        """One `--firings` line: exactly `id`, `transcript`, `cwd`, `command`, `error`."""
        return {"id": self.id, "transcript": self.transcript, "cwd": self.cwd,
                "command": self.command, "error": self.error}


@dataclass
class _Pending:
    """A call waiting for its tool_result, which tells whether it failed and with what."""

    call: Call
    resolved: bool


class _CallScan:
    """The calls of one tool in one transcript, each yielded once its result has arrived.

    A call is held only until its tool_result follows it (Claude Code writes the result after the
    call), and calls are yielded in file order, so what is held is the calls still in flight, not
    the file's calls: collecting every call and every failed result of every tool before joining
    them grew with the transcript. A call with no id, or one whose result never arrives (an
    interrupted session), is yielded at the latest when the file ends. Results for other tools,
    and a result that comes BEFORE its call, are not kept.
    """

    def __init__(self, tool: str, field: str, transcript: str | None):
        self.tool = tool
        self.field = field
        self.transcript = transcript
        self.without_field = 0

    def calls(self, lines):
        """Yield every call of `self.tool` in file order, its `error` filled in."""
        pending: deque[_Pending] = deque()
        waiting: dict[str, list[_Pending]] = {}
        for line in lines:
            for block, cwd in _content_blocks(line):
                if block.get("type") == "tool_use" and block.get("name") == self.tool:
                    self._take_call(block, cwd, pending, waiting)
                elif block.get("type") == "tool_result":
                    _resolve(block, waiting)
            while pending and pending[0].resolved:
                yield pending.popleft().call
        while pending:
            yield pending.popleft().call

    def _take_call(self, block, cwd, pending, waiting) -> None:
        payload = block.get("input")
        if not isinstance(payload, dict):
            return
        command = payload.get(self.field)
        if not isinstance(command, str):
            self.without_field += 1
            return
        call_id = block.get("id")
        entry = _Pending(Call(id=call_id, command=command, cwd=cwd, transcript=self.transcript),
                         resolved=not isinstance(call_id, str))
        pending.append(entry)
        if isinstance(call_id, str):
            waiting.setdefault(call_id, []).append(entry)


def _resolve(block, waiting) -> None:
    """Mark the calls this tool_result answers as resolved, recording a failure's text."""
    tool_use_id = block.get("tool_use_id")
    if not isinstance(tool_use_id, str):
        return
    for entry in waiting.pop(tool_use_id, ()):
        if block.get("is_error"):
            body = block.get("content")
            entry.call.error = body if isinstance(body, str) else _dumps(body)
        entry.resolved = True


def _content_blocks(line: str):
    """`(block, cwd)` for every object block of one JSONL record; nothing for a malformed one."""
    if not line.strip():
        return
    try:
        rec = _loads(line)
    except Exception:                                    # noqa: BLE001 - any parse failure is a skip
        return
    if not isinstance(rec, dict):
        return
    message = rec.get("message")
    # A record whose message or input is not an object is malformed, not a crash: one such
    # line used to abort the whole replay with an AttributeError that exited 1 ("never fired").
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return
    cwd = rec.get("cwd")
    for block in content:
        if isinstance(block, dict):
            yield block, cwd


def extract_calls(text: str, tool: str = "Bash", field: str | None = None,
                  transcript: str | None = None) -> list[Call]:
    """Every call of `tool` in one transcript, each with the cwd it ran under and its error.

    `field` overrides which input field is handed to the predicate. The default is the tool's
    WRITTEN payload; a guard about WHERE a write lands is judged on `file_path` instead, and
    pricing it on the content would measure the wrong question while reporting a confident rate.

    `transcript` is the path this text came from, carried onto every call unchanged (see
    `write_firings`); it is `None` when a caller hands in raw text with no file behind it.

    A malformed line is skipped rather than fatal: a transcript being written while it is read
    routinely ends mid-line, and aborting there would silently truncate the corpus.
    """
    return _extract(text, tool, field or payload_field(tool), transcript=transcript)[0]


# What a predicate's SECOND positional parameter may be filled with, keyed by its NAME. Anything
# not listed here is left at its default and the predicate is called with the command alone.
_SECOND_ARG_NAMES = ("cwd", "tool_name")


def _second_arg_kind(predicate):
    """What to pass as this predicate's second argument - `"cwd"`, `"tool_name"`, or None.

    Decided by the parameter's NAME, never by arity, and that distinction is the whole function.
    Asking only "does it take two positional parameters?" filled the second slot whatever it meant,
    so `notice(command, tool_name=None)` - the house shape across the bitranox hooks - was handed a
    CWD as its tool name. Nothing failed: an unrecognised tool takes the strict fallback inside
    `shell_text`, so the guard kept answering, and the replay reported a fire rate for a code path
    production never runs. A wrong number that arrives quietly is worse than a crash.

    An unknown name is left alone rather than guessed at. `bracket_leaks(cmd, haystack=None)` is a
    real signature in this plugin, and a cwd in its haystack slot would change what the guard
    searches without saying so.
    """
    name = _second_param_name(predicate)
    return name if name in _SECOND_ARG_NAMES else None


def _second_param_name(predicate):
    """The NAME of this predicate's second positional parameter, or None if it has none.

    Separate from `_second_arg_kind` so a caller can tell "there is nothing to fill" from "there is
    something and I do not know what it means" - the two look identical downstream and only the
    second is worth telling anyone about.
    """
    try:
        params = inspect.signature(predicate).parameters
    except (TypeError, ValueError):                      # a builtin or C callable: assume one arg
        return None
    positional = [p for p in params.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    return positional[1].name if len(positional) >= 2 else None


def _keyword_only_kind(predicate):
    """A KEYWORD-ONLY parameter named `cwd` or `tool_name`, or None.

    `notice(command, *, cwd=None)` has no second positional slot, so the positional rule alone
    left its cwd at the default and the replay measured a reading production never uses - with no
    warning, since nothing looked unrecognised.
    """
    try:
        params = inspect.signature(predicate).parameters
    except (TypeError, ValueError):
        return None
    for p in params.values():
        if p.kind is p.KEYWORD_ONLY and p.name in _SECOND_ARG_NAMES:
            return p.name
    return None


def _forwarding(predicate):
    """`(name, by_keyword)`: which extra argument to hand the predicate and how, or `(None, False)`."""
    second = _second_arg_kind(predicate)
    if second:
        return second, False
    keyword = _keyword_only_kind(predicate)
    return (keyword, True) if keyword else (None, False)


def _judge(predicate, command, second, by_keyword, value):
    """One predicate call, reduced to a plain bool INSIDE the caller's guard.

    The truth test is part of the call: a verdict whose `__bool__` raises is the guard crashing,
    and evaluating it outside the try aborted the whole replay instead of counting it.
    """
    if not second:
        return bool(predicate(command))
    if by_keyword:
        return bool(predicate(command, **{second: value}))
    return bool(predicate(command, value))


def _spread_sample(fires: list[Call], n: int) -> list[dict[str, str | None]]:
    """`n` firings drawn evenly across `fires`, in corpus order - never the first `n`.

    The corpus is walked file by file, so the firings arrive grouped by PROJECT. Filling the
    sample from the front therefore hands back whichever project sorts first, and it reads exactly
    like a representative sample of the whole run.

    Measured 2026-08-30: 40 of 557 firings read this way put a residual at ~10 percent, because
    those 40 came almost entirely from one project that writes scripts via heredocs; classifying
    all 557 put it at ~2 percent. The full set also held four shapes the 40 never contained, and
    those four were a live regression. A spread cannot make a small sample sufficient, but it stops
    it being systematically one project's habits.
    """
    if n <= 0:
        return []
    if n >= len(fires):
        picked = list(fires)
    else:
        step = len(fires) / n
        picked = [fires[int(i * step)] for i in range(n)]
    return [c.sample_data() for c in picked]


def classify(calls, predicate, sample: int = 0, block_pattern: str = DEFAULT_BLOCK_PATTERN,
             tool: str = "Bash", collect_fires: bool = False):
    """Run the predicate over every call and split the firings by what actually happened.

    A predicate that raises is COUNTED, never swallowed into the quiet bucket: a guard crashing on
    a real command is a defect, and a replay that hid it would report the crash as good behaviour.

    `tool` is the tool whose calls are being replayed, and it is forwarded to a predicate that
    declares a `tool_name` parameter, so the guard is measured on the reading production gives it.

    The rate's denominator is the calls actually JUDGED: a call the predicate crashed on has no
    verdict, and counting it as quiet made a guard that crashed on 99 of 100 read as a 1% rate.
    A `SystemExit` raised by the predicate is a crash too - a guard's `sys.exit` must not end the
    replay with whatever code it chose.

    `collect_fires` is OFF by default: the returned report never carries a `fire_calls` key unless
    a caller explicitly asks for it (`replay` does, only when `firings_path` was given, and pops it
    out again before returning). Without that, a future direct caller who serializes this report -
    logs it, JSON-dumps it, hands it to another tool - would silently leak every firing command,
    cwd and error it never asked to carry.
    """
    tally = _Tally(predicate, block_pattern=block_pattern, tool=tool)
    for call in calls:
        tally.judge(call)
    return tally.report(sample=sample, collect_fires=collect_fires)


class _Tally:
    """`classify`, one call at a time, so a replay judges each file's calls as it reads them.

    Only the firings are kept (for the sample and `--firings`); a quiet call is counted and
    dropped. Collecting every distinct call of the corpus before judging the first made peak
    memory grow with the corpus.
    """

    def __init__(self, predicate, *, block_pattern: str, tool: str):
        self.predicate = predicate
        self.block_pattern = block_pattern
        self.second, self.by_keyword = _forwarding(predicate)
        declared = _second_param_name(predicate)
        if declared and declared not in _SECOND_ARG_NAMES:
            # Said ONCE, before the loop, and on stderr so it cannot corrupt the JSON on stdout.
            # This is a behaviour CHANGE for a caller upgrading: that parameter used to receive
            # the cwd, by arity and regardless of meaning. Announcing it is the whole lesson of
            # the bug being fixed here - a result that shifts without saying so is the expensive
            # kind.
            print("warning: second parameter %r is not recognised (expected one of %s); "
                  "leaving it at its default"
                  % (declared, ", ".join(_SECOND_ARG_NAMES)), file=sys.stderr)
        self.extra = {"cwd": None, "tool_name": tool}
        self.fires: list[Call] = []
        self.total = self.blocked = self.errored = self.clean = self.predicate_errors = 0

    def judge(self, call: Call) -> None:
        """Judge one call and count it; keep it only if the predicate fired."""
        self.total += 1
        self.extra["cwd"] = call.cwd
        try:
            verdict = _judge(self.predicate, call.command, self.second, self.by_keyword,
                             self.extra.get(self.second))
        except (Exception, SystemExit):                  # noqa: BLE001 - a crash is a finding, not a stop
            self.predicate_errors += 1
            return
        if not verdict:
            return
        self.fires.append(call)
        if is_gate_block(call.error, self.block_pattern):
            self.blocked += 1
        elif call.error:
            self.errored += 1
        else:
            self.clean += 1

    def report(self, *, sample: int = 0, collect_fires: bool = False):
        """The `classify` report over every call judged so far."""
        fires = self.fires
        # Drawn AFTER the walk, so it can span the whole corpus rather than its first file.
        judged = self.total - self.predicate_errors
        report = {
            "commands": self.total,
            "judged": judged,
            "fires": len(fires),
            "fire_rate_pct": round(100 * len(fires) / judged, 3) if judged else None,
            "blocked": self.blocked,
            "errored": self.errored,
            "completed_fine": self.clean,
            "precision_pct": round(100 * self.blocked / len(fires), 2) if fires else None,
            "predicate_errors": self.predicate_errors,
            "block_pattern": self.block_pattern,
            # Which second argument the predicate was given, so a reader can tell WHICH reading of
            # the guard was measured. Leaving this implicit is what let a cwd-as-tool_name run
            # pass as real.
            "forwarded_second_arg": self.second,
            "samples": _spread_sample(fires, sample),
        }
        if collect_fires:
            # Only built on request, and only ever read by `replay`, which pops it straight back
            # out before returning - the key never survives into a report a caller can hold onto.
            report["fire_calls"] = fires
        return report


def load_predicate(path: str, func_name: str):
    """Import a predicate from a file path, hyphenated hook modules included.

    The module's own directory goes on `sys.path` first, because a hook routinely imports a
    sibling helper and would otherwise die on an import the real runtime resolves fine.

    The module is registered in `sys.modules` BEFORE it executes, as a normal import would be:
    `@dataclass` resolves string annotations through `sys.modules[cls.__module__]`, so an
    unregistered module with `from __future__ import annotations` failed to import at all. A
    `SystemExit` at import (a hook that runs its main unguarded) is a refusal, never an exit.
    """
    p = Path(path).expanduser()
    if not p.is_file():
        raise UsageError("no such module file: %s" % p)
    parent = str(p.resolve().parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    # A private name, because the module is registered below: a guard file called `json.py` or
    # `re.py` must not replace the real module for everything imported after it.
    spec = importlib.util.spec_from_file_location("_guard_replay_" + re.sub(r"\W", "_", p.stem), p)
    if spec is None or spec.loader is None:
        raise UsageError("cannot load a module from %s" % p)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except (Exception, SystemExit) as exc:               # noqa: BLE001 - report which file, not a bare trace
        sys.modules.pop(spec.name, None)
        what = ("exited with %r" % exc.code) if isinstance(exc, SystemExit) else str(exc)
        raise UsageError("failed to import %s: %s" % (p, what)) from exc
    fn = getattr(module, func_name, None)
    if not callable(fn):
        raise UsageError("%s defines no callable named %r" % (p, func_name))
    return fn


def replay(root: str, predicate, tool: str = "Bash", sample: int = 0,
           block_pattern: str = DEFAULT_BLOCK_PATTERN, field: str | None = None,
           firings_path: str | None = None):
    """Walk every *.jsonl below `root` and classify every DISTINCT call of `tool` found in them.

    Distinct matters: resuming or forking a session copies the earlier transcript into a new file,
    so one real call sits in two .jsonl under the same tool_use id. Counting it twice inflates the
    denominator and deflates the rate, and it does it silently - the corpus merely looks bigger.
    A call with no id is never collapsed, since absent is not the same value twice.

    The tool is checked BEFORE the walk, so an unknown `--tool` is refused whatever the corpus -
    not only when a file happened to be read. A `field` that NONE of the tool's calls carry is
    refused too (`UnreadableField`): a typo must not read as an empty corpus.

    `firings_path`, when given, writes every firing to that path as JSONL (see `write_firings`) -
    independently of `sample`, which stays a human spot-check and is unchanged by this.
    """
    field = field or payload_field(tool)
    base = Path(root).expanduser()
    files_read, skipped, seen, duplicates, without_field = 0, [], set(), 0, 0
    tally = _Tally(predicate, block_pattern=block_pattern, tool=tool)
    for f in _corpus_files(base, skipped):
        try:
            missing, dupes = _replay_file(f, tally, seen, tool=tool, field=field)
        except OSError as exc:
            skipped.append("%s: %s" % (f, exc))
            continue
        files_read += 1
        without_field += missing
        duplicates += dupes
    if not tally.total and without_field:
        raise UnreadableField(
            "no %s call carries an input field %r (%d call(s) of that tool lack it) - check "
            "--field" % (tool, field, without_field))
    report = tally.report(sample=sample, collect_fires=bool(firings_path))
    report["files_read"] = files_read
    report["duplicates_skipped"] = duplicates
    report["calls_without_field"] = without_field
    report["tool"] = tool
    report["field"] = field
    report["skipped"] = skipped
    report["root"] = str(base)
    if firings_path:
        # Popped straight back out: `fire_calls` exists only long enough to reach `write_firings`,
        # never in the dict this function hands back to its caller.
        write_firings(firings_path, report.pop("fire_calls"))
    return report


def _replay_file(path: Path, tally, seen: set, *, tool: str, field: str):
    """Judge one transcript's distinct calls into `tally`; `(calls_without_field, duplicates)`.

    Streamed line by line (BOM stripped, newline-only split): reading the file whole held its
    bytes, text and lines at once, about 5.6x the largest transcript. Each call is judged as soon
    as its result has arrived (see `_CallScan`), so neither the file's calls nor the corpus's are
    held; only `seen` (one id per distinct call) grows with the corpus.

    Raises:
        OSError: the file could not be opened or read. A file that cannot be opened contributes
            nothing; one that fails part-way keeps the calls judged before the failure, and the
            caller lists it as skipped either way.
    """
    scan = _CallScan(tool, field, str(path))
    duplicates = 0
    for call in scan.calls(line for _n, line in iter_transcript_lines(path)):
        if call.id is not None:
            if call.id in seen:
                duplicates += 1
                continue
            seen.add(call.id)
        tally.judge(call)
    return scan.without_field, duplicates


def write_firings(path: str, fire_calls: Iterable[Call]) -> None:
    """Write every firing to `path` as one JSON object per line.

    Exactly the keys `id`, `transcript`, `cwd`, `command`, `error` - no more, no less, so a reader
    of the file can rely on the shape without knowing this script's internals.
    `jev_shadow.py items --site guard-firing` reads `id`, `command` and `error`; `transcript` and
    `cwd` locate the firing for a person reading it by hand. One compact object per line (no
    indentation): this is JSONL, not a pretty-printed report.

    Raises:
        UsageError: `path` cannot be written (a missing parent directory, a permission refusal),
            the same readable refusal every other bad argument here gets.
    """
    try:
        with open(path, "w", encoding="utf-8") as fh:
            for call in fire_calls:
                fh.write(json.dumps(call.firing_data(), ensure_ascii=False))
                fh.write("\n")
    except OSError as exc:
        raise UsageError("cannot write --firings %s: %s" % (path, exc.strerror or exc)) from exc


def _corpus_files(base: Path, skipped: list):
    """Every *.jsonl below `base` (or `base` itself), sorted; unreadable directories go to `skipped`.

    `rglob` passes over a directory it cannot list without a word, so the corpus shrank while the
    report said "0 skipped". `os.walk` with `onerror` names every one.
    """
    if base.is_file():
        return [base]
    if not base.is_dir():
        return []
    found = []

    def unreadable(exc: OSError) -> None:
        skipped.append("%s: %s" % (exc.filename, exc.strerror or exc))

    for dirpath, dirs, names in os.walk(base, onerror=unreadable):
        # a junction is a directory to os.walk on Windows (os.path.islink is False): never enter one
        dirs[:] = [d for d in dirs if not os.path.isjunction(os.path.join(dirpath, d))]
        found.extend(Path(dirpath) / n for n in names if fnmatch.fnmatch(n, "*.jsonl"))
    return sorted(found)


def inconclusive_reason(report) -> str | None:
    """Why this report is not a measurement, or None when it is one."""
    if not report.get("commands"):
        return INCONCLUSIVE_NOTHING_REPLAYED
    if report.get("predicate_errors"):
        return INCONCLUSIVE_PREDICATE_RAISED
    return None


def exit_code(report) -> int:
    """0 fired, 1 never fired, 2 nothing was replayed or the predicate raised (no measurement)."""
    if inconclusive_reason(report) is not None:
        return EXIT_ERROR
    return 0 if report.get("fires") else 1


def _parse(argv):
    ap = EnvelopeArgumentParser(
        envelope_command="replay",
        description="Replay real Bash commands through a guard predicate; report rate AND precision.")
    ap.add_argument("--module", required=True, help="path to the .py holding the predicate")
    ap.add_argument("--func", default="notice", help="predicate name in that module (default: notice)")
    # Built per call, so the default follows CLAUDE_CONFIG_DIR as Claude Code's own does.
    ap.add_argument("--root", default=str(projects_dir()),
                    help="corpus dir or a single .jsonl (default %(default)s)")
    ap.add_argument("--tool", default="Bash", help="tool_use name to replay (default: Bash)")
    ap.add_argument("--field", default=None,
                    help="input field handed to the predicate instead of the tool's written "
                         "payload (e.g. file_path, to price a guard on WHERE a write lands)")
    ap.add_argument("--sample", type=int, default=0,
                    help="print N example firings, spread evenly across the corpus "
                         "(not the first N). A sample cannot establish a RATIO - "
                         "classify every firing for that.")
    ap.add_argument("--block-pattern", default=DEFAULT_BLOCK_PATTERN,
                    help="regex marking a tool_result as a GATE block (default: %(default)s)")
    ap.add_argument("--firings", default=None, metavar="OUT.jsonl",
                    help="write every firing to this path, one JSON object per line "
                         "({id, transcript, cwd, command, error}) - independent of --sample, "
                         "which stays a human spot-check")
    ap.add_argument("--json", action="store_true", help="emit the report as a JSON envelope")
    return ap.parse_args(argv)


def _render(report) -> str:
    lines = [
        "corpus:    %s" % report["root"],
        "files:     %d read%s" % (report["files_read"],
                                  ", %d skipped" % len(report["skipped"]) if report["skipped"] else ""),
        "commands:  %d%s" % (report["commands"],
                              " (%d duplicate record(s) of the same call skipped)"
                              % report["duplicates_skipped"] if report["duplicates_skipped"] else ""),
        "fires:     %d (%s%%)" % (report["fires"], report["fire_rate_pct"]),
        "  gate-blocked:   %d" % report["blocked"],
        "  failed anyway:  %d" % report["errored"],
        "  completed fine: %d" % report["completed_fine"],
        "precision: %s%% (blocked / fires, block-pattern %r)" % (report["precision_pct"],
                                                                 report["block_pattern"]),
    ]
    if report.get("calls_without_field"):
        # The replay covered only the calls carrying the field; say how many it could not reach,
        # or the denominator above reads as the tool's whole corpus.
        lines.insert(3, "           (%d %s call(s) lacked the input field %r and were not replayed)"
                     % (report["calls_without_field"], report.get("tool", "tool"),
                        report.get("field")))
    if report["predicate_errors"]:
        lines.append("predicate raised on %d command(s) - that is a defect, not noise"
                     % report["predicate_errors"])
    for s in report["samples"]:
        lines.append("--- sample (cwd %s)\n%s" % (s["cwd"], s["command"]))
    return "\n".join(lines)


def _refuse(args, message) -> int:
    """A usage refusal: one readable line on stderr, the failure envelope in JSON mode, exit 2."""
    print("guard_replay: %s" % message, file=sys.stderr)
    if args.json:
        emit(EXIT_ERROR, "replay", error=str(message))
    return EXIT_ERROR


def _run(args) -> int:
    try:
        re.compile(args.block_pattern)
    except re.error as exc:
        # Checked up front: compiled lazily, a bad pattern crashed only when a firing call had an
        # error to test, and was silently accepted (and printed in the report) when none did.
        return _refuse(args, "invalid --block-pattern %r: %s" % (args.block_pattern, exc))
    try:
        predicate = load_predicate(args.module, args.func)
        report = replay(args.root, predicate, tool=args.tool, sample=args.sample,
                        block_pattern=args.block_pattern, field=args.field,
                        firings_path=args.firings)
    except (UsageError, UnsupportedTool, UnreadableField) as exc:
        # A refusal the caller can read, not a traceback: the whole point of raising here is that
        # an unreadable tool, an unwritable --firings path, or a bad field must not surface as a
        # bare exception, nor (the tool/field cases) be reported as an empty corpus.
        return _refuse(args, exc)
    # `report` never carries `fire_calls` at this point - `replay` only ever builds it when asked
    # and pops it back out before returning, so there is nothing left to strip here.
    rc = exit_code(report)
    reason = inconclusive_reason(report)
    report["inconclusive"] = reason
    if reason == INCONCLUSIVE_NOTHING_REPLAYED:
        print("guard_replay: read %d file(s) and found no %s calls - nothing was replayed"
              % (report["files_read"], args.tool), file=sys.stderr)
    elif reason == INCONCLUSIVE_PREDICATE_RAISED:
        print("guard_replay: the predicate raised on %d of %d command(s) - fix the guard before "
              "reading its rate" % (report["predicate_errors"], report["commands"]),
              file=sys.stderr)
    elif rc == 1:
        print("guard_replay: the predicate never fired over %d command(s)" % report["commands"],
              file=sys.stderr)
    if args.json:
        emit(rc, "replay", report, skipped=report["skipped"])
    else:
        print(_render(report))
    return rc


@guarded("replay")
def main(argv=None) -> int:
    """Load the predicate, replay the corpus, report. Warnings go to stderr, never into the data.

    An unexpected crash exits 2 (with the envelope under --json), never Python's default 1, which
    is this tool's "never fired".
    """
    return _run(_parse(sys.argv[1:] if argv is None else argv))


def _utf8_stdio() -> None:
    """Emit UTF-8 whatever the console code page: a cp1252 stdout (Windows, redirected) crashed on
    the first non-ASCII sample. Skipped for a stream that cannot be reconfigured."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (ValueError, OSError):
                pass


if __name__ == "__main__":
    _utf8_stdio()
    raise SystemExit(main())
