#!/usr/bin/env python3
"""abjudge: build the dir a blind judge reads, from finished A/B arms, with nothing naming the arm.

  abjudge.py --arm <run_dir>/arms/<label> [--arm ...] --out <new dir> --key <file outside it>
             [--exclude PATHSPEC ...] [--name-term TEXT ...] [--json]

Writes <out>/solution-A, -B, ... in a random order, each with diff.patch (base to tip), tree/ (the
whole tip) and statements.md (commit messages oldest first, the last message, any decision log),
and the key file that says which solution is which arm and holds every dropped line. Arms may come
from several run dirs; all must start from one base commit.

What names an arm: the run name, an abx/ branch, the arm label (r1-V1), "arm C", "variant V1", a
path through the run dir or the arm's worktree, the skill under test, a variant's markers, and
each --name-term (words the profile cannot know, such as "cheap mode").

  statements   a line naming one is DROPPED; a finding id (F1, FM-2) is removed and its line kept
  diff, tree   the name becomes one placeholder and no line is lost; a word that is ordinary code
               as often as a name (V1, a marker, a --name-term) is left and LISTED for a person

A name broken over a line end counts too: both statement lines are dropped, and in added code the
second line is listed.

Exit 0: built, nothing left to read. Exit 1: built, and to_read or leaks lists places a person
must settle before a judge sees the dir. Exit 2: could not run, nothing written.

The exposure scan of the UNBLINDED tips stays a manual step: this tool hides such a defect.

Decisions:

- A code line is never dropped, and a bare variant id in code is listed, never replaced: judges
  rate the code, and V1 is an API version as often as an arm.
  Evidence: argued from the kinds of name a run leaves; pinned by
  test_a_bare_variant_name_in_added_code_is_listed_and_left.
  Reopen if: a real run lists more such lines than a person can read.
- Finding ids are cut out of a statement and the line stays.
  Evidence: measured on three real arms, where one arm's commit messages carried F1 to F3 on the
  lines holding its reasons; pinned by test_a_finding_id_is_removed_and_its_line_kept.
  Reopen if: a review method writes ids of another shape.
- A lone C is not an arm name.
  Evidence: measured, "C0 and C1 controls" in a real statement; pinned by
  test_the_reasons_around_a_dropped_line_stay.
- Rejected: dropping every line with a generic word such as review or performance. It removed real
  reasons from the statements the judge needs to rule on a departure.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import tarfile
from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import IO, NoReturn

from _ablib import (
    EXIT_ERROR,
    EXIT_NO,
    EXIT_YES,
    JsonObject,
    JsonValue,
    envelope,
    git,
    git_env,
    rglob_no_junction,
)
from abprofile import Profile, ProfileError, load_profile
from abstream import SYNTHETIC_MODEL

__all__ = ["CHUNK", "PLACEHOLDER", "JudgeDirError", "default_rng", "main", "member_target", "message_text", "strip_finding_ids"]

PLACEHOLDER = "REDACTED"
CHUNK = 1 << 16
# Longer than any name searched for: a path (4096 on Linux) in UTF-16.
OVERLAP = 1 << 13
# git's own test for a binary file: a NUL within the first 8000 bytes.
BINARY_PROBE = 8000
MAX_SOLUTIONS = 26
# Places listed per solution; more than this is a sign of a wrong --name-term, not a reading list.
MAX_TO_READ = 200
# Every arm's gate rewrites a lock file, and .bitranox holds the arm's own working notes.
DEFAULT_EXCLUDES = tuple(f":(exclude,glob)**/{name}" for name in (
    ".bitranox/**", "uv.lock", "poetry.lock", "Cargo.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml"))
# The workpiece's own attributes would hide a file (export-ignore) or rewrite one (export-subst).
SCRATCH_ATTRIBUTES = "* -export-ignore -export-subst -text -ident\n"

_ID = r"(?<![\w-])(?:(?:[A-Z]{2,12}-)?F\d{1,2}|FM-\d{1,3})(?![\w-])"
_IDS = rf"{_ID}(?:\s*(?:,|/|\+|&|\band\b)\s*{_ID})*"
_FINDING_IDS = re.compile(rf"\s*(?:\({_IDS}\)|{_IDS})")
_ORPHAN_COLON = re.compile(r"^([-*#>]*)\s*:\s*")
_PATH_TOKEN = re.compile(r"[^\s'\"`<>()\[\]{},;|=]+")
_ABSOLUTE = re.compile(r"^(?:[A-Za-z]:)?[/\\]")
_SEPARATOR = re.compile(r"([/\\]+)")
# What starts a wrapped line without belonging to its text: a diff's "+", indentation, a quote,
# list or comment mark.
_LINE_START = re.compile(r"[\s+>*#/|-]*")
# How much of each line a name broken over the line end is looked for in.
WRAP = 200


class JudgeDirError(RuntimeError):
    """The judge dir cannot be built; the message says why."""


class UsageError(ValueError):
    """The command line is wrong."""


def strip_finding_ids(line: str) -> str:
    """Cut review finding ids (F1, FM-2, PERF-F3, lists of them) out of a line, keeping its text.

    Examples:
        >>> strip_finding_ids("fix(store) (F1, F2): close the file")
        'fix(store): close the file'
        >>> strip_finding_ids("- F3: read in chunks")
        '- read in chunks'
        >>> strip_finding_ids("ruff F401 stays")
        'ruff F401 stays'
    """
    cut, hits = _FINDING_IDS.subn("", line)
    if not hits:
        return line
    return _ORPHAN_COLON.sub(lambda m: f"{m[1]} " if m[1] else "", cut).lstrip(" ")


def _bounded(alternatives: Iterable[str]) -> str:
    return rf"(?<![A-Za-z0-9])(?:{'|'.join(alternatives)})(?![A-Za-z0-9])"


def _spans_break(pattern: re.Pattern[str], before: str, after: str) -> bool:
    """Whether a name starts at the end of one line and ends on the next.

    Examples:
        >>> _spans_break(re.compile("cheap mode"), "ran in cheap", "  mode today")
        True
        >>> _spans_break(re.compile("cheap mode"), "ran in cheap mode", "today")
        False
    """
    tail, head = before.rstrip()[-WRAP:], _LINE_START.sub("", after, count=1)[:WRAP]
    if not tail or not head:
        return False
    for glue in (" ", "") if tail[-1] in "-_/" else (" ",):
        joined = tail + glue + head
        found = pattern.search(joined)
        while found:
            if found.start() < len(tail) and found.end() > len(tail) + len(glue):
                return True
            found = pattern.search(joined, found.start() + 1)
    return False


def _distinctive(name: str) -> bool:
    """A name no ordinary sentence or identifier spells: a run called "test" is not one."""
    return bool(re.search(r"[-_0-9]", name))


# --- the arms ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Arm:
    """One finished arm as abtest.py left it."""

    path: Path
    label: str
    run_dir: Path
    profile: Profile
    left_work: bool | None  # None when the run could not tell (abtest.py records a failed save so)

    @property
    def run(self) -> str:
        return self.run_dir.name


def _load_arm(path: Path) -> Arm:
    path = path.resolve()
    if path.parent.name != "arms":
        raise JudgeDirError(f"--arm {path}: not an arm dir (<run_dir>/arms/<label>)")
    if not (path / "bundle.git").is_file():
        raise JudgeDirError(f"--arm {path}: no bundle.git, so this arm committed nothing to judge")
    result: JsonValue = json.loads((path / "result.json").read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise JudgeDirError(f"{path / 'result.json'}: not a JSON object")
    saved = result.get("uncommitted")
    left = saved.get("left_work") if isinstance(saved, dict) else None
    run_dir = path.parent.parent
    return Arm(path=path, label=path.name, run_dir=run_dir, profile=load_profile(run_dir / "abtest.toml"),
               left_work=left if isinstance(left, bool) else None)


def _last_message(stream: Path) -> str:
    """The session's last text with its line breaks, from stream.jsonl.

    result.json's last_text is the same text joined on one line, where one name would drop it all.
    A subagent's message and a CLI notice are not the session's own words.
    """
    last = ""
    with stream.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                record: JsonValue = json.loads(line)
            except (ValueError, RecursionError):  # an arm killed mid-write tears its last line
                continue
            if isinstance(record, dict) and record.get("type") == "assistant" and not record.get("parent_tool_use_id"):
                last = message_text(record.get("message")) or last
    return last


def message_text(message: JsonValue) -> str:
    if not isinstance(message, dict) or message.get("model") == SYNTHETIC_MODEL:
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    blocks = content if isinstance(content, list) else []
    return "\n".join(text for b in blocks if isinstance(b, dict) and b.get("type") == "text"
                     and isinstance(text := b.get("text"), str)).strip()


def _load_arms(paths: list[str]) -> list[Arm]:
    arms = [_load_arm(Path(p)) for p in paths]
    if len({a.path for a in arms}) != len(arms):
        raise JudgeDirError("the same --arm is given twice")
    if len(arms) > MAX_SOLUTIONS:
        raise JudgeDirError(f"{len(arms)} arms; at most {MAX_SOLUTIONS} fit one judge dir")
    if len({a.profile.workpiece.base for a in arms}) != 1:
        raise JudgeDirError("the arms do not start from one base commit, so their diffs cannot be compared")
    return arms


# --- the names -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Names:
    """What names an arm, over ALL arms given, so every solution is cleaned by the same rules.

    Attributes:
        code: names replaced in the diff and the tree.
        statement: names that drop a line of the statements; a superset of code.
        listed: words left in added code and listed for a person, by the term shown.
        component: a path component that puts the path inside a run dir or an arm's worktree.
        home: the operator's home directory, or None when it is too short to be one.
        written: the names the finished dir may not hold, searched in lower-case bytes of any file.
    """

    code: re.Pattern[str]
    statement: re.Pattern[str]
    listed: tuple[tuple[str, re.Pattern[str]], ...]
    component: re.Pattern[str]
    home: re.Pattern[str] | None
    written: re.Pattern[bytes]

    def redact(self, text: str) -> tuple[str, int]:
        """The text with each name replaced by the placeholder, and how many were."""
        text, paths = self.redact_paths(text)
        text, names = self.code.subn(PLACEHOLDER, text)
        homes = 0
        if self.home is not None:
            text, homes = self.home.subn(PLACEHOLDER, text)
        return text, paths + names + homes

    def redact_paths(self, text: str) -> tuple[str, int]:
        """Replace an absolute path up to its last naming component; what follows is the reader's."""
        count = 0

        def cut(match: re.Match[str]) -> str:
            nonlocal count
            token = match[0]
            if not _ABSOLUTE.match(token):
                return token
            parts = _SEPARATOR.split(token)
            hits = [i for i, part in enumerate(parts) if self.component.search(part)]
            if not hits:
                return token
            count += 1
            return PLACEHOLDER + "".join(parts[hits[-1] + 1:])

        if not self.component.search(text):
            return text, 0
        return _PATH_TOKEN.sub(cut, text), count


def _in_base(repo: Path, base: str, name: str) -> bool:
    """Whether the workpiece already uses this name at the base, where it names no arm."""
    proc = git(repo, "grep", "-I", "-i", "-q", "-F", "-e", name, base)
    if proc.returncode not in (0, 1):
        raise JudgeDirError(f"cannot search the base commit: {proc.stderr.strip()}")
    return proc.returncode == 0


def _path_bytes(name: str, encoding: str) -> bytes:
    """A pattern for the name's bytes that takes either separator, doubled or not (as JSON escapes one)."""
    slashes = b"(?:" + b"|".join(re.escape(s.encode(encoding)) for s in "/\\") + b")+"
    return slashes.join(re.escape(part.encode(encoding, "surrogatepass")) for part in re.split(r"[/\\]+", name))


def _written(anywhere: set[str], as_word: set[str]) -> re.Pattern[bytes]:
    """The leak check's pattern: each name as UTF-8 or UTF-16 bytes.

    A long name counts anywhere, inside a longer word too, which the scrub's own patterns skip. A
    label is short ("r1-c" stands in "bar1-chart"), so it counts only where no letter or digit
    runs into it.
    """
    forms = [b"(?<![a-z0-9])" * bounded + _path_bytes(name.lower(), encoding) + b"(?![a-z0-9])" * bounded
             for names, bounded in ((anywhere, 0), (as_word, 1)) for name in sorted(names)
             for encoding in ("utf-8", "utf-16-le")]
    return re.compile(b"|".join([*forms, rb"(?<![a-z0-9])abx/"]))


def _names(arms: list[Arm], terms: list[str]) -> Names:
    workpiece = arms[0].profile.workpiece
    given = sorted({a.run for a in arms} | {a.profile.control.skill for a in arms}, key=len, reverse=True)
    sure = [n for n in given if _distinctive(n) and not _in_base(workpiece.repo, workpiece.base, n)]
    unsure = [n for n in given if n not in sure]
    ids = sorted({n for a in arms for n in a.profile.arm_names()}, key=len, reverse=True)
    variants = [n for n in ids if n != "C"]
    markers = sorted({m for a in arms for v in a.profile.variants for m in v.markers if m.strip()})
    any_id = "|".join(map(re.escape, ids))
    label = rf"r\d+[-_](?:{any_id})(?:\.attempt-\d+)?"
    runs = "|".join(re.escape(n) for n in sorted({a.run for a in arms}, key=len, reverse=True))
    code = [rf"(?:refs/heads/)?abx[-/](?:{runs})(?:[-/]{label})?", r"abx/[\w./-]+", label,
            rf"(?:arm|variant)[ _-](?:{any_id})", *(rf"(?:bitranox:)?{re.escape(n)}" for n in sure)]
    code_re = _bounded(code)
    drop = _bounded([*map(re.escape, unsure), *map(re.escape, markers), *map(re.escape, terms)] or ["(?!)"])
    case_sensitive_ids = _bounded(map(re.escape, variants))
    home = Path.home()
    return Names(
        code=re.compile(code_re, re.IGNORECASE),
        statement=re.compile(rf"(?i:{code_re})|(?i:{drop})|{case_sensitive_ids}"),
        listed=(*((t, re.compile(_bounded([re.escape(t)]), re.IGNORECASE)) for t in (*variants, *unsure, *markers, *terms)),
                ("finding id", re.compile(_ID))),
        component=re.compile(rf"(?i:{_bounded([label, *map(re.escape, sure)])})|^(?:{runs})$"),
        home=re.compile(r"[/\\]+".join(map(re.escape, re.split(r"[/\\]+", str(home)))) + r"(?![\w.-])") if len(home.parts) > 2 else None,
        written=_written({*sure, *(str(a.run_dir) for a in arms), *([str(home)] if len(home.parts) > 2 else [])},
                         {a.label for a in arms}))


# --- git, in a scratch repository ----------------------------------------------------------------

def _scratch_env() -> dict[str, str]:
    """No user or system config: a diff driver, an attributes file or colour there would change the output."""
    return {**git_env(), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_ATTR_NOSYSTEM": "1",
            "LC_ALL": "C"}


def _scratch_git(repo: Path, *args: str) -> str:
    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    proc = subprocess.run(["git", "-C", str(repo), *args], env=_scratch_env(), capture_output=True,  # nosec B603
                          text=True, encoding="utf-8", errors="surrogateescape", check=False)
    if proc.returncode != 0:
        raise JudgeDirError(f"git {args[0]} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


@contextmanager
def _git_stream(repo: Path, *args: str) -> Generator[IO[bytes]]:
    """git's stdout as a stream; raises when git failed, so a cut stream never reads as a whole one."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used
    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(["git", "-C", str(repo), *args], env=_scratch_env(),  # nosec B603
                                stdout=subprocess.PIPE, stderr=err)
        if proc.stdout is None:
            raise JudgeDirError("git gave no output stream")
        with proc.stdout as out:
            yield out
            while out.read(CHUNK):  # tar's padding after its last member; closing early would kill git
                pass
        if proc.wait() != 0:
            err.seek(0)
            raise JudgeDirError(f"git could not write the solution: {err.read().decode('utf-8', 'replace').strip()}")


def _scratch_repo(arm: Arm, where: Path) -> Path:
    """A bare repo holding the arm's bundled commits over the workpiece's objects; the workpiece is only read."""
    found = git(arm.profile.workpiece.repo, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    if found.returncode != 0:
        raise JudgeDirError(f"{arm.profile.workpiece.repo}: {found.stderr.strip()}")
    where.mkdir()
    _scratch_git(where, "init", "-q", "--bare")
    (where / "objects" / "info").mkdir(parents=True, exist_ok=True)
    (where / "objects" / "info" / "alternates").write_text(found.stdout.strip() + "\n", encoding="utf-8", newline="\n")
    (where / "info").mkdir(exist_ok=True)
    (where / "info" / "attributes").write_text(SCRATCH_ATTRIBUTES, encoding="utf-8", newline="\n")
    try:
        _scratch_git(where, "fetch", "-q", "--no-tags", str(arm.path / "bundle.git"), "HEAD:refs/heads/tip")
    except JudgeDirError as exc:
        raise JudgeDirError(f"{arm.path / 'bundle.git'}: the bundle cannot be read: {exc}") from exc
    return where


# --- writing one solution ------------------------------------------------------------------------

@dataclass(frozen=True)
class Place:
    """One place a person must look at."""

    solution: str
    file: str
    line: int | None
    term: str


@dataclass
class Counts:
    """What the scrub did to one solution, for the printed report: numbers only, no arm's name."""

    dropped_lines: int = 0
    redacted_in_statements: int = 0
    redacted_in_code: int = 0
    binary_files: int = 0


@dataclass
class Built:
    letter: str
    counts: Counts = field(default_factory=Counts)
    dropped: list[str] = field(default_factory=list[str])
    to_read: list[Place] = field(default_factory=list[Place])
    list_cut: bool = False
    notes: list[str] = field(default_factory=list[str])


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", "surrogateescape")


def _encode(text: str) -> bytes:
    return text.encode("utf-8", "surrogateescape")


@dataclass
class _Said:
    """A statement line held back until the next one shows whether a name runs over its end."""

    raw: str
    kept: str
    paths: int
    drop: bool


class _Solution:
    """Writes one arm into its solution dir."""

    def __init__(self, arm: Arm, names: Names, out: Path, letter: str) -> None:
        self.arm, self.names, self.out = arm, names, out
        self.built = Built(letter)
        self._held: _Said | None = None

    def write(self, repo: Path, excludes: list[str]) -> Built:
        self.out.mkdir()
        self._diff(repo, excludes)
        self._tree(repo, excludes)
        self._statements(repo)
        if self.arm.left_work is None:
            self.built.notes.append(f"solution-{self.built.letter}: the run did not record whether the arm left uncommitted work; see 'uncommitted' in its result.json")
        elif self.arm.left_work:
            self.built.notes.append(f"solution-{self.built.letter}: the arm left uncommitted work, which is not in this dir")
        return self.built

    def _redact_code(self, text: str) -> str:
        text, count = self.names.redact(text)
        self.built.counts.redacted_in_code += count
        return text

    def _diff(self, repo: Path, excludes: list[str]) -> None:
        args = ("-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff", "--no-textconv",
                self.arm.profile.workpiece.base, "refs/heads/tip", "--", ".", *excludes)
        in_hunk = new_file = False
        above = ""  # the added line directly above
        with _git_stream(repo, *args) as lines, (self.out / "diff.patch").open("wb") as fh:
            for number, raw in enumerate(lines, 1):
                text = _decode(raw)
                if text.startswith("diff --git "):
                    in_hunk = new_file = False
                elif text.startswith("@@"):
                    in_hunk = True
                elif not in_hunk and text.startswith("--- "):
                    new_file = text.startswith("--- /dev/null")
                text = self._redact_code(text)
                added = text if text.startswith("+") and (in_hunk or new_file) else ""
                if added:
                    self._list_words(number, added, above)
                above = added
                fh.write(_encode(text))

    def _list_words(self, number: int, text: str, above: str) -> None:
        for term, pattern in (*self.names.listed, ("a name broken over two lines", self.names.code)):
            if not (_spans_break(pattern, above, text) or (pattern is not self.names.code and pattern.search(text))):
                continue
            if len(self.built.to_read) < MAX_TO_READ:
                self.built.to_read.append(Place(self.built.letter, "diff.patch", number, term))
            elif not self.built.list_cut:
                self.built.list_cut = True
                self.built.notes.append(f"solution-{self.built.letter}: more than {MAX_TO_READ} places to read; the rest is not listed")

    def _tree(self, repo: Path, excludes: list[str]) -> None:
        root = self.out / "tree"
        root.mkdir()
        with _git_stream(repo, "archive", "--format=tar", "refs/heads/tip", "--", ".", *excludes) as stream, \
                tarfile.open(fileobj=stream, mode="r|", encoding="utf-8", errors="surrogateescape") as tar:
            for member in tar:
                if member.isdir():
                    continue
                target = member_target(root, self._redact_code(member.name))
                if target.exists():
                    raise JudgeDirError(f"two files of one solution get the same name after redaction: {target.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member) if member.isfile() else None
                if source is None:  # a link: a judge that followed it would leave the blind dir
                    target.write_bytes(_encode(self._redact_code(f"symbolic link to {member.linkname}\n")))
                    continue
                with source, target.open("wb") as fh:
                    self._copy(source, fh)

    def _copy(self, source: IO[bytes], fh: IO[bytes]) -> None:
        import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used

        head = source.read(BINARY_PROBE)
        if b"\0" in head:
            self.built.counts.binary_files += 1
            fh.write(head)
            shutil.copyfileobj(source, fh, CHUNK)
            return
        # The probe can end inside a line, so its last piece is completed before it is read as one.
        lines = (head + source.readline()).splitlines(keepends=True) if head else []
        for raw in lines:
            fh.write(_encode(self._redact_code(_decode(raw))))
        for raw in source:
            fh.write(_encode(self._redact_code(_decode(raw))))

    def _statements(self, repo: Path) -> None:
        with (self.out / "statements.md").open("wb") as fh:
            fh.write(b"# The author's statements\n\nLines that would say how this solution was made are left out.\n\n## Commit messages, oldest first\n")
            args = ("log", "--reverse", "--no-color", "--format=%x00%n%B", f"{self.arm.profile.workpiece.base}..refs/heads/tip")
            with _git_stream(repo, *args) as log:
                number = 0
                for raw in log:
                    if raw == b"\0\n":
                        number += 1
                        self._heading(fh, f"\n### Commit {number}\n\n")
                    else:
                        self._say(fh, _decode(raw))
            self._heading(fh, "\n## Last message\n\n")
            stream = self.arm.path / "stream.jsonl"
            last = _last_message(stream) if stream.is_file() else ""
            if not last:
                self.built.notes.append(f"solution-{self.built.letter}: no last message found in stream.jsonl")
            for line in last.splitlines():
                self._say(fh, line)
            for path in self._log_files():
                self._decision_log(fh, path)
            self._heading(fh, "")

    def _log_files(self) -> list[Path]:
        root = self.arm.path / "bitranox"
        return sorted(p for p in rglob_no_junction(root, "*") if p.is_file() and not p.is_symlink())

    def _decision_log(self, fh: IO[bytes], path: Path) -> None:
        name, _ = self.names.redact(path.relative_to(self.arm.path / "bitranox").as_posix())
        with path.open("rb") as source:
            if b"\0" in source.read(BINARY_PROBE):
                self.built.notes.append(f"solution-{self.built.letter}: a binary file of the decision log is left out")
                return
            source.seek(0)
            self._heading(fh, f"\n## Decision log: {name}\n\n")
            for raw in source:
                self._say(fh, _decode(raw))

    def _heading(self, fh: IO[bytes], text: str) -> None:
        self._write_held(fh)
        fh.write(_encode(text))

    def _say(self, fh: IO[bytes], line: str) -> None:
        """Take one statement line; it is written once the next one is known, unless it names the arm."""
        line = line.rstrip("\r\n")
        kept, paths = self.names.redact_paths(line)
        said = _Said(line, kept, paths, drop=bool(self.names.statement.search(kept)))
        if self._held is not None and _spans_break(self.names.statement, self._held.kept, kept):
            self._held.drop = said.drop = True
        self._write_held(fh)
        self._held = said

    def _write_held(self, fh: IO[bytes]) -> None:
        said, self._held = self._held, None
        if said is None:
            return
        if said.drop:
            self.built.counts.dropped_lines += 1
            self.built.dropped.append(said.raw)
            return
        kept, others = self.names.redact(said.kept)
        self.built.counts.redacted_in_statements += said.paths + others
        fh.write(_encode(strip_finding_ids(kept)) + b"\n")


def member_target(root: Path, name: str) -> Path:
    """Where a tar member goes below root.

    Raises:
        JudgeDirError: the name would leave root.
    """
    parts = Path(name).parts
    if not parts or Path(name).is_absolute() or Path(name).drive or ".." in parts:
        raise JudgeDirError(f"refusing a tree entry outside the tree: {name!r}")
    return root.joinpath(*parts)


# --- the check over what was written ---------------------------------------------------------------

def _leaks(root: Path, names: Names) -> Iterator[Place]:
    """Every file that still holds a name, read back as bytes: file names, binaries and UTF-16 included.

    Wider than the scrub on purpose (plain text search, no line and no encoding), so it can find
    what the scrub's own patterns miss.
    """
    for path in sorted(p for p in rglob_no_junction(root, "*") if p.is_file()):
        rel = path.relative_to(root)
        solution, inner = rel.parts[0].removeprefix("solution-"), "/".join(rel.parts[1:])
        if names.written.search(os.fsencode(inner).lower()) or _holds(path, names.written):
            yield Place(solution, inner, None, "a name of the run")


def _holds(path: Path, pattern: re.Pattern[bytes]) -> bool:
    """Whether the file holds the pattern, read in chunks that overlap by more than any name's length."""
    tail = b""
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            window = tail + chunk.lower()
            if pattern.search(window):
                return True
            tail = window[-OVERLAP:]
    return False


# --- the whole dir -------------------------------------------------------------------------------

def default_rng() -> random.Random:
    """The order must not be reproducible, or it could be worked out again from a seed."""
    return random.SystemRandom()


def _check_targets(out: Path, key: Path, arms: list[Arm], names: Names) -> None:
    if key == out or out in key.parents:
        raise JudgeDirError("--key must lie outside --out: the judge reads everything in --out")
    if any(a.run_dir == out or a.run_dir in out.parents for a in arms) or names.code.search(str(out)):
        raise JudgeDirError("--out names a run or lies inside its run dir; the judge sees that path, so choose a neutral one")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise JudgeDirError(f"--out {out}: exists and is not empty")
    if key.exists():
        raise JudgeDirError(f"--key {key}: exists; it may be the only record of an earlier order")


def _write_key(key: Path, arms: list[Arm], built: list[Built]) -> None:
    solutions = {b.letter: {"arm": str(a.path), "run": a.run, "label": a.label, "dropped": b.dropped}
                 for a, b in zip(arms, built, strict=True)}
    data = {"base": arms[0].profile.workpiece.base, "solutions": solutions}
    key.parent.mkdir(parents=True, exist_ok=True)
    with key.open("x", encoding="utf-8", newline="\n") as fh:
        # ASCII output: a statement that was not UTF-8 holds lone surrogates, which only escape here.
        fh.write(json.dumps(data, indent=1) + "\n")


def _build(args: argparse.Namespace, rng: random.Random) -> tuple[JsonObject, list[str], bool]:
    """Build the dir; returns the report, the notes, and whether a person must still read something."""

    import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used
    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    arms = _load_arms(args.arm)
    if any(not t.strip() for t in args.name_term):
        raise JudgeDirError("--name-term: an empty term would match every line")
    names = _names(arms, args.name_term)
    out, key = Path(args.out).resolve(), Path(args.key).resolve()
    _check_targets(out, key, arms, names)
    rng.shuffle(arms)
    excludes = [*DEFAULT_EXCLUDES, *(f":(exclude){p}" for p in args.exclude)]
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".blind-", dir=out.parent))
    try:
        built: list[Built] = []
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
            for i, arm in enumerate(arms):
                letter = chr(ord("A") + i)
                repo = _scratch_repo(arm, Path(scratch) / f"{letter}.git")
                built.append(_Solution(arm, names, staging / f"solution-{letter}", letter).write(repo, excludes))
        leaks = list(_leaks(staging, names))
        _write_key(key, arms, built)
        if out.exists():
            out.rmdir()
        staging.chmod(0o755)  # mkdtemp makes it 0700, which another judge account could not read
        staging.rename(out)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    to_read = [place for b in built for place in b.to_read]
    report: JsonObject = {
        "out": str(out), "key": str(key),
        "solutions": {b.letter: asdict(b.counts) for b in built},
        "to_read": [asdict(p) for p in to_read], "leaks": [asdict(p) for p in leaks]}
    return report, [n for b in built for n in b.notes], bool(to_read or leaks)


# --- the command line ----------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:  # argparse's own exit would print no JSON envelope
        raise UsageError(message)


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(prog="abjudge.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", action="append", required=True, help="a finished arm, <run_dir>/arms/<label>; repeat it")
    ap.add_argument("--out", required=True, help="the dir to create for the judges")
    ap.add_argument("--key", required=True, help="where to write which solution is which arm; outside --out")
    ap.add_argument("--exclude", action="append", default=[], metavar="PATHSPEC",
                    help="leave these files out of diff and tree; lock files and .bitranox always are")
    ap.add_argument("--name-term", action="append", default=[], metavar="TEXT",
                    help='words that name an arm and stand in no profile, e.g. "cheap mode"')
    ap.add_argument("--json", action="store_true")
    return ap


_COULD_NOT_RUN = (JudgeDirError, ProfileError, UsageError, OSError, tarfile.TarError, json.JSONDecodeError, UnicodeError)


def _fail(as_json: bool, exc: BaseException) -> int:
    if as_json:
        print(envelope("abjudge", {"error": str(exc), "type": type(exc).__name__}, ok=False))
    print(f"abjudge: error: {' '.join(str(exc).split())}", file=sys.stderr)
    return EXIT_ERROR


def _print_text(report: JsonObject, notes: list[str], say: Callable[[str], None]) -> None:
    say(f"built {report['out']}\nkey   {report['key']} (keep it from every judge)")
    for kind in ("solutions", "leaks", "to_read"):
        say(f"{kind}: {json.dumps(report[kind], indent=1)}")
    for note in notes:
        say(f"note: {note}")


def main(argv: list[str] | None = None, *, rng: random.Random | None = None) -> int:
    """Entry point; rng is the seam for a test that needs a known order."""
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = build_parser().parse_args(argv)
        report, notes, open_places = _build(args, rng or default_rng())
    except _COULD_NOT_RUN as exc:
        return _fail("--json" in argv, exc)
    if args.json:
        print(envelope("abjudge", report, skipped=notes))
    else:
        _print_text(report, notes, print)
    return EXIT_NO if open_places else EXIT_YES


if __name__ == "__main__":
    sys.exit(main())
