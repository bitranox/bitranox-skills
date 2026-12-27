#!/usr/bin/env python3
"""PostToolUse(Write|Edit|MultiEdit|Bash|PowerShell|Monitor) hook: auto-realign markdown tables after a write.

Formatter-on-save for markdown tables (Mode A). When a markdown file is written or edited, reuse the
docs-md-table-formatting skill's `reformat_tables.reformat_file()` to realign its tables in place, so a
table can never ship misaligned and the "reformat after editing a table" rule cannot be skipped.

Bash is covered too, and that is the point: Write and Edit declare their target, so the rule held
for them, while a heredoc, a `python3 -` script or `sed -i` wrote markdown with no declared path
and slipped past entirely. For a Bash event the hook looks at which markdown actually changed
under the working directory instead of parsing the command, which cannot see a runtime path.
Monitor is registered for the same reason: it carries a shell command too, so it can write markdown
with no declared path in exactly the same way. The scan never parses the command - it reads what
changed on disk - so it keys on the event CARRYING a command rather than on the tool being a shell,
and any command-carrying tool the matcher admits is covered.

NotebookEdit is deliberately NOT registered: its event names the target `notebook_path`, which
always ends in `.ipynb`, never in `_MD_SUFFIXES`, so there is nothing to reformat. hooks.json
keeps this hook and `tell-sweep.py` in their own PostToolUse group without NotebookEdit, while the
hooks that do read `notebook_path` keep it.

A checkout can opt out as a whole: `git config bitranox.reformatMdTables false`, run once inside
it. That is for an UPSTREAM checkout the working directory itself belongs to (a vendored
microsoft/openvmm mirror, say), whose docs are someone else's style: realigning them is churn that
diverges from upstream on every edit. The nested-repo prune below only covers a checkout BELOW the
working directory, and nothing in a checkout says whose style it follows, so the owner says it.
The knob is per checkout and never committed. Unset, or any other value, keeps the formatter on.

Silent by design: it just fixes the file. `reformat_tables` is safe-by-design (it bails on tables
with inconsistent column counts and skips non-markdown fenced code blocks), so a normal edit is left
alone. Pure standard library plus the shipped reformat script. Every failure path exits 0, so a
broken hook never wedges a turn.

Decisions:

- After a command, a file whose content equals the last commit is not realigned. Why: mtime says a
  file was written, never that it changed, so a `touch`, a copy or a formatter that rewrote a file
  with the same bytes left a table diff in a document the session never edited. git also stamps
  every file it checks out with the current time, and the record of git writes is kept per working
  directory, so it cannot see `git worktree add` or `git -C` run from another one. Evidence:
  reproduced with one committed document and a `touch`, and (2026-12-23) with `git worktree add` run
  from another repo and from the main checkout. Consequence: a table written AND committed by the same
  command is not realigned either. Write and Edit name their file, so they realign it as before.
  Reopen if: misaligned tables reach commits by that route often enough to matter. Pinned by
  `test_a_committed_file_only_restamped_by_a_command_is_left_alone`,
  `test_a_doc_git_checked_out_into_a_new_worktree_is_left_alone` and
  `test_the_edit_tools_still_realign_a_file_equal_to_its_commit`.
- Rejected: recording the git write against the target directory too. It needs every way of naming a
  target parsed, and misses git run by a script or by the harness.
- Rejected: asking `git diff` or `git status` which files changed. Both run the clean filters the
  checkout's config names, and `status` may write the index, after every shell command. Pinned by
  `test_a_checkout_s_clean_filter_is_never_run_by_the_scan`.
- No git call here fetches a missing object. Why: in a partial clone git gets one on demand, and
  that starts the transport program the checkout's own config names (core.sshCommand, a remote
  helper), here after every shell command. Evidence: with git 2.53 a marker program ran for
  `ls-tree` on a missing tree and for `ls-files` on a missing .gitignore of a directory outside a
  sparse checkout; GIT_NO_LAZY_FETCH=1 alone and an empty GIT_ALLOW_PROTOCOL alone each stopped
  both. The second is for a git that does not know the first. The config read opens no object and
  carries both all the same, so no later call has to be judged. Pinned by
  `test_every_git_call_of_the_hook_carries_both_guards`,
  `test_a_commit_with_missing_trees_is_not_fetched_and_nothing_is_restyled` and
  `test_a_missing_gitignore_is_not_fetched_by_the_file_listing`.
- A commit git cannot list is unknown, so nothing is realigned; only a branch that git says does not
  exist yet counts as "nothing is committed". Why: the second answer realigns every file just
  written, committed ones included, and ls-tree exits 128 for both. Consequence: in a clone that
  lacks its trees a new table stays as written, and so does one written before the first commit
  under a git without `show-ref --exists`. Reopen if: git can say which paths a missing tree holds.
  Pinned by `test_a_commit_with_missing_trees_is_not_fetched_and_nothing_is_restyled`,
  `test_a_damaged_commit_is_unknown_and_nothing_is_restyled`,
  `test_a_git_that_cannot_say_whether_the_branch_exists_restyles_nothing` and
  `test_before_the_first_commit_every_file_is_new`.
"""
import importlib.util
import json
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from hook_event import PostToolUseEvent, parse_post_tool_use
from lazy_load import lazy_module
import self_improve_signals as sig
from shell_text import is_git_verb, iter_segments, strip_heredoc_bodies

if TYPE_CHECKING:
    import hashlib
    import subprocess
else:
    hashlib = lazy_module("hashlib")
    subprocess = lazy_module("subprocess")

_MD_SUFFIXES = (".md", ".markdown", ".mdown", ".mkd")

# Bash writes markdown without declaring a path, so the fallback looks at what
# changed. Bounded so a big tree cannot make the hook slow: only files touched
# inside the window, only this many of them, never inside a vendored, cache or
# temp tree, and, outside a git checkout, only for this long.
_BASH_WINDOW_SECONDS = 120
_BASH_FILE_CAP = 40
# The walk outside a git checkout runs after EVERY shell command. With the cwd at a home directory
# holding dozens of build trees it read gigabytes of directory metadata for minutes per call, so it
# stops when this runs out and keeps what it found: a missed file costs one unaligned table, a hung
# hook costs every later command.
_BASH_SCAN_BUDGET_SECONDS = 1.0
# How long `git ls-files` may take. On a timeout nothing is reformatted: a checkout git cannot list
# in time is one a Python walk would cover more slowly still.
_GIT_LIST_TIMEOUT_SECONDS = 5
# Directories never scanned, gitignored or not: version control, tool caches, dependency trees and
# temp dirs hold no markdown anybody authored in this session.
_SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".pytype", ".pyre", ".hypothesis",
    ".tox", ".nox", ".eggs", "__pypackages__", "site-packages", "dist-packages",
    "node_modules", "bower_components", ".next", ".nuxt", ".svelte-kit", ".parcel-cache", ".turbo",
    ".cache", "tmp", "temp", ".tmp", ".gradle", ".terraform",
})
_SKIP_SUFFIXES = (".egg-info",)
# A virtualenv is matched by its name PREFIX (.venv-3.12, .venv-win, .venv-bmk) and by the
# pyvenv.cfg every venv holds, never by the exact name ".venv": each venv the scan enters costs its
# whole site-packages on every call.
_VENV_PREFIX = ".venv"
# The Cache Directory Tagging spec file: Cargo's target/, ~/.cache and many build tools write one,
# so it marks a generated tree whatever the directory is called. build/, dist/ and target/ are not
# skipped by NAME because a project can keep authored docs under any of them.
_CACHEDIR_TAG = "CACHEDIR.TAG"
# The same skip set as ignore patterns for git, so its untracked traversal never enters them either.
_GIT_EXCLUDES = (
    *(f"--exclude={name}/" for name in sorted(_SKIP_DIRS)),
    f"--exclude={_VENV_PREFIX}*/",
    *(f"--exclude=*{suffix}/" for suffix in _SKIP_SUFFIXES),
)
_GIT_MD_PATHSPECS = tuple(f":(icase)*{suffix}" for suffix in _MD_SUFFIXES)


def _skipped_name(name: str) -> bool:
    """True when a directory called `name` is never scanned, whatever holds it."""
    return name in _SKIP_DIRS or name.startswith(_VENV_PREFIX) or name.endswith(_SKIP_SUFFIXES)


def _prune(here: Path, name: str) -> bool:
    """True when the walk must not descend into `here / name`: a vendored, cache or temp tree, a
    virtualenv, a tagged cache directory, a nested repository (see
    `_markdown_paths_from_a_command`), or a junction."""
    if _skipped_name(name):
        return True
    sub = here / name
    # A junction is a directory to os.walk on Windows: never enter one (one pointing at an
    # ancestor repeats the tree).
    return (os.path.isjunction(sub) or (sub / ".git").exists()
            or (sub / "pyvenv.cfg").is_file() or (sub / _CACHEDIR_TAG).is_file())

# git subcommands that rewrite tracked files wholesale. Every markdown they touch
# gets a fresh mtime and so looks just-written to the scan below, but none of it
# was authored by the operator - it is whatever the target revision holds.
_GIT_TREE_WRITERS = frozenset({
    "checkout", "switch", "merge", "rebase", "pull", "clone", "reset",
    "stash", "cherry-pick", "revert", "am", "apply", "restore", "worktree",
})


OPT_OUT_KEY = "bitranox.reformatMdTables"

# Variables that point git at a repository other than the one `-C` names. A hook launched from a
# git hook of a linked worktree inherits GIT_DIR, and git reads it BEFORE `-C`, so the knob would be
# read from the wrong checkout.
_GIT_SCOPE_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")


def _git_env() -> dict[str, str]:
    """The environment of every git call here: the checkout `-C` names, and never a fetch.

    A partial clone fetches a missing object on demand, through whatever transport program its own
    config names. The empty protocol list refuses every transport for a git too old to know
    GIT_NO_LAZY_FETCH."""
    env = {k: v for k, v in os.environ.items() if k not in _GIT_SCOPE_VARS}
    return {**env, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}


def opted_out(directory) -> bool:
    """True when the checkout holding `directory` set `bitranox.reformatMdTables` to false.

    Asked through git itself (`--bool` normalises false/no/off/0), so a worktree's shared config,
    an include and a global setting all count the way git counts them. Any failure - no git, not a
    checkout, a timeout - answers False: the formatter stays on unless the owner said otherwise.
    """
    try:
        done = subprocess.run(
            ["git", "-C", str(directory), "config", "--bool", "--get", OPT_OUT_KEY],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=5, env=_git_env(), check=False,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return done.returncode == 0 and done.stdout.strip() == "false"


def _rewrites_the_tree(command: str, tool_name=None) -> bool:
    """Whether a shell command runs a git subcommand that rewrites tracked files.

    The path-guessing fallback below must not fire for these. Reformatting a file
    git just wrote is never what was asked for, and mid-operation it is
    destructive: a `git merge` in a re-cut sequence aborted with "your local
    changes would be overwritten" because this hook had modified the files the
    next merge needed, leaving a half-assembled integration branch.

    Matched on the SUBCOMMAND, so read-only git (log, status, diff) still allows
    the fallback - a doc written beside `git log` is the operator's.

    Asked per STATEMENT through shell_text, because the subcommand also has to be a
    command rather than data. Scanning the raw command matched a git verb the text
    merely NAMED, so writing a doc whose body explains how to recover from a merge
    turned this fallback off for that very write and the table it wrote shipped
    misaligned - the one case where the hook is the only formatter in the loop.

    KNOWN GAP, measured rather than assumed. Heredoc bodies ARE stripped, so a script
    written and executed by one command - `cat > s.sh <<EOF ... git merge ... EOF;
    bash s.sh` - rewrites the tree without this seeing it. That is 8 of the 360
    firings this walk removes on the real corpus. Not stripping is NOT the fix: a
    quoted heredoc delimiter makes its body literal, so markdown backticks around
    `git merge --abort` would then parse as a command substitution and reinstate
    exactly the defect this walk exists to close. Detecting write-then-run needs
    ordering the write against the execution, the same gap already open against
    gated-prep-nudge; it belongs there, once, not hand-rolled here.
    """
    for _at, segment in iter_segments(strip_heredoc_bodies(command or ""), tool_name):
        if is_git_verb(segment.strip().lstrip("(").strip(), _GIT_TREE_WRITERS, tool_name or "Bash"):
            return True
    return False


def _git_rewrite_marker(cwd):
    """Where the last-git-tree-write time for `cwd` is recorded. Keyed per project (not per
    session): the mtime scan below is itself per-cwd, so the marker must be too."""
    return sig.audit_dir() / (sig.proj_key(cwd) + ".reformat-md-git-rewrite.txt")


def _record_git_rewrite(cwd):
    """Note that a git command just rewrote the tree at `cwd`. `_rewrites_the_tree` only stops
    the SAME event's own mtime scan from picking the restamped files up; without this record, the
    NEXT, unrelated, non-git Bash call within `_BASH_WINDOW_SECONDS` has no memory of the git
    write and reformats the file anyway, because its mtime alone looks just-written. Never raises."""
    try:
        marker = _git_rewrite_marker(cwd)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(repr(time.time()), encoding="utf-8")
    except OSError:
        pass


def _last_git_rewrite(cwd):
    """time.time() of the last recorded git-tree-write at `cwd`, else None. Never raises. A
    marker older than `_BASH_WINDOW_SECONDS` needs no special handling: it only ever excludes a
    file whose own mtime is just as old, which the `cutoff` test below already drops."""
    try:
        return float(_git_rewrite_marker(cwd).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _reformat_file_fn():
    """Import reformat_file() from the docs-md-table-formatting skill (resolved from the plugin root)."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    base = Path(root) if root else Path(__file__).resolve().parent.parent
    script = base / "skills" / "docs-md-table-formatting" / "reformat_tables.py"
    spec = importlib.util.spec_from_file_location("_bx_reformat_tables", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.reformat_file


def _markdown_paths_from_a_command(event: PostToolUseEvent) -> list[str]:
    """Return markdown files a shell command just wrote.

    Write and Edit announce their target in ``file_path``; a command does not. A
    heredoc, a ``python3 -`` script or a ``sed -i`` writes markdown with no
    declared path at all, so the formatter-on-save silently did not apply to any
    of them and a table written that way shipped misaligned.

    Rather than parse the command, which cannot see a path built at runtime, look
    at what actually changed: markdown under the working directory whose mtime
    falls inside the window this command ran in. mtime says a file was written, not
    that anything in it changed, so inside a checkout a file whose content equals the
    last commit is dropped (`_Committed`): nobody edited it, and realigning it would
    leave a diff the session did not make.

    Which files are candidates: inside a git checkout, the ones git lists (tracked,
    plus untracked that no .gitignore, info/exclude or global excludes file
    ignores), read from the index in milliseconds instead of a directory walk.
    Outside a checkout, a walk bounded by `_BASH_SCAN_BUDGET_SECONDS`. Both skip
    the cache, dependency and temp trees in `_SKIP_DIRS` even where nothing ignores
    them, and the walk also skips a directory holding a CACHEDIR.TAG.

    A NESTED REPOSITORY is never scanned, and it is not a cosmetic rule. mtime says
    a file was written, never by whom: a `git checkout`, `merge` or `clone` inside
    a checkout vendored under the working directory restamps every file it touches,
    and the scan would then read someone else's source as ours and restyle it,
    which is permanent divergence from upstream for a style it never adopted. git
    does not list a nested repository's files, and the walk prunes any directory
    holding its own `.git`. The working directory's own repo stays in scope.
    """
    raw_cwd = event.get("cwd") or "."
    if _rewrites_the_tree((event.get("tool_input") or {}).get("command") or "", event.get("tool_name")):
        _record_git_rewrite(raw_cwd)
        return []
    cwd = Path(raw_cwd)
    if not cwd.is_dir():
        return []
    # Asked before any scan: an opted-out checkout, or a global `false`, must cost no scan at all.
    if opted_out(cwd):
        return []
    cutoff = time.time() - _BASH_WINDOW_SECONDS
    # Files git itself restamped (tracked by cwd, above) are excluded even when their mtime is
    # inside the window: a file genuinely written by THIS command always has a newer mtime than
    # an earlier git write, so this never drops a real target.
    git_rewrite = _last_git_rewrite(raw_cwd)
    listed = _git_listed_markdown(cwd)
    candidates = listed if listed is not None else _walked_markdown(cwd)
    committed = _Committed(cwd) if listed is not None else None
    found: list[str] = []
    for path in candidates:
        # Dropping untouched files BEFORE the cap counts, or a copy that restamps a whole docs tree
        # uses the cap up and the one edited file is never reached.
        if len(found) >= _BASH_FILE_CAP:
            break
        if not _just_written(path, cutoff=cutoff, git_rewrite=git_rewrite):
            continue
        if committed is None or not committed.holds(path):
            found.append(str(path))
    return found


def _just_written(path: Path, *, cutoff: float, git_rewrite: float | None) -> bool:
    """True when `path` was written inside the window and after the last recorded git rewrite."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return False
    if mtime < cutoff:
        return False
    return git_rewrite is None or mtime > git_rewrite


class _Committed:
    """What the last commit holds below a directory, asked of git once and only when needed.

    Compared by blob id instead of `git diff` or `git status`: those run the clean filters a
    checkout's own config names, and `status` may rewrite the index, after every shell command.
    """

    def __init__(self, cwd: Path, *, budget: float = _BASH_SCAN_BUDGET_SECONDS) -> None:
        self._cwd = cwd
        self._budget = budget
        self._deadline: float | None = None
        self._blobs: dict[str, str] | None = None

    def holds(self, path: Path) -> bool:
        """True when `path` needs no realigning: its content is the committed one, or that could
        not be told (git did not answer, or a mass restamp used up the time for reading files).
        A link is judged by the file it leads to, since that is the file a rewrite changes."""
        if self._deadline is None:
            self._blobs = self._read_blobs()
            self._deadline = time.monotonic() + self._budget
        if self._blobs is None or time.monotonic() >= self._deadline:
            return True
        blob = self._blobs.get(self._name(path))
        if blob is None:
            return False
        try:
            data = path.read_bytes()
        except OSError:
            return False
        # The second form is a checkout that converts line endings: LF in the commit, CRLF on disk.
        return blob in (_blob_id(data, blob), _blob_id(data.replace(b"\r\n", b"\n"), blob))

    def _name(self, path: Path) -> str:
        """`path` as git names it below the directory; an unusable link is a name git lacks."""
        try:
            if path.is_symlink():
                return path.resolve(strict=True).relative_to(self._cwd.resolve()).as_posix()
            return path.relative_to(self._cwd).as_posix()
        except (OSError, RuntimeError, ValueError):
            return ""

    def _read_blobs(self) -> dict[str, str] | None:
        """Blob id by name for every markdown file in HEAD; {} before the first commit, None when
        git could not list it (no answer, or a tree this clone does not have)."""
        done = _git_answer(self._cwd, "ls-tree", "-r", "-z", "HEAD")
        if done is None:
            return None
        if done.returncode != 0:
            return {} if _has_no_commit_yet(self._cwd) else None
        blobs: dict[str, str] = {}
        for entry in done.stdout.split(b"\0"):
            head, _, raw = entry.partition(b"\t")
            name = os.fsdecode(raw)
            if name.lower().endswith(_MD_SUFFIXES):
                blobs[name] = head.split()[-1].decode("ascii")
        return blobs


def _git_answer(cwd: Path, *arguments: str) -> subprocess.CompletedProcess[bytes] | None:
    """What git says about the checkout at `cwd`, or None when it did not answer in time."""
    try:
        return subprocess.run(["git", "-C", str(cwd), *arguments], capture_output=True,
                              timeout=_GIT_LIST_TIMEOUT_SECONDS, env=_git_env(), check=False)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _has_no_commit_yet(cwd: Path) -> bool:
    """True only when git says HEAD is on a branch that does not exist yet.

    `ls-tree` exits 128 for that and for every failure alike, and `rev-parse --verify` exits 1 for a
    damaged branch too. `show-ref --exists` keeps them apart: 2 is missing, 1 is a failed lookup. A
    git without that option exits 129, which counts as "cannot tell"."""
    head = _git_answer(cwd, "symbolic-ref", "--quiet", "HEAD")
    if head is None or head.returncode != 0:
        return False
    branch = _git_answer(cwd, "show-ref", "--exists", os.fsdecode(head.stdout.rstrip(b"\r\n")))
    return branch is not None and branch.returncode == 2


def _blob_id(data: bytes, like: str) -> str:
    """The id git gives `data` as a blob, in the hash the repository uses (seen from `like`)."""
    digest = hashlib.sha256 if len(like) == 64 else hashlib.sha1
    return digest(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _git_listed_markdown(cwd: Path) -> list[Path] | None:
    """Markdown under `cwd` that git lists: tracked, plus untracked and not ignored.

    None when `cwd` is not inside a git checkout (git says so, or there is no git), which sends
    the caller to the bounded walk. Any other failure, a timeout included, is [] rather than None:
    a checkout git cannot list is not one to walk by hand after every command.

    `--cached` is there for a file written and staged by the same command, which `--others` no
    longer lists. A tracked file inside a skipped directory is dropped here, because `--exclude`
    only shapes the untracked listing.
    """
    # core.fsmonitor may name a program in the checkout's own config, and listing untracked files
    # would run it after every shell command in whatever checkout the session sits in.
    command = ["git", "-c", "core.fsmonitor=false", "-C", str(cwd), "ls-files", "-z", "--cached",
               "--others", "--exclude-standard", *_GIT_EXCLUDES, "--", *_GIT_MD_PATHSPECS]
    try:
        done = subprocess.run(command, capture_output=True, timeout=_GIT_LIST_TIMEOUT_SECONDS,
                              env=_git_env(), check=False)
    except FileNotFoundError:
        return None
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    if done.returncode == 128:
        # 128 is also a checkout git failed to list, such as a refused fetch in an older git.
        inside = _git_answer(cwd, "rev-parse", "--is-inside-work-tree")
        return [] if inside is not None and inside.stdout.strip() == b"true" else None
    if done.returncode != 0:
        return []
    listed: list[Path] = []
    for raw in done.stdout.split(b"\0"):
        if not raw:
            continue
        relative = Path(os.fsdecode(raw))
        if any(_skipped_name(part) for part in relative.parts[:-1]):
            continue
        listed.append(cwd / relative)
    return listed


def _walked_markdown(cwd: Path, *, budget: float = _BASH_SCAN_BUDGET_SECONDS) -> Iterator[Path]:
    """Markdown files under `cwd`, by a walk that stops after `budget` seconds.

    A generator, so the caller's file cap also stops the walk from descending further.
    """
    deadline = time.monotonic() + budget
    for dirpath, dirnames, filenames in os.walk(cwd):
        if time.monotonic() >= deadline:
            return
        here = Path(dirpath)
        dirnames[:] = [d for d in dirnames if not _prune(here, d)]
        for name in filenames:
            if name.lower().endswith(_MD_SUFFIXES):
                yield here / name


def main():
    try:
        event = parse_post_tool_use(json.load(sys.stdin))
    except Exception:  # noqa: BLE001
        return 0
    if event is None:
        return 0
    path = (event.get("tool_input") or {}).get("file_path") or ""
    if path.lower().endswith(_MD_SUFFIXES) and Path(path).is_file():
        if opted_out(Path(path).parent):
            return 0
        targets = [path]
    elif isinstance((event.get("tool_input") or {}).get("command"), str):
        targets = _markdown_paths_from_a_command(event)
    else:
        return 0  # not a markdown file -> nothing to align
    if not targets:
        return 0
    try:
        reformat = _reformat_file_fn()
    except Exception:  # noqa: BLE001 - no formatter means nothing to do for ANY file
        return 0
    for target in targets:
        _reformat_one(reformat, target)
    return 0


def _reformat_one(reformat, target) -> bool:
    """Realign one file in place; False when that file could not be reformatted.

    One file's failure is that file's alone. A non-UTF-8 or unreadable markdown found by the Bash
    scan used to end the whole loop, so every target after it went unformatted.
    """
    try:
        reformat(target)  # in-place realign; bails safely on malformed tables
    except Exception:  # noqa: BLE001 - a bad file must never wedge a turn
        return False
    return True


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        sys.exit(0)
