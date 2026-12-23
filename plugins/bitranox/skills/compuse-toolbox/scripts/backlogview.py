# /// script
# requires-python = ">=3.14"
# ///
"""What is open, and in what state? One row per OPEN-WORK.md item, with the state its fields say.

Why: a "what next / show open" answer built from `grep | cut -c1-170` over several backlogs shows
only each item's head (the what). An item's STATE lives later, in its `open:` and `next:` fields -
"shipped: ... left: the user's verdict on the paper test" - so a cut listing relays a shipped item
waiting on the user as the biggest piece of open work.

For every open item (`- [ ] (date) [rank] ORIGIN: what | size: | open: | next:`) this prints the
rank, origin, a STATE read from the open:/next: fields, the head shortened, and the opening of the
open: field, which is never cut away, plus the due: field of a time-gated item. States come from a
closed vocabulary, matched in the fields only (a head saying "shipped in 0.1.0" describes the
defect, not the item):

* SHIPPED   - shipped, deployed, released, merged, done: in open:/next:
* WAITING   - waits on the user: "ask the user", "the user's verdict/go/answer", "needs your go",
  "waiting on the user", "blocked on the user", or a next: that starts with "ask"
* DEFERRED  - "deferred" (by whom is in the field)
* DECIDE    - origin DECIDE, or "not decided"
* BLOCKED   - blocked, or waits for/on something
* work      - none of the above: work that can start

An item may carry several states; read the whole line before acting on any of them.

Run: `uv run scripts/backlogview.py PATH [PATH ...] [--ref origin/main] [--width 90] [--json]`

PATH is an OPEN-WORK.md file or a directory holding one (a repo root). With --ref the file is read
from that git ref of the directory's repository (a main checkout can lag its origin). A backlog
that ref does not hold (untracked or gitignored) but that exists on disk is read from disk instead,
with one stderr line saying so; a ref that does not resolve is still refused.

Exit 0 when every backlog was read; 2 when one could not be read, or holds open-item lines of which
none parsed - a listing that examined nothing is a refusal, never an empty backlog. `--json` prints
{ok, command, data, skipped} on every exit, a usage error included.

Decisions:
    - A backlog the --ref does not hold, but which exists on disk, is read from disk with one
      stderr note, while a ref that does not resolve is refused. Why: a gitignored backlog has no
      committed copy to read, and refusing it made --ref unusable on every repo that keeps its
      backlog untracked; a mistyped ref must not fall back silently to the working tree. Decided
      by exit codes, never git's message text. Evidence: argued. Reopen if: a caller needs the
      fallback off. Pinned by:
      tests/test_backlogview.py::test_backlog_not_in_the_ref_is_read_from_disk_with_one_note,
      tests/test_backlogview.py::test_a_ref_that_does_not_resolve_is_still_refused
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path

import backlogcheck as B
from _cli_envelope import EXIT_ERROR, EXIT_YES, EnvelopeArgumentParser, emit, guarded

__all__ = [
    "Backlog",
    "Row",
    "State",
    "ViewError",
    "main",
    "parse_backlog",
    "read_text",
    "render",
    "split_fields",
    "states_of",
]

COMMAND = "backlogview"
BACKLOG_NAME = "OPEN-WORK.md"
DEFAULT_WIDTH = 90
OPEN_WIDTH = 120

_ORIGIN = re.compile(r"^(?P<origin>[A-Z]+):\s*(?P<rest>.*)$")
_FIELD = re.compile(r"\s\|\s(?P<key>size|open|next|due|done|also[^:|]{0,30}):\s*", re.IGNORECASE)
_NEXT_ASKS = re.compile(r"^\s*ask\b", re.IGNORECASE)


class State(StrEnum):
    """An item's state, in the order a row lists them."""

    SHIPPED = "SHIPPED"
    WAITING = "WAITING"
    DEFERRED = "DEFERRED"
    DECIDE = "DECIDE"
    BLOCKED = "BLOCKED"
    WORK = "work"


_STATE_RULES: tuple[tuple[State, re.Pattern[str]], ...] = (
    (State.SHIPPED, re.compile(r"\b(shipped|deployed|released|merged)\b|\bdone:", re.IGNORECASE)),
    (
        State.WAITING,
        re.compile(
            r"\bask the user\b|\bthe user'?s (verdict|go|answer|decision)\b"
            r"|\bneeds? your (go|answer|decision)\b"
            r"|\bwaiting (on|for) the user\b|\bblocked on the user\b",
            re.IGNORECASE,
        ),
    ),
    (State.DEFERRED, re.compile(r"\bdeferred\b", re.IGNORECASE)),
    (State.DECIDE, re.compile(r"\bnot decided\b", re.IGNORECASE)),
    (State.BLOCKED, re.compile(r"\bblocked\b|\bwaits? (for|on)\b", re.IGNORECASE)),
)
_ORDER = tuple(State)


class ViewError(Exception):
    """A backlog could not be read; never to be shown as an empty one (exit 2)."""


@dataclass(frozen=True)
class Row:
    rank: int | None
    since: str | None
    origin: str
    head: str
    states: tuple[State, ...]
    open: str
    next: str
    line: int
    due: str = ""


@dataclass
class Backlog:
    source: str
    rows: list[Row] = field(default_factory=list)


def split_fields(body: str) -> tuple[str, dict[str, str]]:
    """The head (up to the first ` | key:`) and each named field's text; repeats are appended."""
    marks = list(_FIELD.finditer(body))
    head = body[: marks[0].start()] if marks else body
    fields: dict[str, str] = {}
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        key = mark["key"].lower().split()[0]
        text = body[mark.end() : end].strip()
        fields[key] = f"{fields[key]} {text}".strip() if key in fields else text
    return head.strip(), fields


def states_of(origin: str, open_text: str, next_text: str) -> tuple[State, ...]:
    """The states the open:/next: fields (and the origin) state; (State.WORK,) for none."""
    text = f"{open_text} {next_text}"
    found = [state for state, rule in _STATE_RULES if rule.search(text)]
    if _NEXT_ASKS.match(next_text) and State.WAITING not in found:
        found.append(State.WAITING)
    if origin == State.DECIDE and State.DECIDE not in found:
        found.append(State.DECIDE)
    return tuple(sorted(found, key=_ORDER.index)) or (State.WORK,)


def row_of(item: B.Item) -> Row:
    head, fields = split_fields(item.body)
    match = _ORIGIN.match(head)
    origin, what = (match["origin"], match["rest"]) if match else ("?", head)
    open_text, next_text = fields.get("open", ""), fields.get("next", "")
    return Row(
        item.rank,
        item.since,
        origin,
        what,
        states_of(origin, open_text, next_text),
        open_text,
        next_text,
        item.first_line,
        fields.get("due", ""),
    )


def parse_backlog(text: str, source: str) -> Backlog:
    items = B.parse_items(text)
    if B.count_open_lines(text) and not items:
        raise ViewError(f"{source}: it holds open-item lines but none parsed")
    return Backlog(source=source, rows=[row_of(item) for item in items])


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            env=B.git_env(),
        )
    except OSError as exc:
        raise ViewError(f"cannot run git: {exc}") from None


def _absent_from_ref(repo: Path, ref: str, rel: str) -> bool:
    """True when REF resolves to a commit that holds no REL: the backlog is untracked there.

    Decided by exit codes, never git's message text: a ref that does not resolve stays a refusal.
    """
    if _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode != 0:
        return False
    return _git(repo, "cat-file", "-e", f"{ref}:{rel}").returncode != 0


def _read_disk(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8")
    except OSError as exc:
        raise ViewError(f"{file}: {exc.strerror or exc}") from None


def read_text(path: Path, ref: str | None) -> tuple[str, str, str | None]:
    """(text, source label, note) of PATH's backlog, from the working tree or from REF.

    A backlog REF does not hold (untracked or gitignored) but that exists on disk is read from
    disk, with a note saying so; the note is None otherwise. Raises ViewError.
    """
    file = path / BACKLOG_NAME if path.is_dir() else path
    if ref is None:
        return _read_disk(file), str(file), None
    repo = file.parent
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise ViewError(f"{repo}: not in a git repository, so --ref {ref} cannot be read")
    rel = file.resolve().relative_to(Path(top.stdout.strip()).resolve()).as_posix()
    shown = _git(repo, "show", f"{ref}:{rel}")
    if shown.returncode == 0:
        return shown.stdout, f"{file} @ {ref}", None
    if file.is_file() and _absent_from_ref(repo, ref, rel):
        note = f"{file}: not in {ref}, read from disk"
        return _read_disk(file), f"{file} (on disk: not in {ref})", note
    raise ViewError(f"{file}: git show {ref}:{rel} failed: {shown.stderr.strip()}")


def _short(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3].rstrip() + "..."


def render(backlogs: Sequence[Backlog], *, width: int) -> str:
    lines: list[str] = []
    for backlog in backlogs:
        lines.append(f"== {backlog.source} ({len(backlog.rows)} open)")
        for row in backlog.rows:
            rank = f"[{row.rank}]" if row.rank is not None else "[-]"
            states = "+".join(row.states)
            lines.append(f"{rank:<6} {row.origin:<6} {states:<16} {_short(row.head, width)}")
            if row.open:
                lines.append(f"{'':<30}open: {_short(row.open, OPEN_WIDTH)}")
            if State.WAITING in row.states and row.next:
                lines.append(f"{'':<30}next: {_short(row.next, OPEN_WIDTH)}")
            if row.due:
                lines.append(f"{'':<30}due: {_short(row.due, OPEN_WIDTH)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _parser() -> EnvelopeArgumentParser:
    parser = EnvelopeArgumentParser(
        prog=COMMAND, envelope_command=COMMAND, description=(__doc__ or COMMAND).splitlines()[0]
    )
    parser.add_argument(
        "paths", nargs="+", type=Path, help="an OPEN-WORK.md file, or a directory holding one"
    )
    parser.add_argument(
        "--ref", default=None, help="read each backlog from this git ref of its repository"
    )
    parser.add_argument(
        "--width",
        type=int,
        default=DEFAULT_WIDTH,
        help=f"columns of the head shown per row (default {DEFAULT_WIDTH})",
    )
    parser.add_argument("--json", action="store_true", help="print the JSON envelope")
    return parser


def _read_all(args: argparse.Namespace) -> tuple[list[Backlog], list[str]]:
    backlogs: list[Backlog] = []
    notes: list[str] = []
    for path in args.paths:
        text, source, note = read_text(path, args.ref)
        backlogs.append(parse_backlog(text, source))
        notes.extend([note] if note else [])
    return backlogs, notes


@guarded(COMMAND)
def main(argv: Sequence[str] | None = None) -> int:
    """List every backlog; an unreadable one exits 2, never 1."""
    args = _parser().parse_args(argv)
    try:
        backlogs, notes = _read_all(args)
    except ViewError as exc:
        if args.json:
            emit(EXIT_ERROR, COMMAND, error=str(exc))
        print(f"{COMMAND}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    for note in notes:
        print(f"{COMMAND}: {note}", file=sys.stderr)
    if args.json:
        data = {
            "backlogs": [
                {"source": b.source, "rows": [asdict(r) for r in b.rows]} for b in backlogs
            ]
        }
        return emit(EXIT_YES, COMMAND, data)
    sys.stdout.write(render(backlogs, width=args.width))
    return EXIT_YES


if __name__ == "__main__":
    sys.exit(main())
