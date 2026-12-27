#!/usr/bin/env python3
"""PreToolUse(Edit|Write|MultiEdit) nudge: an OPEN-WORK.md item another branch changed is about to be edited.

Several sessions keep one backlog. A session that edits an item line from a checkout that has not
merged a peer's commit to the SAME item overwrites or duplicates the peer's change, and the clash
shows only later, as a conflict on replay or a closed item reopened. Writing the rule down ("pull
before editing the backlog") did not stop it, so this hook names the clash before the edit lands.

What it compares. The Edit tool refuses an edit when the file changed on disk since the session
last read it, so the text on disk IS the session's view of the backlog. For every item rank the
edit touches, the hook looks at each other branch of the same repository (local branches and
remote-tracking refs) that HEAD does not already contain, and fires when that branch changed the
item since its merge base with HEAD (edited it, closed it, or added a line with that rank) and its
text differs from the one on disk. The message names the branch, the commit and both texts.

Scope of a NUDGE (additionalContext, exit 0, always): the peer's change may be one the session
means to replace, so nothing is refused. Fails open on any error, and stays silent outside a git
repository.

Decisions:
    No state file recording when the session read the file. Why: the Edit tool already guarantees
    the disk text is what the session last read, so a commit on another branch that HEAD lacks is
    by construction one the session's view does not hold, whenever it was made. Reopen if a tool
    path appears that edits OPEN-WORK.md without that guarantee. Pinned by
    test_a_peer_change_to_the_edited_item_on_another_branch_fires.
    Only branches whose tip moved within the last 7 days (RECENT_DAYS) are compared, at most
    MAX_REFS of them. Why: a repo keeps hundreds of abandoned branches, and an old one that once
    edited the item is no peer at work now. Pinned by
    test_a_branch_not_moved_for_weeks_is_ignored.
    A branch side that did not change the item since the merge base is silent even when its text
    differs from the disk. Why: then the difference is this checkout's own newer change (an
    unpushed commit), not a peer's. Pinned by test_an_own_unpushed_change_does_not_fire.
    - Rejected: `git fetch` before comparing. A network call in a PreToolUse hook delays every
      backlog edit and can hang on an unreachable remote; remote-tracking refs are compared as of
      the last fetch, and worktrees of the same repository (the common case of a second session)
      are visible at once.
    Fire rate. The firing depends on the branches as they stood at each edit, which transcripts do
    not record, so it cannot be replayed. The precondition was measured instead, over one local
    transcript corpus (2026-12-13, deduplicated by tool_use id): 495 of 348,474 tool calls
    (0.14%), or 495 of 30,006 Edit, Write and MultiEdit calls (1.65%), edit a file named
    OPEN-WORK.md; every other call returns before git runs. On two real repositories (13 and 55
    refs) one assessment took 19-27 ms, and it fired on no item of either backlog: the only
    branches that had changed the file were three weeks old, past RECENT_DAYS. The firing itself
    is covered by the real-git fixtures in tests/test_open_work_line_guard.py.
"""

import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module
import open_work
from hook_event import PreToolUseEvent, parse_pre_tool_use

if TYPE_CHECKING:
    import subprocess
else:
    subprocess = lazy_module("subprocess")

__all__ = ["Clash", "assess", "main", "touched_ranks"]

FILENAME = open_work.FILENAME
RECENT_DAYS = 7
MAX_REFS = 20
_GIT_TIMEOUT_S = 5
_SHOWN = 160
_MESSAGE = ("OPEN-WORK CHECK: item [%d] in %s was changed on %s (commit %s, %s, %s: \"%s\"), "
            "which this checkout does not contain, and the line differs from the one here.\n"
            "  here:  %s\n  there: %s\n"
            "Another session may be working on this item. Read its change (git -C %s show %s) "
            "and merge or rebase onto %s before editing, or edit knowing you replace it.")


@dataclass(frozen=True, slots=True)
class Clash:
    """One item a branch changed that the edit also touches."""

    rank: int
    ref: str
    sha: str
    author: str
    age: str
    subject: str
    here: str | None
    there: str | None


def _git_env() -> dict[str, str]:
    # An inherited GIT_DIR (a hook, a linked worktree's push) would aim git at another repo.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["LC_ALL"] = "C"
    return env


def _git(repo: Path, *args: str) -> str | None:
    """git's stdout, or None when git fails or times out."""
    try:
        out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                             env=_git_env(), timeout=_GIT_TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", "replace")


def _items(text: str) -> dict[int, str]:
    """rank -> the item's whole text (continuation lines joined), for every item in `text`."""
    lines = text.splitlines()
    return {item.rank: " ".join(part.strip() for part in lines[start:end])
            for start, end, item in open_work.iter_item_spans(lines)}


def _ranks_in(fragment: str) -> set[int]:
    ranks = set()
    for line in fragment.splitlines():
        item = open_work.parse_line(line)
        if item is not None:
            ranks.add(item.rank)
    return ranks


def touched_ranks(tool_input: dict, disk: str) -> set[int]:
    """The item ranks an Edit, MultiEdit or Write input changes, given the file's current text."""
    if "new_string" in tool_input:
        return _ranks_in(str(tool_input.get("old_string") or "")) | _ranks_in(
            str(tool_input.get("new_string") or ""))
    if "edits" in tool_input:
        ranks: set[int] = set()
        for e in tool_input.get("edits") or []:
            if isinstance(e, dict):
                ranks |= _ranks_in(str(e.get("old_string") or "")) | _ranks_in(
                    str(e.get("new_string") or ""))
        return ranks
    old, new = _items(disk), _items(str(tool_input.get("content") or ""))
    return {r for r in old.keys() | new.keys() if old.get(r) != new.get(r)}


def _candidate_refs(repo: Path, now: float) -> list[tuple[str, str]]:
    """(short ref name, sha) of recently moved branches HEAD does not contain, newest first."""
    out = _git(repo, "for-each-ref", "--sort=-committerdate",
               "--format=%(refname:short)%00%(objectname)%00%(committerdate:unix)",
               "refs/heads", "refs/remotes")
    if out is None:
        return []
    head = (_git(repo, "rev-parse", "--verify", "-q", "HEAD") or "").strip()
    seen, refs = {head}, []
    for line in out.splitlines():
        parts = line.split("\0")
        if len(parts) != 3 or not parts[2].isdigit() or parts[1] in seen:
            continue
        if now - int(parts[2]) > RECENT_DAYS * 86400:
            break                                   # sorted newest first: the rest is older
        seen.add(parts[1])
        if parts[0].endswith("/HEAD"):
            continue
        if _git(repo, "merge-base", "--is-ancestor", parts[1], "HEAD") is not None:
            continue                                # HEAD already holds everything on it
        refs.append((parts[0], parts[1]))
        if len(refs) >= MAX_REFS:
            break
    return refs


def _clashes_on(repo: Path, rel: str, ref: str, sha: str, ranks: set[int],
                disk_items: dict[int, str]) -> list[Clash]:
    base = (_git(repo, "merge-base", "HEAD", sha) or "").strip()
    if not base:
        return []
    blobs = _git(repo, "rev-parse", "%s:%s" % (base, rel), "%s:%s" % (sha, rel))
    if blobs is not None and len(set(blobs.split())) == 1:
        return []                                   # the branch did not touch the file
    there_text = _git(repo, "show", "%s:%s" % (sha, rel))
    base_text = _git(repo, "show", "%s:%s" % (base, rel)) or ""
    if there_text is None:
        return []                                   # the branch has no backlog at that path
    there_items, base_items = _items(there_text), _items(base_text)
    changed = [r for r in sorted(ranks)
               if there_items.get(r) != base_items.get(r)
               and there_items.get(r) != disk_items.get(r)]
    if not changed:
        return []
    log = _git(repo, "log", "-1", "--format=%h%x00%an%x00%cr%x00%s", "%s..%s" % (base, sha),
               "--", rel) or ""
    parts = log.strip().split("\0")
    short, author, age, subject = parts if len(parts) == 4 else (sha[:7], "?", "?", "?")
    return [Clash(r, ref, short, author, age, subject, disk_items.get(r), there_items.get(r))
            for r in changed]


def _shown(text: str | None) -> str:
    if text is None:
        return "(no such item)"
    return text if len(text) <= _SHOWN else text[:_SHOWN - 3] + "..."


def assess(event: PreToolUseEvent, now: float | None = None) -> str | None:
    """The nudge text for this PreToolUse event, or None."""
    if event.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        return None
    tool_input = event.get("tool_input") or {}
    raw = str(tool_input.get("file_path") or "")
    if not raw:
        return None
    path = Path(raw)
    if path.name != FILENAME:
        return None
    try:
        disk = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None                                 # a new file has no peer change to clash with
    ranks = touched_ranks(tool_input, disk)
    if not ranks:
        return None
    top = _git(path.parent, "rev-parse", "--show-toplevel")
    if top is None:
        return None
    repo = Path(top.strip())
    try:
        rel = path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return None
    disk_items = _items(disk)
    for ref, sha in _candidate_refs(repo, time.time() if now is None else now):
        clashes = _clashes_on(repo, rel, ref, sha, ranks, disk_items)
        if clashes:
            c = clashes[0]
            return _MESSAGE % (c.rank, rel, c.ref, c.sha, c.author, c.age, c.subject,
                               _shown(c.here), _shown(c.there), repo, c.sha, c.ref)
    return None


def main(raw: str | None = None) -> int:
    try:
        event = parse_pre_tool_use(json.loads(raw if raw is not None else sys.stdin.read() or "{}"))
    except (ValueError, TypeError):
        return 0
    if event is None:
        return 0
    text = assess(event)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                    # a nudge must never wedge a turn
        sys.exit(0)
