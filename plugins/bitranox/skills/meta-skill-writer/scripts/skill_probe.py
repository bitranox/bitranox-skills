# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Ask models questions about skill text, headless and without tools, for a RED or GREEN arm.

    python3 skill_probe.py --questions q.txt --excerpt path/to/SKILL.md::"Section title" [--ref HEAD]

It cuts the excerpts, builds one prompt, runs `claude -p` once per model tier in an empty directory,
and prints each tier's answer. Run it with `--ref <git ref>` for the text before an edit and without
it for the working tree.

Exit 0: every tier answered and nothing was wrong with a reply. Exit 1: some tier's run is void, a
quote is not in the shown text, or a reply lacks a required part. Exit 2: nothing could be asked, or
every tier's run is void. The exit code never says whether an answer is RIGHT: read the answers.

Decisions:
- `--safe-mode` isolates the run, not `--setting-sources project`: the latter still loads a CLAUDE.md
  and the memory instructions, while safe mode drops both and keeps the login. Pinned by
  test_each_tier_runs_isolated_without_tools_in_its_own_empty_directory.
- The answer is the FIRST assistant message with text, not the `result` record: when a Stop hook
  blocks the end of a turn, `result` holds the reply to the hook. Pinned by
  test_the_first_reply_is_the_answer_not_a_later_one_and_keeps_its_line_breaks.
- A run that shows tools, MCP servers, memory, hooks, another model or a CLI notice is VOID, never an
  answer: it did not answer from the excerpt alone. Pinned by
  test_a_run_that_is_not_a_clean_answer_is_void.
- An excerpt marker must match exactly one place, since a wrong excerpt makes the arm worthless
  without showing it. Pinned by test_an_excerpt_that_is_not_exactly_one_place_is_refused.
- The prompt never holds the ref or a path of this machine, so a probe cannot tell which arm it is.
  Pinned by test_an_excerpt_at_a_ref_shows_the_committed_text_not_the_working_tree.
- A quote is compared with whitespace, `*` and backticks ignored, because skill text is wrapped and a
  model rejoins the lines. A miss is reported for a person to judge, not used to void the run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, BinaryIO

_PLUGIN = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(_PLUGIN / "hooks"), str(_PLUGIN / "skills" / "compuse-toolbox" / "scripts")]

from _cli_envelope import (  # noqa: E402 - needs the sys.path entry above
    EXIT_ERROR,
    EXIT_NO,
    EXIT_YES,
    EnvelopeArgumentParser,
    emit,
    guarded,
)
from process_tree import end_tree  # noqa: E402 - needs the sys.path entry above
from tell_chars import code_line_flags, split_lines  # noqa: E402 - needs the sys.path entry above

__all__ = ["Arm", "ArmStatus", "Excerpt", "ProbeError", "Quote", "build_prompt", "cut", "main", "run_cli"]

COMMAND = "skill_probe"
DEFAULT_TIERS = ("opus", "haiku")
CLAUDE_ARGS = ("-p", "--tools", "", "--safe-mode", "--no-session-persistence",
               "--output-format", "stream-json", "--verbose", "--model")
SYNTHETIC_MODEL = "<synthetic>"  # the CLI's own notices: a usage limit, an API error
_STDERR_TAIL = 2000
_DEEPEST_HEADING = 6
_HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_QUOTE_LINE = re.compile(r"^[\W_]*quote[*_]*:[*_]*[ \t]*(.*)$", re.IGNORECASE)
_GAPS = re.compile(r"skill gaps", re.IGNORECASE)

_INTRO = ("Answer the questions at the end from the texts between the BEGIN and END lines only. "
          "You have no tools and need none.")
_REPLY_RULES = """For every question give your answer, then on a line of its own either
Quote: "<the governing sentence, copied exactly from the texts>"
or, when no sentence of the texts governs it,
Quote: NONE

End your reply with a section headed "Skill gaps": what you could not turn into a concrete action,
what you had to guess, and anywhere the text was silent or said two different things."""


class ProbeError(Exception):
    """The probe could not be built: a bad excerpt, ref or questions file."""


class ArmStatus(StrEnum):
    """Whether a tier's run counts."""

    ANSWERED = "answered"
    VOID = "void"


@dataclass(frozen=True, slots=True)
class Excerpt:
    """One piece of the text under test, with the name the prompt gives it."""

    label: str
    text: str


@dataclass(frozen=True, slots=True)
class Quote:
    """One quote line of a reply; `text` is None for NONE, which always counts as found."""

    text: str | None
    found: bool


@dataclass(frozen=True, slots=True)
class Arm:
    """One tier's run: its answer, or why it is void."""

    tier: str
    status: ArmStatus
    answer: str = ""
    model: str = ""
    cost_usd: float | None = None
    reason: str = ""
    stderr: str = ""
    quotes: tuple[Quote, ...] = ()
    findings: tuple[str, ...] = ()


@dataclass(slots=True)
class _Stream:
    """What the stream records of one run said, filled in one pass."""

    init: dict[str, Any] | None = None
    hooked: bool = False
    answer_id: str | None = None
    model: str = ""
    texts: list[str] = field(default_factory=list[str])
    result: dict[str, Any] | None = None


# ---- the text under test -----------------------------------------------------------------------

def _heading(line: str) -> tuple[int, str] | None:
    match = _HEADING.match(line)
    return (len(match[1]), match[2]) if match else None


def _matches(line: str, marker: str) -> bool:
    heading = _heading(line)
    return line.strip() == marker or (heading is not None and heading[1] == marker)


def _places(lines: Sequence[str], in_code: Sequence[bool], marker: str) -> list[int]:
    """The lines a marker names: a whole heading or line first, else every line starting with it."""
    prose = [i for i, code in enumerate(in_code) if not code]
    exact = [i for i in prose if _matches(lines[i], marker)]
    return exact or [i for i in prose if lines[i].lstrip().startswith(marker)]


def _section_end(lines: Sequence[str], in_code: Sequence[bool], start: int, level: int) -> int:
    for i in range(start + 1, len(lines)):
        heading = None if in_code[i] else _heading(lines[i])
        if heading and heading[0] <= level:
            return i
    return len(lines)


def cut(text: str, start: str, end: str | None = None) -> str:
    """Cut one section or slice out of Markdown text.

    Args:
        text: The whole document.
        start: A heading's title, a whole line, or the start of a line, outside code fences.
        end: The line to stop before, named the same way; the first match after the start counts.
            Without it a heading's whole section is cut, and any other start runs to the next heading.

    Returns:
        The lines from the start up to, not including, the end, without blank lines at either side.

    Raises:
        ProbeError: The start is not exactly one place, or the end is missing.
    """
    lines = split_lines(text)
    in_code = code_line_flags(lines)
    places = _places(lines, in_code, start)
    if not places:
        titles = [h[1] for line, code in zip(lines, in_code, strict=True) if not code and (h := _heading(line))]
        raise ProbeError(f"no heading or line starts with {start!r}. For text that is new in the working "
                         f"tree, name the section around it. Headings: {'; '.join(titles) or 'none'}")
    if len(places) > 1:
        raise ProbeError(f"{start!r} names {len(places)} places (lines {', '.join(str(i + 1) for i in places)})")
    first = places[0]
    if end is None:
        heading = _heading(lines[first])
        last = _section_end(lines, in_code, first, heading[0] if heading else _DEEPEST_HEADING)
    else:
        later = [i for i in _places(lines, in_code, end) if i > first]
        if not later:
            raise ProbeError(f"nothing named {end!r} comes after it, looking from {start!r}")
        last = later[0]
    return "\n".join(lines[first:last]).strip("\n")


def _read(path: Path, ref: str | None) -> str:
    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    if ref is None:
        return path.read_text(encoding="utf-8")
    # A GIT_DIR inherited from a hook would point git at another repository.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    shown = subprocess.run(["git", "-C", str(path.parent), "show", f"{ref}:./{path.name}"],
                           capture_output=True, env=env, check=False)
    if shown.returncode:
        raise ProbeError(f"git show {ref}:{path.name}: {shown.stderr.decode('utf-8', 'replace').strip()}")
    return shown.stdout.decode("utf-8")


def load_excerpt(spec: str, ref: str | None) -> Excerpt:
    """Read one `PATH`, `PATH::START` or `PATH::START::END` at a ref, or from the working tree."""
    name, _, markers = spec.partition("::")
    start, _, end = markers.partition("::")
    path = Path(name).absolute()
    try:
        text = _read(path, ref)
    except (OSError, UnicodeDecodeError) as exc:
        raise ProbeError(f"cannot read {name}: {exc}") from exc
    label = f"{path.parent.name}/{path.name}"
    if not start:
        return Excerpt(f"{label}, the whole file", text.strip("\n"))
    try:
        return Excerpt(f"{label}, from {start!r}", cut(text, start, end or None))
    except ProbeError as exc:
        raise ProbeError(f"{name}: {exc}") from exc


def build_prompt(excerpts: Sequence[Excerpt], questions: str) -> str:
    """Put the excerpts, the questions and the reply rules into one prompt.

    Examples:
        >>> print(build_prompt([Excerpt("demo/SKILL.md", "Text.")], "Q1. What?").splitlines()[4])
        Text.
    """

    import hashlib  # noqa: PLC0415 - slow to import, so loaded where it is used

    parts = [_INTRO, ""]
    for number, excerpt in enumerate(excerpts, 1):
        # The digest keeps a BEGIN or END line that the text itself holds from closing the block.
        mark = f"TEXT {number} {hashlib.sha256(excerpt.text.encode()).hexdigest()[:8]}"
        parts += [f"===== BEGIN {mark}: {excerpt.label} =====", "", excerpt.text, "", f"===== END {mark} =====", ""]
    return "\n".join([*parts, "Questions:", "", questions.strip("\n"), "", _REPLY_RULES, ""])


# ---- one run -----------------------------------------------------------------------------------

def _records(lines: Iterable[bytes]) -> Iterator[dict[str, Any]]:
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            yield record


def _take_message(seen: _Stream, message: dict[str, Any]) -> None:
    texts = [b["text"] for b in message.get("content", []) if b.get("type") == "text" and b["text"].strip()]
    if not texts:
        return
    if seen.answer_id is None:
        seen.answer_id, seen.model = message.get("id", ""), message.get("model", "")
    if message.get("id", "") == seen.answer_id:
        seen.texts += texts


def _read_stream(source: BinaryIO) -> _Stream:
    seen = _Stream()
    for record in _records(source):
        match record.get("type"), str(record.get("subtype", "")):
            case "system", "init":
                seen.init = seen.init or record
            case "system", subtype if subtype.startswith("hook"):
                seen.hooked = True
            case "assistant", _:
                _take_message(seen, record["message"])
            case "result", _:
                seen.result = record
            case _:
                pass
    return seen


def _isolation_fault(seen: _Stream) -> str:
    if seen.init is None:
        return "no init record in the output"
    if seen.init.get("tools"):
        return f"the session had tools: {len(seen.init['tools'])}"
    if seen.init.get("mcp_servers"):
        return f"the session had MCP servers: {len(seen.init['mcp_servers'])}"
    if seen.init.get("memory_paths"):
        return "the session had memory instructions"
    return "a hook ran in the session" if seen.hooked else ""


def _answer_fault(seen: _Stream, tier: str) -> str:
    if seen.result is None:
        return "no result record: the run did not finish"
    if seen.result.get("is_error"):
        return f"the run ended in an error: {seen.result.get('result') or seen.result.get('subtype')}"
    if not seen.texts:
        return "the reply holds no text"
    if seen.model == SYNTHETIC_MODEL:
        return f"a notice of the CLI (model {SYNTHETIC_MODEL}), not an answer: {seen.texts[0][:200]}"
    if tier.partition("[")[0] not in seen.model:
        return f"answered by {seen.model or 'an unnamed model'}, not {tier}"
    return ""


def _run_claude(command: Sequence[str], prompt: str, room: Path, timeout: float) -> int | None:
    """Run claude in `room/cwd`, its streams in files beside it; None when the timeout ended it.

    Files, not pipes: a process that survives the kill would hold a pipe open and block the read.
    """

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    (room / "cwd").mkdir()
    (room / "in").write_bytes(prompt.encode("utf-8"))
    with (room / "in").open("rb") as source, (room / "out").open("wb") as out, (room / "err").open("wb") as err:
        proc = subprocess.Popen([*command], cwd=room / "cwd", stdin=source, stdout=out, stderr=err)
        try:
            return proc.wait(timeout)
        except subprocess.TimeoutExpired:
            end_tree(proc.pid)
            proc.wait()
            return None


def _judge_run(tier: str, code: int | None, room: Path, timeout: float) -> Arm:
    with (room / "out").open("rb") as source:
        seen = _read_stream(source)
    left = sorted(p.name for p in (room / "cwd").iterdir())
    if code is None:
        reason = f"no answer within {timeout:g} s"
    elif code:
        reason = f"claude ended with exit code {code}"
    else:
        reason = _isolation_fault(seen) or _answer_fault(seen, tier)
        reason = reason or (f"the session wrote files: {', '.join(left)}" if left else "")
    cost = (seen.result or {}).get("total_cost_usd")
    if reason:
        stderr = (room / "err").read_bytes()[-_STDERR_TAIL:].decode("utf-8", "replace")
        return Arm(tier, ArmStatus.VOID, model=seen.model, cost_usd=cost, reason=reason, stderr=stderr)
    return Arm(tier, ArmStatus.ANSWERED, answer="\n".join(seen.texts), model=seen.model, cost_usd=cost)


def run_arm(command: Sequence[str], tier: str, prompt: str, timeout: float) -> Arm:
    """Ask one tier; a run that is not a clean answer comes back as void with its reason."""

    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    with tempfile.TemporaryDirectory(prefix="skill-probe-", ignore_cleanup_errors=True) as name:
        room = Path(name)
        try:
            code = _run_claude([*command, *CLAUDE_ARGS, tier], prompt, room, timeout)
        except OSError as exc:
            return Arm(tier, ArmStatus.VOID, reason=f"could not start claude: {exc}")
        return _judge_run(tier, code, room, timeout)


def ask_all(command: Sequence[str], tiers: Sequence[str], prompt: str, timeout: float) -> list[Arm]:
    """Ask every tier at the same time; the arms come back in the order of the tiers."""

    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415 - slow to import, so loaded where it is used

    def ask(tier: str) -> Arm:
        return run_arm(command, tier, prompt, timeout)

    with ThreadPoolExecutor(len(tiers)) as pool:
        return list(pool.map(ask, tiers))


# ---- checking a reply --------------------------------------------------------------------------

def _plain(text: str) -> str:
    text = text.translate(str.maketrans({"\u201c": '"', "\u201d": '"', "\u2019": "'", "*": None, "`": None}))
    return " ".join(text.split())


def _in_order(pieces: Iterable[str], shown: str) -> bool:
    at = 0
    for piece in pieces:
        at = shown.find(piece, at)
        if at < 0:
            return False
        at += len(piece)
    return True


def _quote_texts(answer: str) -> Iterator[str]:
    """The text after each `Quote:`, over the following lines while an opened quote is not closed."""
    lines = iter(answer.splitlines())
    for line in lines:
        match = _QUOTE_LINE.match(line)
        if not match:
            continue
        text = _plain(match[1])
        while text.startswith('"') and text.count('"') < 2:
            more = next(lines, "")
            if not more.strip():
                break
            text = f"{text} {_plain(more)}"
        yield text


def _holds(shown: Sequence[str], text: str) -> bool:
    """Whether one shown text holds the quote, its parts around an ellipsis in order."""
    pieces = [p.strip() for p in re.split(r"\[?(?:\.\.\.|\u2026)\]?", text) if p.strip()]
    return bool(pieces) and any(_in_order(pieces, s) for s in shown)


def check_quotes(answer: str, excerpts: Sequence[Excerpt]) -> tuple[Quote, ...]:
    """Look up every quote of a reply in the shown texts."""
    shown = [_plain(e.text) for e in excerpts]
    quotes: list[Quote] = []
    for raw in _quote_texts(answer):
        if raw.rstrip(".").upper() == "NONE":
            quotes.append(Quote(None, True))
            continue
        # From the first quote mark to the last: the quoted text may hold quote marks of its own,
        # and a note may follow it. Several quotes on one line only fit when read one by one.
        whole = raw[raw.find('"') + 1:raw.rfind('"')].strip() if raw.count('"') > 1 else raw.strip('"').strip()
        parts = re.findall(r'"([^"]+)"', raw)
        found = _holds(shown, whole) or (len(parts) > 1 and all(_holds(shown, p) for p in parts))
        quotes.append(Quote(whole, found))
    return tuple(quotes)


def _checked(arm: Arm, excerpts: Sequence[Excerpt]) -> Arm:
    if arm.status is ArmStatus.VOID:
        return arm
    quotes = check_quotes(arm.answer, excerpts)
    findings = [f"quote not in the shown text: {q.text!r}" for q in quotes if not q.found]
    if not quotes:
        findings.append("the reply has no Quote line")
    if not _GAPS.search(arm.answer):
        findings.append('the reply has no "Skill gaps" section')
    return Arm(arm.tier, arm.status, arm.answer, arm.model, arm.cost_usd, quotes=quotes, findings=tuple(findings))


# ---- the command line --------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    parser = EnvelopeArgumentParser(
        prog=COMMAND, description="Ask models questions about skill text, headless and without tools.",
        epilog="Exit 0: all answered. 1: a void run, a quote not in the text, or a missing part. 2: could not run. "
               "The exit code does not say whether an answer is right.")
    parser.add_argument("--excerpt", action="append", required=True, metavar="PATH[::START[::END]]",
                        help="text to show: a whole file, the section of the heading START, or the lines from START "
                             "up to END or the next heading (each a heading title or the start of a line); "
                             "repeat for more")
    parser.add_argument("--questions", required=True, type=Path, metavar="FILE",
                        help="the questions, sent word for word: keep expected answers out of this file")
    parser.add_argument("--ref", help="read the excerpts at this git ref (the RED side); default: the working tree")
    parser.add_argument("--model", action="append", metavar="TIER",
                        help=f"a model alias or id; repeat for more (default: {' and '.join(DEFAULT_TIERS)})")
    parser.add_argument("--timeout", type=float, default=600.0, metavar="SECONDS", help="per run (default: 600)")
    parser.add_argument("--out", type=Path, metavar="DIR", help="also write each answer to DIR/<tier>.txt")
    parser.add_argument("--dry-run", action="store_true", help="print the prompt and start nothing")
    parser.add_argument("--json", action="store_true", help="print the {ok, command, data, skipped} envelope")
    return parser


def _load_questions(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ProbeError(f"cannot read the questions: {exc}") from exc
    if not text.strip():
        raise ProbeError(f"no questions in {path}")
    return text


def _report(arm: Arm) -> str:
    if arm.status is ArmStatus.VOID:
        tail = f"\n{arm.stderr.strip()}" if arm.stderr.strip() else ""
        return f"===== {arm.tier}: VOID, {arm.reason} ====={tail}"
    notes = "".join(f"\n! {finding}" for finding in arm.findings)
    return f"===== {arm.tier} ({arm.model}) =====\n{arm.answer}{notes}"


def _write_answers(arms: Iterable[Arm], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for arm in arms:
        if arm.status is ArmStatus.ANSWERED:
            name = re.sub(r"[^\w.-]", "_", arm.tier)
            (folder / f"{name}.txt").write_text(arm.answer, encoding="utf-8", newline="\n")


def _exit_code(arms: Sequence[Arm]) -> int:
    void = sum(arm.status is ArmStatus.VOID for arm in arms)
    if void == len(arms):
        return EXIT_ERROR
    return EXIT_NO if void or any(arm.findings for arm in arms) else EXIT_YES


def _fail(message: str, *, as_json: bool) -> int:
    print(f"{COMMAND}: {message}", file=sys.stderr)
    return emit(EXIT_ERROR, COMMAND, error=message) if as_json else EXIT_ERROR


def run_cli(argv: Sequence[str] | None = None, *, command: Sequence[str] | None = None) -> int:
    """Build the prompt, ask every tier, report.

    Args:
        argv: The argument list; None means sys.argv[1:].
        command: The program to run in place of the `claude` on PATH, with its leading arguments.

    Returns:
        0, 1 or 2, as the module docstring says.
    """

    import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used

    args = _parser().parse_args(argv)
    try:
        excerpts = [load_excerpt(spec, args.ref) for spec in args.excerpt]
        prompt = build_prompt(excerpts, _load_questions(args.questions))
    except ProbeError as exc:
        return _fail(str(exc), as_json=args.json)
    if args.dry_run:
        if args.json:
            return emit(EXIT_YES, COMMAND, {"prompt": prompt})
        print(prompt)
        return EXIT_YES
    if command is None:
        found = shutil.which("claude")
        if found is None:
            return _fail("claude is not on PATH", as_json=args.json)
        command = (found,)
    tiers: list[str] = list(dict.fromkeys(args.model or DEFAULT_TIERS))
    arms = [_checked(arm, excerpts) for arm in ask_all(command, tiers, prompt, args.timeout)]
    if args.out:
        _write_answers(arms, args.out)
    code = _exit_code(arms)
    if args.json:
        data = {"arms": [asdict(arm) for arm in arms], "excerpts": [e.label for e in excerpts],
                "prompt_chars": len(prompt)}
        return emit(code, COMMAND, data, error="every run is void" if code == EXIT_ERROR else None)
    print("\n\n".join(_report(arm) for arm in arms))
    return code


@guarded(COMMAND)
def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line with the installed `claude`."""
    return run_cli(argv)


if __name__ == "__main__":
    sys.exit(main())
