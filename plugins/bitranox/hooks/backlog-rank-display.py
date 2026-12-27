#!/usr/bin/env python3
"""MessageDisplay hook: a backlog number on screen shows the title of the item it names.

A reply that cites a backlog item by its rank ("finish the rest of [104]") reads as a label to the
user, who does not keep the numbers in their head. Writing the rule down ("describe an item, never
cite its bare number") did not hold, so this hook rewrites the line on screen: `[104]` becomes
`[104: <title>]`, or `[104, <repo>: <title>]` when the item lives in a sibling repo's backlog. The
transcript and what Claude sees keep the original text; only the display changes.

Where a rank is looked up, for each `[N]` on a displayed line:
1. a sibling repo named on the same line (the nearest name before the rank that holds it, else
   the first named one that does),
2. else the sibling repo named last earlier in the same message,
3. else the session's own repo (the cwd's checkout; a linked worktree without its own
   OPEN-WORK.md reads the main checkout's).
Sibling repos are the directories beside the session's repo that hold an OPEN-WORK.md, named by
their directory name as a whole word. A rank none of these backlogs holds stays as written.

Claude Code runs this hook once per batch of completed lines while a reply is displayed (once per
message under -p), so state that spans lines - whether a code fence is open, which repo the
message named last - is kept per session in `<config dir>/bitranox/backlog-display/<session>.json`,
reset when the message id changes and deleted on the message's last line (`final`), so a session
leaves no file behind unless a reply was cut off mid-display.

Always exits 0, and prints nothing unless a line changed: on any failure the original text shows.

Decisions:
    Display annotation instead of a Stop nudge. Why: replayed over every recorded session
    (2026-12-14, 5,557 final replies), the user asked "what is N" 13 times. A nudge on bare
    (undescribed) numbers would have caught none of them: two cited numbers already carried a
    description, and seven named a number the last reply did not contain at all. A nudge on any
    cited number caught 6 of 13 at the price of firing on 18.7% of final replies, far past the
    rate at which a nudge stops being read. The annotation costs the model nothing and reaches
    the user every time a number is shown. The user chose it (AskUserQuestion, "Annotate on
    screen (Recommended)"). No test can pin a replay figure; the replay is in the CHANGELOG.
    A registered command, not a dispatch.json entry nor the resident hook server. Why: it is the
    only MessageDisplay script, so the dispatcher would add ~35 ms per displayed line for nothing
    (measured: launcher 97 ms, dispatcher 132 ms median), and the hook server serves PreToolUse
    only by a pinned decision. The per-line cost is paid while the model writes the next line.
    No git subprocess: the repo top is the first directory upward whose `.git` git itself would
    accept (shell_text.is_work_tree_root: a directory holding HEAD, or a `gitdir: ` file). Why: the
    hook runs per line, and a bare `.git` existence test takes an empty `.git` left in /tmp as a
    repository. Pinned by test_a_linked_worktree_without_its_own_backlog_reads_the_main_checkout_s.
    Lines inside a code fence, an index (`a[10]`), a link (`[10](url)`) and a reference
    definition are left alone. Pinned by test_lines_inside_a_code_fence_are_left_as_written and
    test_an_index_a_link_and_a_reference_definition_are_not_ranks.
    - Rejected: annotating plain "rank 30" / "item 30" mentions. "rank" also counts seeds,
      candidates and list positions in ordinary replies, so a backlog title would be attached to
      the wrong thing; the bracketed form is the backlog's own spelling.
"""

import json
import re
import sys
from pathlib import Path
from typing import IO

import claude_paths
from lazy_load import lazy_re
import shell_text

__all__ = ["MAX_TITLE", "annotate", "main", "state_path"]

FILENAME = "OPEN-WORK.md"
MAX_TITLE = 60
MAX_BACKLOG_BYTES = 4 * 1024 * 1024
MAX_SIBLINGS = 500

_TOKEN = lazy_re(r"(?<![\w\])])\[(\d{1,6}[a-z]?)\](?![(\[])")
_REFDEF = lazy_re(r" {0,3}\[\d{1,6}[a-z]?\]:")
_FENCE = lazy_re(r" {0,3}(`{3,}|~{3,})")
_ITEM = lazy_re(r"-\s*\[([ xX])\]\s*(?:\([^)]*\)\s*)?\[(\d{1,6}[a-z]?)\]\s*(.*)$")
_ORIGIN = lazy_re(r"(?:USER|FOUND)\b\s*(?:\([^)]*\))?\s*:?\s*")
_FIELD = lazy_re(r"\s+\|\s+(?:size|open|next|closed|due):")
_SESSION = lazy_re(r"[A-Za-z0-9_-]{1,128}")


class _Backlogs:
    """The session's own backlog and its siblings', each parsed once per process."""

    def __init__(self, cwd: Path) -> None:
        self.home: Path | None = None
        self.siblings: dict[str, Path] = {}
        self._items: dict[Path, dict[str, str]] = {}
        top = _repo_top(cwd)
        if top is None:
            return
        main = _main_checkout(top) or top
        own = top / FILENAME
        self.home = own if own.is_file() else (main / FILENAME if (main / FILENAME).is_file() else None)
        self.siblings = _siblings(main)

    def title(self, backlog: Path, rank: str) -> str | None:
        """The display title of `rank` in `backlog`, or None when it holds no such item."""
        if backlog not in self._items:
            self._items[backlog] = _read_items(backlog)
        return self._items[backlog].get(rank)


def _repo_top(cwd: Path) -> Path | None:
    for directory in (cwd, *cwd.parents):
        if shell_text.is_work_tree_root(directory):
            return directory
    return None


def _main_checkout(top: Path) -> Path | None:
    """The main checkout of a linked worktree (`.git` is a file naming <main>/.git/worktrees/<n>)."""
    marker = top / ".git"
    if not marker.is_file():
        return None
    text = marker.read_text(encoding="utf-8", errors="replace").strip()
    if not text.startswith("gitdir:"):
        return None
    gitdir = Path(text[len("gitdir:"):].strip())
    if gitdir.parent.name != "worktrees" or gitdir.parent.parent.name != ".git":
        return None
    return gitdir.parent.parent.parent


def _siblings(main: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    try:
        entries = sorted(main.parent.iterdir())[:MAX_SIBLINGS]
    except OSError:
        return found
    for entry in entries:
        if entry != main and (entry / FILENAME).is_file():
            found[entry.name] = entry / FILENAME
    return found


def _read_items(backlog: Path) -> dict[str, str]:
    try:
        if backlog.stat().st_size > MAX_BACKLOG_BYTES:
            return {}
        lines = backlog.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    items: dict[str, str] = {}
    for line in lines:
        m = _ITEM.match(line.strip())
        if m and m.group(2) not in items:
            items[m.group(2)] = _title(m.group(3), closed=m.group(1) != " ")
    return items


def _title(rest: str, *, closed: bool) -> str:
    head = _FIELD.split(rest, maxsplit=1)[0].strip()
    head = _ORIGIN.sub("", head, count=1) if _ORIGIN.match(head) else head
    if len(head) > MAX_TITLE:
        cut = head[:MAX_TITLE].rsplit(" ", 1)[0].rstrip(" ,;:")
        head = cut + "..."
    return ("closed: " + head) if closed else head


def _named(line: str, siblings: dict[str, Path]) -> list[tuple[int, str]]:
    """(position, name) of every sibling repo the line names as a whole word, in line order."""
    hits: list[tuple[int, str]] = []
    for name in siblings:
        for m in re.finditer(r"(?<![\w-])%s(?![\w-])" % re.escape(name), line):
            hits.append((m.start(), name))
    return sorted(hits)


def _pick(rank: str, at: int, named: list[tuple[int, str]], last: str | None,
          backlogs: _Backlogs) -> tuple[str | None, str] | None:
    """(repo name or None for the session's own, title) for the rank at position `at`."""
    if named:
        order = [n for p, n in reversed(named) if p < at] + [n for p, n in named if p >= at]
        for name in order:
            title = backlogs.title(backlogs.siblings[name], rank)
            if title is not None:
                return name, title
    if last in backlogs.siblings:
        title = backlogs.title(backlogs.siblings[last], rank)
        if title is not None:
            return last, title
    if backlogs.home is not None:
        title = backlogs.title(backlogs.home, rank)
        if title is not None:
            return None, title
    return None


def _annotate_line(line: str, last: str | None, backlogs: _Backlogs) -> tuple[str, str | None]:
    """The line with its ranks annotated, and the repo it leaves as the one named last."""
    named = _named(line, backlogs.siblings)
    if _REFDEF.match(line):
        return line, named[-1][1] if named else last

    def replace(m: re.Match[str]) -> str:
        picked = _pick(m.group(1), m.start(), named, last, backlogs)
        if picked is None:
            return m.group(0)
        repo, title = picked
        return "[%s%s: %s]" % (m.group(1), "" if repo is None else ", " + repo, title)

    return _TOKEN.sub(replace, line), named[-1][1] if named else last


def annotate(delta: str, state: dict[str, object], backlogs: _Backlogs) -> str:
    """`delta` with each backlog rank outside a code fence annotated; updates `state` in place."""
    fence = state.get("fence")
    last = state.get("repo")
    out: list[str] = []
    for line in delta.splitlines(keepends=True):
        opener = _FENCE.match(line)
        if isinstance(fence, str):
            if opener and opener.group(1)[0] == fence[0] and len(opener.group(1)) >= len(fence):
                fence = None
            out.append(line)
            continue
        if opener:
            fence = opener.group(1)
            out.append(line)
            continue
        line, last = _annotate_line(line, last if isinstance(last, str) else None, backlogs)
        out.append(line)
    state["fence"], state["repo"] = fence, last
    return "".join(out)


def state_path(session: str) -> Path | None:
    """Where a session's display state lives, or None for an id that is not a plain name."""
    if not _SESSION.fullmatch(session):
        return None
    return claude_paths.config_dir() / "bitranox" / "backlog-display" / (session + ".json")


def _load_state(path: Path | None, message: str) -> dict[str, object]:
    if path is not None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("message") == message:
                return {str(k): v for k, v in data.items()}
        except (OSError, ValueError):
            pass
    return {"message": message, "fence": None, "repo": None}


def _save_state(path: Path | None, state: dict[str, object]) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


def _drop_state(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def main(stdin: IO[str] | None = None, stdout: IO[str] | None = None) -> int:
    """Print the annotated line for a MessageDisplay event when any rank changed. Always 0."""
    try:
        event = json.loads((stdin or sys.stdin).read() or "null")
    except ValueError:
        return 0
    if not isinstance(event, dict) or event.get("hook_event_name") != "MessageDisplay":
        return 0
    delta, cwd = event.get("delta"), event.get("cwd")
    if not isinstance(delta, str) or not isinstance(cwd, str) or not delta:
        return 0
    session, message = event.get("session_id"), event.get("message_id")
    path = state_path(session) if isinstance(session, str) else None
    state = _load_state(path, message if isinstance(message, str) else "")
    shown = annotate(delta, state, _Backlogs(Path(cwd)))
    if event.get("final") is True:
        _drop_state(path)
    else:
        _save_state(path, state)
    if shown != delta:
        answer = {"hookSpecificOutput": {"hookEventName": "MessageDisplay", "displayContent": shown}}
        (stdout or sys.stdout).write(json.dumps(answer))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - a display hook must never hold up the reply
        sys.exit(0)
