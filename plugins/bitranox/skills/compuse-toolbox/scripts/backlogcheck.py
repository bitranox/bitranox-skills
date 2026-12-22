# /// script
# requires-python = ">=3.14"
# ///
"""Is this backlog item still open? Evidence that an OPEN-WORK.md item may already be done.

Why: a backlog line is a snapshot written when the item was raised, and the fix usually lands in
ANOTHER repo (a library, a template) whose commits never touch the line. A line relayed as open
after its fix already shipped in a released version makes its reader hold work, or a release, for
something that is done.

This does not decide anything. For every open item (`- [ ] (date) [rank] ...`) it prints what moved
since the item's first-raised date in whatever the line names:

* a repo named in the line (a sibling git repo found under --root, `-`/`_` spellings alike):
  commits since the date and tags (releases) cut since the date;
* a commit cited in the line: the repo holding it, the first tag that contains it, and whether it
  is on origin's default branch (pushed), only on another remote branch, or on none (as of the
  last fetch - pass --fetch to refresh);
* a path cited in the line: the commits that touched it since the date (a directory is one line,
  not one per file below it);
* a pull request cited in the line (a github.com/<o>/<r>/pull/<n> URL, `<o>/<r>#<n>`, or a bare
  `#<n>` worded as a PR when --pr-repo names the default repo): its state, and every comment,
  review and review-thread comment newer than the item's LAST COMMITTED EDIT (git blame over the
  item's lines), with your own replies marked "(you)" - a promise typed into the PR reaches no
  backlog line otherwise. A lookup that fails says so; it never reads as "no activity".

An item that names nothing checkable says so, so silence never reads as "still open". A lookup
that could not be made (a named repo git could not count, a --fetch that failed, PR lookups turned
off with --no-prs) is listed under `skipped`, on stderr in text mode.

A done-marker (DEPLOYED, PUSHED, MERGED, FIXED, ...) written in capitals PAST the item's head -
its "what" field, up to the first ` | ` - is flagged "possibly done - read the line to its end". A
long line accrues status at its tail while its head stays as first written, so a reader ranking
from the head relays a shipped item as open. A marker inside the head is already in view and is
not flagged; one directly after NOT/never/not is a negation and is skipped.
Local refs only: run with --fetch to update each named repo first (each repo once per run).

Items may carry a `[rank]` or not, and wrap onto indented continuation lines.

Run: `uv run scripts/backlogcheck.py [--file OPEN-WORK.md] [--root DIR ...]
     [--pr-repo OWNER/REPO] [--fetch] [--no-prs] [--json]`

Exit 0 when the backlog was read (it reports evidence, not a verdict). Exit 2 when it was not, when
git cannot be run, or when the backlog holds open-item lines and none of them parsed - a check that
examined nothing is a refusal. `--json` prints {ok, command, data, skipped} on every exit.

Decisions:
    - Exit 0 whenever the backlog was read, whatever the evidence says, done-markers included.
      Why: the evidence needs a reader (a tag after the date may or may not hold the fix), so the
      tool must not turn it into a verdict a caller acts on unread. Evidence: argued. Reopen if: a
      caller needs a per-item machine verdict (add it as data, keep the exit code). Pinned by:
      tests/test_backlogcheck.py::test_done_markers_are_evidence_and_still_exit_0
    - A lookup that could not be made is named in `skipped`, never dropped. Why: a named repo whose
      count failed used to vanish from the output, which reads exactly like a repo with nothing
      new. Evidence: argued. Reopen if: never. Pinned by:
      tests/test_backlogcheck.py::test_a_named_repo_git_cannot_count_is_listed_as_skipped
    - A cited directory is reported as one line. Why: one line per file below it buries the
      evidence of every other item and starts two git processes per file. Evidence: measured (one
      `./plugins/x` in a command example matched 3,644 files: 7,288 of 7,395 git calls and over
      4 minutes). Reopen if: a reader needs the files (print the newest few). Pinned by:
      tests/test_backlogcheck.py::test_a_cited_directory_is_one_line_with_its_own_history
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from _cli_envelope import EXIT_ERROR, EXIT_YES, EnvelopeArgumentParser, emit, guarded

__all__ = [
    "BacklogError",
    "FetchError",
    "GhReply",
    "GhRunner",
    "Item",
    "PrEvent",
    "PrLookup",
    "PrRef",
    "PrState",
    "Report",
    "Scope",
    "Verdict",
    "Window",
    "WindowSource",
    "check_item",
    "count_open_lines",
    "discover_repos",
    "done_markers",
    "gh_fetch",
    "gh_viewer",
    "git_env",
    "last_edit",
    "main",
    "named_repos",
    "parse_items",
    "parse_pr_reply",
    "parse_verdict",
    "pr_evidence",
    "pr_refs",
    "run_gh",
]

COMMAND = "backlogcheck"

_ITEM = re.compile(r"^- \[ \] \((?P<date>[^)]*)\) (?:\[(?P<rank>\d+)\] )?(?P<body>.*)$")
_OPEN_LINE = re.compile(r"^- \[ \]")
_PR_URL = re.compile(r"github\.com/(?P<repo>[\w.-]+/[\w.-]+)/pull/(?P<n>\d+)")
_PR_SLUG = re.compile(r"(?<![\w/.])(?P<repo>[\w.-]+/[\w.-]+)#(?P<n>\d+)")
_PR_BARE = re.compile(r"(?<![\w/])#(?P<n>\d+)")
_PR_WORD = re.compile(r"\b(?:PRs?|pull(?: request)?s?)\b", re.IGNORECASE)
# "PRs #10 and #11": a PR word earlier in the same run of #-numbers also counts.
_PR_RUN = re.compile(r"(?:PRs?|pull requests?)\s+(?:#\d+(?:\s*(?:,|and|/)\s*)?)*$", re.IGNORECASE)
_PR_WORD_REACH = 12
_EXCERPT = 100
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-/]*[A-Za-z0-9]")
_SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
_BLAME_SHA = re.compile(r"^[0-9a-f]{40} ")
_SKIP_DIRS = {".git", ".venv", "node_modules", "worktrees", "__pycache__", "site-packages"}
_SCAN_DEPTH = 3
_UNDATED_TAGS = 3
_HEAD_END = " | "
_HEAD_CHARS = 110
_DONE_MARKER = re.compile(
    r"\b(?:PR OPENED|DEPLOYED|PUSHED|MERGED|FIXED|SHIPPED|RELEASED|DONE)\b|\bclosed:"
)
_NEGATION = re.compile(r"(?:\bnot|\bnever)\s+$", re.IGNORECASE)
_GH_TIMEOUT_S = 30
#: The exit run_gh reports when gh cannot be started at all, as a shell does for a missing program.
_GH_NOT_RUNNABLE = 127
GH_COMMAND: tuple[str, ...] = ("gh",)


class BacklogError(Exception):
    """The backlog could not be checked at all: exit 2 with this message."""


class GitUnavailable(BacklogError):
    """git itself could not be started, so no evidence can be gathered."""


class Verdict(StrEnum):
    """The verdict a Copilot review states in its first `###` heading."""

    APPROVAL = "approval"
    CHANGES = "changes"
    CLOSER_LOOK = "closer-look"

    @property
    def heading(self) -> str:
        """The words of the heading, after the colour emoji."""
        return _VERDICT_HEADINGS[self]


# The account GitHub posts Copilot reviews from. Its type is checked too, so that a person can
# never be taken for it by login.
COPILOT_LOGIN = "copilot-pull-request-reviewer"

# A "Needs a closer look" or "Changes recommended" review can come with no thread, so its heading
# is the only place it asks.
_VERDICT_HEADINGS = {
    Verdict.APPROVAL: "Approval recommended",
    Verdict.CHANGES: "Changes recommended",
    Verdict.CLOSER_LOOK: "Needs a closer look",
}


class WindowSource(StrEnum):
    """Where an item's PR window starts."""

    LAST_EDIT = "last committed edit"
    FIRST_RAISED = "first raised"
    NO_DATE = "no date"


@dataclass(frozen=True)
class Item:
    rank: int | None
    since: str | None
    body: str
    first_line: int = 0
    last_line: int = 0


@dataclass(frozen=True, order=True)
class PrRef:
    repo: str
    number: int


@dataclass(frozen=True)
class PrEvent:
    kind: str
    author: str
    at: datetime
    excerpt: str
    # The verdict a Copilot review states in its first `###` heading, else None.
    verdict: Verdict | None = None


@dataclass(frozen=True)
class PrState:
    state: str
    review_decision: str
    events: list[PrEvent]
    unresolved_threads: int


@dataclass(frozen=True)
class FetchError:
    reason: str


@dataclass(frozen=True)
class Window:
    at: datetime
    uncommitted: bool
    source: WindowSource


@dataclass(frozen=True)
class GhReply:
    """What one gh call returned; a gh that could not start is exit 127 with the reason."""

    returncode: int
    stdout: str
    stderr: str


class GhRunner(Protocol):
    def __call__(self, *args: str) -> GhReply: ...


PrFetch = Callable[[PrRef], "PrState | FetchError"]


@dataclass
class Report:
    rank: int | None
    since: str | None
    head: str
    evidence: list[str] = field(default_factory=list)
    done_markers: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def nothing_to_check(self) -> bool:
        return not self.evidence


@dataclass(frozen=True)
class PrLookup:
    """How cited PRs are looked up: the repo a bare `#N` means, the fetcher (None: no lookups)
    and your own login, whose replies are marked."""

    default_repo: str | None = None
    fetch: PrFetch | None = None
    viewer: str | None = None


@dataclass(frozen=True)
class Scope:
    """What every item is checked against: the backlog's repo, the repos found under the roots,
    and how cited PRs are looked up."""

    own_repo: Path
    repos: dict[str, Path]
    prs: PrLookup = PrLookup()

    @classmethod
    def build(cls, own_repo: Path, roots: Iterable[Path], prs: PrLookup = PrLookup()) -> Scope:
        """Discover the repos under `roots` once, for every item of the run."""
        return cls(own_repo, discover_repos(list(roots)), prs)


def parse_items(text: str) -> list[Item]:
    """Return the OPEN items (`- [ ]`) with rank (None when absent), first-raised date and span.

    An item continues on the indented lines below it, up to a blank line or the next item, so a
    reference on a wrapped line belongs to the item it sits under. Line numbers are 1-based.
    """
    items: list[Item] = []
    current: Item | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        indented = line.startswith((" ", "\t"))
        if current is not None and indented and line.strip():
            current = replace(current, body=f"{current.body} {line.strip()}", last_line=number)
            continue
        if current is not None:
            items.append(current)
            current = None
        match = None if indented else _ITEM.match(line.strip())
        if match:
            date = _DATE.search(match["date"])
            current = Item(
                rank=int(match["rank"]) if match["rank"] else None,
                since=date.group(0) if date else None,
                body=match["body"],
                first_line=number,
                last_line=number,
            )
    if current is not None:
        items.append(current)
    return items


def count_open_lines(text: str) -> int:
    """Count lines that LOOK like open items, parsed or not, so an empty parse can be refused."""
    return sum(1 for line in text.splitlines() if _OPEN_LINE.match(line))


def pr_refs(body: str, *, default_repo: str | None) -> list[PrRef]:
    """Return the pull requests a line cites, sorted and de-duplicated.

    A bare `#N` counts only when a PR word sits right beside it ("PR #10", "#3812 PR", "PRs #10
    and #11") and a default repo is known: backlogs also number their own tasks `#190`.
    """
    refs: set[PrRef] = set()
    spans: list[tuple[int, int]] = []
    for pattern in (_PR_URL, _PR_SLUG):
        for match in pattern.finditer(body):
            refs.add(PrRef(match["repo"], int(match["n"])))
            spans.append(match.span())
    if default_repo:
        for match in _PR_BARE.finditer(body):
            if any(start <= match.start() < end for start, end in spans):
                continue
            if _pr_worded(body, match.start(), match.end()):
                refs.add(PrRef(default_repo, int(match["n"])))
    return sorted(refs)


def _pr_worded(body: str, start: int, end: int) -> bool:
    before = body[max(0, start - _PR_WORD_REACH) : start]
    after = body[end : end + _PR_WORD_REACH]
    if _PR_WORD.search(after.split(",")[0].split(";")[0]):
        return True
    return bool(_PR_WORD.search(before)) or bool(_PR_RUN.search(body[:start]))


def done_markers(body: str) -> list[str]:
    """Distinct done-markers past the item's head, in order of first appearance, no negations."""
    head_end = body.find(_HEAD_END)
    if head_end < 0:
        return []
    tail = body[head_end:]
    found: list[str] = []
    for match in _DONE_MARKER.finditer(tail):
        if _NEGATION.search(tail[: match.start()]):
            continue
        if match.group(0) not in found:
            found.append(match.group(0))
    return found


def last_edit(backlog: Path, item: Item) -> Window:
    """When the item was last edited in a COMMIT: the newest blame time over its lines.

    Uncommitted lines are skipped and flagged rather than read as "now", which would hide
    activity that arrived before the edit was committed. With no history at all the window is
    the first-raised date (midnight UTC), or the epoch when the item has no date.
    """
    span = f"{item.first_line},{item.last_line}"
    out = _git(backlog.parent, "blame", "--line-porcelain", "-L", span, "--", backlog.name)
    times: list[int] = []
    uncommitted = False
    sha = ""
    for line in (out or "").splitlines():
        if _BLAME_SHA.match(line):
            sha = line[:40]
        elif line.startswith("committer-time ") and sha:
            if set(sha) == {"0"}:
                uncommitted = True
            else:
                times.append(int(line.split()[1]))
    if times:
        at = datetime.fromtimestamp(max(times), tz=UTC)
        return Window(at, uncommitted, WindowSource.LAST_EDIT)
    if item.since:
        at = datetime.fromisoformat(item.since).replace(tzinfo=UTC)
        return Window(at, uncommitted, WindowSource.FIRST_RAISED)
    return Window(datetime.fromtimestamp(0, tz=UTC), uncommitted, WindowSource.NO_DATE)


def _stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%d %H:%MZ")


def pr_evidence(
    ref: PrRef, state: PrState | FetchError, *, since: datetime, viewer: str | None
) -> list[str]:
    """Describe one PR: its state, and each event newer than `since`, oldest first."""
    name = f"PR {ref.repo}#{ref.number}"
    if isinstance(state, FetchError):
        return [f"{name}: could not ask GitHub ({state.reason}) - activity UNKNOWN, check by hand"]
    head = f"{name}: {state.state}, review {state.review_decision or 'none'}"
    if state.unresolved_threads:
        head += f", {state.unresolved_threads} unresolved review threads"
    fresh = sorted((e for e in state.events if e.at > since), key=lambda e: e.at)
    if not fresh:
        return [f"{head}; no activity since {_stamp(since)}"]
    noun = "event" if len(fresh) == 1 else "events"
    lines = [f"{head}; {len(fresh)} {noun} since {_stamp(since)}:"]
    for event in fresh:
        who = f"{event.author} (you)" if viewer and event.author == viewer else event.author
        lines.append(f"  {_stamp(event.at)} {event.kind} {who}: {event.excerpt}")
    return lines


def git_env() -> dict[str, str]:
    """The environment for a git child: every GIT_* variable dropped, messages in English.

    A GIT_DIR or GIT_INDEX_FILE inherited from a hook or a linked worktree would point every
    `git -C <repo>` at the caller's repository instead of the one named.
    """
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["LC_ALL"] = "C"
    return env


def _git(repo: Path, *args: str) -> str | None:
    """git's stripped stdout, or None when it exits non-zero. Raises GitUnavailable."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env=git_env(),
        )
    except OSError as exc:
        raise GitUnavailable(f"cannot run git: {exc}") from None
    return result.stdout.strip() if result.returncode == 0 else None


def _normalise(name: str) -> str:
    return name.lower().replace("-", "_")


def discover_repos(roots: list[Path]) -> dict[str, Path]:
    """Map a normalised repo basename to its path, for every git repo up to three levels below
    each root."""
    found: dict[str, Path] = {}
    for root in roots:
        _scan(root, 0, found)
    return found


def _scan(directory: Path, depth: int, found: dict[str, Path]) -> None:
    if (directory / ".git").exists():
        found.setdefault(_normalise(directory.name), directory)
    if depth >= _SCAN_DEPTH:
        return
    try:
        children = [
            c
            for c in directory.iterdir()
            if c.is_dir() and c.name not in _SKIP_DIRS and not c.name.startswith(".")
        ]
    except OSError:
        return
    for child in sorted(children):
        _scan(child, depth + 1, found)


def named_repos(body: str, repos: dict[str, Path]) -> dict[str, Path]:
    """The discovered repos the line names, keyed by their directory name."""
    named: dict[str, Path] = {}
    for token in _TOKEN.findall(body):
        key = _normalise(token)
        if key in repos:
            named[repos[key].name] = repos[key]
    return named


def _repo_evidence(name: str, repo: Path, since: str | None) -> str | None:
    tags = _tags(repo)
    if since is None:
        recent = ", ".join(tag for tag, _ in tags[-_UNDATED_TAGS:][::-1]) or "none"
        return f"{name}: no first-raised date, so no window; latest tags: {recent}"
    count = _git(repo, "rev-list", "--count", f"--since={since}", "HEAD")
    if count is None:
        return None
    new_tags = [f"{tag} ({day})" for tag, day in tags if day >= since]
    released = ", ".join(new_tags) if new_tags else "none"
    return f"{name}: {count} commits since {since}; tags since: {released}"


def _tags(repo: Path) -> list[tuple[str, str]]:
    out = _git(
        repo,
        "for-each-ref",
        "refs/tags",
        "--sort=creatordate",
        "--format=%(refname:short) %(creatordate:short)",
    )
    tags: list[tuple[str, str]] = []
    for line in (out or "").splitlines():
        tag, sep, day = line.partition(" ")
        if sep:
            tags.append((tag, day))
    return tags


def _sha_evidence(body: str, preferred: dict[str, Path], everywhere: dict[str, Path]) -> list[str]:
    """Locate each cited commit: the repos the line names first, then every discovered repo.

    Every hex token is tried, an all-digit or all-letter one included: about 1 in 27
    seven-character abbreviations git prints is digits only, so a shape filter silently drops
    real cited commits. A token that only looks like a sha (a long number, a word such as
    "defaced") costs one failed cat-file per repo and yields no line, since only an object git
    resolves as a commit is reported.
    """
    lines: list[str] = []
    fallback = {repo.name: repo for repo in everywhere.values()}
    for sha in sorted(set(_SHA.findall(body))):
        line = _locate_sha(sha, preferred) or _locate_sha(sha, fallback)
        if line:
            lines.append(line)
    return lines


def _locate_sha(sha: str, repos: dict[str, Path]) -> str | None:
    for name, repo in repos.items():
        if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}") is None:
            continue
        first = (_git(repo, "tag", "--contains", sha, "--sort=creatordate") or "").splitlines()
        where = f"first in tag {first[0]}" if first else "in no tag yet (unreleased)"
        pushed = _pushed(repo, sha)
        if not first and pushed.startswith("on no branch"):
            # A replaced commit is in no tag because its replacement is; "unreleased" would be
            # false.
            where = "in no tag"
        return f"{sha} ({name}): {where}; {pushed}"
    return None


def _branches(out: str | None) -> list[str]:
    return [
        b.strip().lstrip("* ").strip()
        for b in (out or "").splitlines()
        if b.strip() and "->" not in b and "HEAD detached" not in b
    ]


def _pushed(repo: Path, sha: str) -> str:
    """Where a commit stands against the remote, as of the last fetch: a line saying "NOT pushed"
    is a claim about the remote, and the local tag listing cannot confirm or refute it."""
    if not _git(repo, "remote"):
        return "repo has no remote"
    default = _default_remote_branch(repo)
    if default and _git(repo, "merge-base", "--is-ancestor", sha, default) is not None:
        return f"pushed to {default}"
    others = _branches(_git(repo, "branch", "-r", "--contains", sha))
    if others:
        tail = f", not on {default}" if default else ""
        return f"only on {', '.join(others)}{tail}"
    local = _branches(_git(repo, "branch", "--contains", sha))
    if local:
        return (
            f"NOT pushed to any remote branch (as of the last fetch); on local {', '.join(local)}"
        )
    return (
        "on no branch at all, local or remote: rewritten (rebase, amend) or dropped - look for "
        "its replacement by subject before reading the line as unpushed work"
    )


def _default_remote_branch(repo: Path) -> str | None:
    """origin's default branch: origin/HEAD when set, else origin/main or origin/master."""
    head = _git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head:
        return head
    for candidate in ("origin/main", "origin/master"):
        if _git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{candidate}") is not None:
            return candidate
    return None


def _path_evidence(body: str, repos: dict[str, Path], since: str | None) -> list[str]:
    """For each cited path, the tracked files and directories it names, with their history.

    The last change is printed whatever the window: a fix that landed BEFORE the item was raised
    (filed later, from another repo) is invisible to a since-the-date count.
    """
    lines: list[str] = []
    cited = sorted({t.strip("./") for t in _TOKEN.findall(body) if "/" in t})
    for rel in cited:
        for name, repo in repos.items():
            for tracked in _tracked_matches(repo, rel):
                line = _file_history(name, repo, tracked, since)
                if line:
                    lines.append(line)
    return lines


def _tracked_matches(repo: Path, rel: str) -> list[str]:
    """The tracked files `rel` names, as written or as a suffix; a directory it names as written
    is ONE entry, not one per file below it."""
    out = _git(repo, "ls-files", "-z", "--", rel, f":(glob)**/{rel}")
    tracked = (path for path in (out or "").split("\0") if path)
    return sorted({rel if path.startswith(f"{rel}/") else path for path in tracked})


def _file_history(name: str, repo: Path, tracked: str, since: str | None) -> str | None:
    last = _git(repo, "log", "-1", "--format=%cs %s", "--", tracked)
    if not last:
        return None
    day, _, subject = last.partition(" ")
    if since is None:
        return f'{tracked} in {name}: last changed {day} "{subject}"'
    count = _git(repo, "rev-list", "--count", f"--since={since}", "HEAD", "--", tracked) or "0"
    noun = "commit" if count == "1" else "commits"
    return f'{tracked} in {name}: {count} {noun} since {since}; last changed {day} "{subject}"'


def check_item(item: Item, scope: Scope, *, since: datetime | None = None) -> Report:
    """Collect the evidence for one item: named repos, cited commits, cited paths, cited PRs."""
    named = named_repos(item.body, scope.repos)
    searchable = {**named, scope.own_repo.name: scope.own_repo}
    report = Report(
        rank=item.rank,
        since=item.since,
        head=item.body[:_HEAD_CHARS],
        done_markers=done_markers(item.body),
    )
    for name, repo in named.items():
        line = _repo_evidence(name, repo, item.since)
        if line:
            report.evidence.append(line)
        else:
            report.skipped.append(f"{name}: git could not count its commits since {item.since}")
    report.evidence.extend(_sha_evidence(item.body, searchable, scope.repos))
    report.evidence.extend(_path_evidence(item.body, searchable, item.since))
    prs = scope.prs
    refs = pr_refs(item.body, default_repo=prs.default_repo)
    if refs and prs.fetch is not None:
        window = since or datetime.fromtimestamp(0, tz=UTC)
        for ref in refs:
            report.evidence.extend(
                pr_evidence(ref, prs.fetch(ref), since=window, viewer=prs.viewer)
            )
    return report


_PR_QUERY = """
query($o: String!, $r: String!, $n: Int!) {
  repository(owner: $o, name: $r) {
    pullRequest(number: $n) {
      state reviewDecision
      comments(last: 50) { nodes { author { __typename login } createdAt body } }
      reviews(last: 50) { nodes { author { __typename login } submittedAt state body } }
      reviewThreads(last: 100) {
        nodes { isResolved comments(last: 20) { nodes { author { __typename login } createdAt body } } }
      }
    }
  }
}
"""


def run_gh(*args: str, command: Sequence[str] = GH_COMMAND) -> GhReply:
    """Run gh, bounded: a hung lookup becomes a reported failure, never a hung check.

    Args:
        *args: gh's arguments.
        command: The program (and any leading arguments) standing for gh.

    Returns:
        The reply; exit 124 when gh timed out, 127 when it could not be started.
    """
    try:
        result = subprocess.run(
            [*command, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=_GH_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return GhReply(124, "", f"gh timed out after {_GH_TIMEOUT_S}s")
    except OSError as exc:
        return GhReply(_GH_NOT_RUNNABLE, "", f"gh not runnable: {exc}")
    return GhReply(result.returncode, result.stdout, result.stderr.strip())


def gh_fetch(ref: PrRef, *, gh: GhRunner = run_gh) -> PrState | FetchError:
    """Ask GitHub (via the gh CLI) for one PR's state and conversation."""
    owner, _, name = ref.repo.partition("/")
    reply = gh(
        "api",
        "graphql",
        "-f",
        f"query={_PR_QUERY}",
        "-f",
        f"o={owner}",
        "-f",
        f"r={name}",
        "-F",
        f"n={ref.number}",
    )
    if reply.returncode != 0:
        return FetchError(
            reply.stderr.splitlines()[-1] if reply.stderr else f"gh exit {reply.returncode}"
        )
    return parse_pr_reply(reply.stdout)


class _ReplyShapeError(ValueError):
    """The gh reply is not the shape _PR_QUERY asks for; reported as a FetchError for that PR."""


def parse_pr_reply(text: str) -> PrState | FetchError:
    """Validate a `gh api graphql` reply to _PR_QUERY into a PrState, or say why it cannot be read.

    Every field the tool reads is checked here, on entry, so a reply GitHub shapes differently (a
    schema change, a partial reply carrying `errors`) is a FetchError for this one PR instead of a
    traceback that ends the whole run. An event with a null timestamp is skipped: GitHub returns
    the viewer's own PENDING (draft) review with submittedAt null, and a draft nobody else can see
    is not activity.
    """
    try:
        doc = json.loads(text)
    except ValueError as exc:
        return FetchError(f"unexpected reply: not JSON ({exc})")
    try:
        repository = _key(_key(doc, "data", "reply"), "repository", "data")
        if repository is None:
            return FetchError("no such repository (or no access to it)")
        pr = _key(repository, "pullRequest", "repository")
        if pr is None:
            return FetchError("no such pull request")
        return _pr_state(pr)
    except _ReplyShapeError as exc:
        return FetchError(f"unexpected reply: {exc}")


def _key(obj: object, key: str, where: str) -> object:
    if not isinstance(obj, dict):
        raise _ReplyShapeError(f"{where} is {type(obj).__name__}, not an object")
    if key not in obj:
        raise _ReplyShapeError(f"{where} has no {key!r}")
    return obj[key]


def _text(obj: object, key: str, where: str, *, nullable: bool = False) -> str | None:
    value = _key(obj, key, where)
    if value is None and nullable:
        return None
    if not isinstance(value, str):
        raise _ReplyShapeError(f"{where}.{key} is {type(value).__name__}, not a string")
    return value


def _nodes(obj: object, key: str, where: str) -> list[object]:
    nodes = _key(_key(obj, key, where), "nodes", f"{where}.{key}")
    if not isinstance(nodes, list):
        raise _ReplyShapeError(f"{where}.{key}.nodes is {type(nodes).__name__}, not a list")
    return nodes


def _stamp_of(node: object, key: str, where: str) -> datetime | None:
    when = _text(node, key, where, nullable=True)
    if when is None:
        return None
    try:
        at = datetime.fromisoformat(when)
    except ValueError:
        raise _ReplyShapeError(f"{where}.{key} is not an ISO timestamp: {when!r}") from None
    if at.tzinfo is None:
        raise _ReplyShapeError(f"{where}.{key} has no timezone: {when!r}")
    return at


def _author_of(node: object, where: str) -> str:
    # A deleted account comes back as author null; GitHub shows it as "ghost".
    author = _key(node, "author", where)
    if author is None:
        return "ghost"
    return _text(author, "login", f"{where}.author", nullable=True) or "ghost"


def _is_copilot(node: object, where: str) -> bool:
    """Whether Copilot's review bot wrote this; an author GitHub gives no type for is not it."""
    author = _key(node, "author", where)
    return (
        isinstance(author, dict)
        and author.get("__typename") == "Bot"
        and author.get("login") == COPILOT_LOGIN
    )


def _pr_state(pr: object) -> PrState:
    events: list[PrEvent] = []
    for i, node in enumerate(_nodes(pr, "comments", "pullRequest")):
        _append_event(events, "comment", node, "createdAt", f"comments[{i}]")
    for i, node in enumerate(_nodes(pr, "reviews", "pullRequest")):
        state = _text(node, "state", f"reviews[{i}]")
        _append_event(events, f"review {state}", node, "submittedAt", f"reviews[{i}]")
    unresolved = 0
    for t, thread in enumerate(_nodes(pr, "reviewThreads", "pullRequest")):
        where = f"reviewThreads[{t}]"
        resolved = _key(thread, "isResolved", where)
        if not isinstance(resolved, bool):
            raise _ReplyShapeError(f"{where}.isResolved is {type(resolved).__name__}, not a bool")
        unresolved += 0 if resolved else 1
        tag = "resolved" if resolved else "OPEN"
        for i, node in enumerate(_nodes(thread, "comments", where)):
            _append_event(events, f"thread({tag})", node, "createdAt", f"{where}.comments[{i}]")
    state = _text(pr, "state", "pullRequest") or ""
    decision = _text(pr, "reviewDecision", "pullRequest", nullable=True) or ""
    return PrState(state, decision, events, unresolved)


def _append_event(
    events: list[PrEvent], kind: str, node: object, time_key: str, where: str
) -> None:
    at = _stamp_of(node, time_key, where)
    if at is None:
        return
    body = _text(node, "body", where, nullable=True) or ""
    event = _event(kind, _author_of(node, where), body, at)
    if kind.startswith("review") and _is_copilot(node, where):
        event = replace(event, verdict=parse_verdict(body))
    events.append(event)


def parse_verdict(body: str) -> Verdict | None:
    """The verdict named by the first `###` heading of a review body, else None."""
    for line in _HTML_COMMENT.sub("", body).splitlines():
        stripped = line.strip()
        if stripped.startswith("### "):
            heading = stripped[4:].casefold()
            return next((v for v in Verdict if v.heading.casefold() in heading), None)
    return None


def _event(kind: str, author: str, body: str, at: datetime) -> PrEvent:
    # A bot's review opens with a hidden marker (<!-- ... -->) that would eat the excerpt.
    raw = _HTML_COMMENT.sub("", body)
    # A reply usually opens by quoting what it answers; show what was SAID, not the quote.
    said = [line for line in raw.splitlines() if not line.lstrip().startswith(">")]
    text = " ".join(" ".join(said).split()) or " ".join(raw.split())
    excerpt = text[:_EXCERPT] + ("..." if len(text) > _EXCERPT else "")
    return PrEvent(kind, author, at, excerpt or "(no text)")


def gh_viewer(*, gh: GhRunner = run_gh) -> str | None:
    """The login gh is authenticated as, so the user's own replies can be marked."""
    reply = gh("api", "user", "--jq", ".login")
    if reply.returncode != 0:
        return None
    return reply.stdout.strip() or None


def _own_repo(backlog: Path) -> Path:
    top = _git(backlog.parent, "rev-parse", "--show-toplevel")
    return Path(top) if top else backlog.parent


def _render(report: Report) -> str:
    date = report.since or "no date"
    rank = f"[{report.rank}] " if report.rank is not None else ""
    lines = [f"{rank}({date}) {report.head}"]
    if report.nothing_to_check:
        lines.append(
            "  nothing named to check (no repo, commit, path or PR) - "
            "verify by hand before relaying it"
        )
    lines.extend(f"  {line}" for line in report.evidence)
    if report.done_markers:
        markers = ", ".join(report.done_markers)
        lines.append(f"  possibly done - read the line to its end: {markers}")
    return "\n".join(lines)


def _parser() -> EnvelopeArgumentParser:
    parser = EnvelopeArgumentParser(
        prog=COMMAND, envelope_command=COMMAND, description=(__doc__ or COMMAND).splitlines()[0]
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=Path("OPEN-WORK.md"),
        help="the backlog (default: ./OPEN-WORK.md)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        action="append",
        help="where sibling repos live (repeatable; default: the backlog repo's grandparent)",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="git fetch each named repo first, once (local refs can be stale)",
    )
    parser.add_argument(
        "--pr-repo",
        help="OWNER/REPO a bare PR-worded #N refers to (URLs and OWNER/REPO#N need no default)",
    )
    parser.add_argument("--no-prs", action="store_true", help="skip the GitHub lookups")
    parser.add_argument("--json", action="store_true", help="print the JSON envelope")
    return parser


def _read_items(path: Path) -> list[Item]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BacklogError(f"cannot read {path}: {exc}") from None
    items = parse_items(text)
    open_lines = count_open_lines(text)
    if open_lines and not items:
        raise BacklogError(
            f"{path} has {open_lines} open-item lines but parsed 0 - expected "
            "'- [ ] (YYYY-MM-DD) [rank] ...' with an optional rank"
        )
    return items


def _fetch_named(items: list[Item], repos: dict[str, Path]) -> list[str]:
    """Fetch every repo some item names, once each; the skipped note for each fetch that failed."""
    named: dict[str, Path] = {}
    for item in items:
        named.update(named_repos(item.body, repos))
    return [
        f"{name}: git fetch failed, its refs are as of the last fetch"
        for name, repo in sorted(named.items())
        if _git(repo, "fetch", "-q", "--tags") is None
    ]


def _pr_lookup(args: argparse.Namespace, items: list[Item]) -> tuple[PrLookup, list[str]]:
    """How PRs are looked up this run, and the skipped note when cited PRs are not."""
    cited = sum(len(pr_refs(item.body, default_repo=args.pr_repo)) for item in items)
    # Ask GitHub only when some item cites a PR: a backlog with none makes no network call.
    if not cited:
        return PrLookup(args.pr_repo), []
    if args.no_prs:
        return PrLookup(args.pr_repo), [f"--no-prs: {cited} PR reference(s) not looked up"]
    return PrLookup(args.pr_repo, gh_fetch, gh_viewer()), []


def _check_all(args: argparse.Namespace) -> tuple[list[Report], list[str]]:
    items = _read_items(args.file)
    backlog = args.file.resolve()
    own = _own_repo(backlog)
    prs, skipped = _pr_lookup(args, items)
    scope = Scope.build(own, args.root or [own.parent.parent], prs)
    if args.fetch:
        skipped.extend(_fetch_named(items, scope.repos))
    reports: list[Report] = []
    for item in items:
        window = last_edit(backlog, item)
        report = check_item(item, scope, since=window.at)
        if window.uncommitted and pr_refs(item.body, default_repo=args.pr_repo):
            report.evidence.append(
                f"(item has uncommitted edits; PR window is its "
                f"{window.source}, {_stamp(window.at)})"
            )
        skipped.extend(report.skipped)
        reports.append(report)
    return reports, skipped


def _run(args: argparse.Namespace) -> int:
    try:
        reports, skipped = _check_all(args)
    except BacklogError as exc:
        if args.json:
            return emit(EXIT_ERROR, COMMAND, error=str(exc))
        print(f"{COMMAND}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        payload = [{**asdict(r), "nothing_to_check": r.nothing_to_check} for r in reports]
        return emit(EXIT_YES, COMMAND, payload, skipped=skipped)
    print("\n".join(_render(r) for r in reports) or "no open items")
    for note in skipped:
        print(f"{COMMAND}: skipped: {note}", file=sys.stderr)
    print(f"checked {len(reports)} open items", file=sys.stderr)
    return EXIT_YES


@guarded(COMMAND)
def main(argv: Sequence[str] | None = None) -> int:
    """Check every open item; an uncaught exception exits 2, never 1."""
    return _run(_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
