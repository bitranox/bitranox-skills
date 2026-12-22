# /// script
# requires-python = ">=3.14"
# ///
"""Wait for new activity on a pull request, excluding your own account in every category.

The chore this ends: after a push to a public PR, poll for up to 30 minutes for a Copilot review,
a new comment or a thread, without your own replies counting as news. A review with no threads
still counts, because its headline can name a defect.

    uv run scripts/prwatch.py --repo OWNER/REPO --pr 123          # wait, 2 min apart, up to 30 min
    uv run scripts/prwatch.py --repo OWNER/REPO --pr 123 --once   # one read, no waiting
    uv run scripts/prwatch.py --repo OWNER/REPO --pr 123 --since 2026-11-01T10:00:00Z

"New" means newer than the PR's head commit unless --since says otherwise. A closed or merged PR
ends the wait at once. Excerpts are short, so read the PR itself before acting on one.

A Copilot review states its verdict in the first `###` heading ("Approval recommended", "Changes
recommended", "Needs a closer look"), and a review asking for work can come with no thread at all.
Copilot's newest one decides, and its heading is printed as `verdict: ...`. The same heading in
anybody else's review is plain activity: on a public PR anyone can post one.

Exit codes: 0 new activity, 1 none, 2 could not tell (GitHub never answered, you are unknown, a
usage error), 3 new activity whose newest verdict asks for changes or a closer look (act on it,
never read it as quiet). A failed read is never reported as quiet. `--json` prints
{ok, command, data, skipped} with ok true on 0, 1 and 3 (the watch ran) and false on 2;
`--json-bare` prints the data alone, on failure too ({"error": ...}). Diagnostics go to stderr.

Decisions:
    - Exit 3, outside the shared 0/1/2 standard, for new activity whose newest verdict asks for
      changes or a closer look, with ok true. Why: such a review can come with no thread, so a
      caller that only reads "0 = activity" would file it beside a plain comment or an approval;
      a code of its own makes it impossible to miss, and ok stays true because the watch did run.
      Evidence: argued. Reopen if: the shared standard gains a code for "a finding that asks for
      action". Pinned by:
      tests/test_prwatch.py::test_a_review_asking_for_work_is_exit_3_and_names_its_verdict,
      tests/test_prwatch.py::test_the_verdict_is_in_the_json_and_exit_3_is_still_ok
    - Only a review by Copilot's bot account (login and account type) carries a verdict. Why:
      anyone may review a public PR, so a stranger's "### Approval recommended" posted after
      Copilot's would turn exit 3 into 0. Evidence: measured, GitHub reports the account as type
      Bot, login copilot-pull-request-reviewer. Reopen if: another reviewer states verdicts in
      the same form. Pinned by:
      tests/test_prwatch.py::test_a_verdict_heading_from_anyone_else_never_decides
    - An unknown viewer is exit 2, never a watch that counts your own replies. Why: your own
      reply read as news ends the wait at once and reads as a reviewer's answer. Evidence:
      argued. Reopen if: never. Pinned by:
      tests/test_prwatch.py::test_an_unknown_viewer_refuses_because_it_cannot_exclude_you
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import backlogcheck as B
from _cli_envelope import EXIT_ERROR, EXIT_NO, EXIT_YES, EnvelopeArgumentParser, emit, render

__all__ = [
    "EXIT_ACT",
    "Result",
    "WatchError",
    "exit_code",
    "main",
    "new_events",
    "verdict_of",
    "watch",
]

COMMAND = "prwatch"
DEFAULT_INTERVAL_S = 120
DEFAULT_TIMEOUT_S = 1800
#: New activity whose newest verdict asks for changes or a closer look.
EXIT_ACT = 3
_ASKS_FOR_WORK = (B.Verdict.CHANGES, B.Verdict.CLOSER_LOOK)
_BARE_FLAG = "--json-bare"


class WatchError(Exception):
    """The watch could not give an answer, which must never read as a quiet PR."""


class Output(Enum):
    """How the result is printed."""

    TEXT = "text"
    ENVELOPE = "envelope"
    BARE = "bare"

    @classmethod
    def of(cls, argv: Sequence[str]) -> Output:
        """--json-bare wins over --json, so a caller asking for the bare data always gets it."""
        if _flag_given(argv, _BARE_FLAG):
            return cls.BARE
        return cls.ENVELOPE if _flag_given(argv, "--json") else cls.TEXT


def _flag_given(argv: Sequence[str], flag: str) -> bool:
    for token in argv:
        if token == "--":
            return False
        if token == flag:
            return True
    return False


class _Parser(EnvelopeArgumentParser):
    """Under --json-bare a usage error prints the bare {"error": ...}, not the envelope."""

    def __init__(self, *args: Any, bare: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.bare = bare

    def error(self, message: str) -> Any:
        if self.bare:
            print(render({"error": message}))
            # The plain argparse error: usage on stderr and exit 2, no second document on stdout.
            return argparse.ArgumentParser.error(self, message)
        return super().error(message)


@dataclass
class Result:
    since: datetime
    new: list[B.PrEvent] = field(default_factory=list)
    state: B.PrState | None = None
    reads: int = 0
    failed_reads: int = 0


@dataclass(frozen=True)
class Pace:
    """How the wait proceeds: one read, or reads `interval` apart until `timeout`."""

    once: bool
    interval: int
    timeout: int
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep


def parse_since(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not an ISO timestamp: {value}") from exc
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError(f"needs a timezone, e.g. {value}Z: {value}")
    return parsed


def build_parser(output: Output = Output.TEXT) -> _Parser:
    parser = _Parser(
        prog=COMMAND,
        envelope_command=COMMAND,
        bare=output is Output.BARE,
        description=(__doc__ or "").splitlines()[0],
    )
    parser.add_argument("--repo", required=True, help="OWNER/REPO")
    parser.add_argument("--pr", required=True, type=int, help="pull request number")
    parser.add_argument(
        "--since", type=parse_since, help="ISO timestamp; default: the PR's head commit"
    )
    parser.add_argument("--me", help="your login, when gh cannot say who you are")
    parser.add_argument("--once", action="store_true", help="read once instead of waiting")
    parser.add_argument(
        "--interval", type=int, default=DEFAULT_INTERVAL_S, help="seconds between reads"
    )
    parser.add_argument(
        "--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="seconds to wait in total"
    )
    parser.add_argument(
        "--json", action="store_true", help="emit the {ok, command, data, skipped} envelope"
    )
    parser.add_argument(
        _BARE_FLAG, action="store_true", help="emit the data alone, JSON on failure too"
    )
    return parser


def head_commit_date(ref: B.PrRef, *, gh: B.GhRunner = B.run_gh) -> datetime:
    reply = gh(
        "pr",
        "view",
        str(ref.number),
        "-R",
        ref.repo,
        "--json",
        "commits",
        "--jq",
        ".commits[-1].committedDate",
    )
    name = f"{ref.repo}#{ref.number}"
    if reply.returncode != 0:
        reason = reply.stderr or f"gh exit {reply.returncode}"
        raise WatchError(f"cannot read the head commit of {name}: {reason}")
    # parse_since raises the argparse error type for --since; here an odd gh answer (empty, null)
    # must stay a WatchError, which is exit 2, never a quiet PR.
    try:
        return parse_since(reply.stdout.strip())
    except argparse.ArgumentTypeError as exc:
        raise WatchError(f"cannot read the head commit of {name}: {exc}") from None


def new_events(state: B.PrState, *, since: datetime, me: str) -> list[B.PrEvent]:
    fresh = [event for event in state.events if event.at > since and event.author != me]
    return sorted(fresh, key=lambda event: event.at)


def watch(
    ref: B.PrRef, *, since: datetime, me: str, pace: Pace, gh: B.GhRunner = B.run_gh
) -> Result:
    """Read until new activity, a closed PR, or the end of the pace. Raises WatchError when no
    read ever succeeded."""
    result = Result(since=since)
    deadline = pace.clock() + pace.timeout
    last_failure = ""
    while True:
        reply = B.gh_fetch(ref, gh=gh)
        result.reads += 1
        if isinstance(reply, B.FetchError):
            result.failed_reads += 1
            last_failure = reply.reason
            print(f"{COMMAND}: read {result.reads} failed: {reply.reason}", file=sys.stderr)
        else:
            result.state = reply
            result.new = new_events(reply, since=since, me=me)
            if result.new or reply.state != "OPEN":
                return result
        remaining = deadline - pace.clock()
        if pace.once or remaining <= 0:
            break
        pace.sleep(min(pace.interval, remaining))
    if result.state is None:
        raise WatchError(f"no successful read in {result.reads} attempt(s): {last_failure}")
    return result


def verdict_of(result: Result) -> B.Verdict | None:
    """The verdict of the newest new review that names one."""
    named = [event for event in result.new if event.verdict]
    return max(named, key=lambda event: event.at).verdict if named else None


def exit_code(result: Result) -> int:
    if not result.new:
        return EXIT_NO
    return EXIT_ACT if verdict_of(result) in _ASKS_FOR_WORK else EXIT_YES


def data_of(ref: B.PrRef, result: Result) -> dict[str, object]:
    state = result.state
    verdict = verdict_of(result)
    return {
        "repo": ref.repo,
        "pr": ref.number,
        "since": result.since.isoformat(),
        "state": state.state if state else None,
        "review_decision": state.review_decision if state else None,
        "unresolved_threads": state.unresolved_threads if state else None,
        "reads": result.reads,
        "failed_reads": result.failed_reads,
        "verdict": verdict.value if verdict else None,
        "new": [
            {
                "kind": event.kind,
                "author": event.author,
                "at": event.at.isoformat(),
                "excerpt": event.excerpt,
                "verdict": event.verdict.value if event.verdict else None,
            }
            for event in result.new
        ],
    }


def render_text(ref: B.PrRef, result: Result) -> str:
    state = result.state
    if state is None:
        raise WatchError("no PR state was read")
    summary = (
        f"{state.unresolved_threads} unresolved thread(s), state {state.state}, "
        f"{result.reads} read(s)"
    )
    name = f"{ref.repo}#{ref.number}"
    if not result.new:
        return f"no new activity on {name} since {result.since.isoformat()}; {summary}"
    verdict = verdict_of(result)
    if verdict:
        summary += f"; verdict: {verdict.heading}"
    lines = [f"{len(result.new)} new on {name} since {result.since.isoformat()}; {summary}"]
    lines.extend(
        f"  {event.at.isoformat()} {event.kind} {event.author}: {event.excerpt}"
        for event in result.new
    )
    return "\n".join(lines)


def _print(
    code: int, output: Output, data: dict[str, object] | None = None, error: str | None = None
) -> int:
    if output is Output.BARE:
        print(render({"error": error} if error is not None else (data or {})))
    elif output is Output.ENVELOPE:
        emit(code, COMMAND, data, error=error)
    return code


def _run(
    argv: Sequence[str],
    output: Output,
    *,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
    gh: B.GhRunner,
) -> int:
    args = build_parser(output).parse_args(argv)
    me = args.me or B.gh_viewer(gh=gh)
    if not me:
        raise WatchError(
            "gh cannot say who you are, so your own activity cannot be excluded: pass --me"
        )
    ref = B.PrRef(args.repo, args.pr)
    since = args.since or head_commit_date(ref, gh=gh)
    pace = Pace(args.once, args.interval, args.timeout, clock=clock, sleep=sleep)
    result = watch(ref, since=since, me=me, pace=pace, gh=gh)
    code = exit_code(result)
    if output is Output.TEXT:
        print(render_text(ref, result))
        return code
    return _print(code, output, data_of(ref, result))


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    gh: B.GhRunner = B.run_gh,
) -> int:
    """Watch once or until the timeout. clock, sleep and gh are the seams a test drives."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    output = Output.of(arguments)
    try:
        return _run(arguments, output, clock=clock, sleep=sleep, gh=gh)
    except WatchError as exc:
        message = str(exc)
    except Exception as exc:  # noqa: BLE001 - the boundary: a crash must not read as exit 1, quiet
        message = f"internal error: {type(exc).__name__}: {exc}"
    print(f"{COMMAND}: {message}", file=sys.stderr)
    return _print(EXIT_ERROR, output, error=message)


if __name__ == "__main__":
    sys.exit(main())
