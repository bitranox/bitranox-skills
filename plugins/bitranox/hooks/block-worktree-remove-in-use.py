#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell) guard: refuse `git worktree remove` while a process works inside it.

A process whose working directory is deleted under it fails for reasons that have nothing to do
with its job, and the failure reads like a real result. Each of these happened, each from a worktree
removed while something still ran there:

- a CI waiter printed "success" for a green run and then exited 1 on `getcwd`;
- a background `git push` had its pre-push gate still running the test suite there: the suite
  printed a block of failures and the push reported exit 1, although the ref was already on origin;
- a subagent resumed after its isolation worktree was removed failed every Bash call it made.

So this refuses `git worktree remove <path>` (with or without `--force`) while any live process
other than this hook and its own ancestors has its current directory at or below `<path>`, and names
each one (pid, command line, directory). Wait for them to finish - a background task's completion
notice says so - then remove the worktree.

Decisions:

- The holders are read from `/proc/<pid>/cwd`. On a platform without `/proc` (macOS, Windows) the
  guard cannot see them and stays silent rather than guess. macOS would need `lsof`, which is not
  wired here. Windows refuses to delete a directory a process sits in (measured on the Windows dev
  VM: `rmdir /s /q` left exactly the held directory behind, "in use by another process"), so the
  removal fails there by itself, though the files below it may already be gone.
- This hook's own process and every ancestor of it are not holders. The hook runs inside the
  session (directly or in its resident hook server), whose directory may well be the worktree the
  command is about to leave; counting them would refuse every removal issued from inside it.
- Only a process this user may inspect is seen: another user's `/proc/<pid>/cwd` is unreadable and
  is skipped, so a holder owned by someone else is not reported.
- A path is "inside" when it equals the worktree or continues it after a separator, so a sibling
  named `<worktree>-old` is not a holder.
- The removed path is resolved the way the shell and git do: every `cd` before the statement (a
  `cd` inside a subshell ends with it), then the statement's own `git -C` values. A relative path
  whose base cannot be read is not judged; a guess could name the wrong directory and refuse a
  harmless removal.
- Only `git worktree remove` is judged. `rm -rf <worktree>` and `git worktree prune` are not: the
  first removes a directory nobody has named as a worktree, the second removes only worktrees whose
  directory is already gone.

Gitignored files that are not build or cache output (user decision 2026-12-17, "Build it, refuse
once (Recommended)"): `git worktree remove` deletes them without asking and no commit holds them, so
a subagent's notes.txt or a review's findings log written there is gone for good. When no process
holds the worktree, the first removal of it in a session is refused with the list of such files
(from `git ls-files --others --ignored --directory`, a directory collapsed to one entry); the same removal then passes.
Measured before building: 1 of 28 live worktrees held any (a `.bitranox/` notes directory).

- Cache is named in CACHE_NAMES, plus any `.venv*` directory and any `*.egg-info`; an entry counts
  as cache when any component of its path is one of these. Everything else counts, `.env` included.
- The refusal is recorded per session AND worktree path before it is shown; a session with no id,
  a state dir that cannot be written, or a git that cannot list the worktree lets the removal
  through, because a refusal that cannot be recorded would refuse the retry forever.
- The listing uses `git ls-files`, never `git status`: the worktree's own config can name programs
  (`core.fsmonitor`, a clean filter, submodule commands) that status would run, and ls-files reads
  no file content; fsmonitor is switched off as well. Each listed name has its non-printable
  characters escaped.
- A holder (above) is refused every time and is checked first: it is the larger harm.

NOT GUARDED, deliberately: an IDLE subagent that will be resumed into the worktree. Between its
calls no process sits there, so nothing on the machine says it will come back; the git-worktrees
skill covers that case in prose.

Exit 2 through `shell_text.refuse`; every other path, any error included, exits 0. ASCII only.
"""

import json
import os
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module, lazy_re
from hook_event import parse_pre_tool_use
import shell_text
from self_improve_signals import session_state_path
from shell_text import (
    argv_for_match,
    blank_heredoc_bodies,
    commands_only_aligned,
    directory_change,
    git_segment_dir,
    git_verb_operands,
    is_shell_tool,
    iter_segments,
    resolve_path,
)

if TYPE_CHECKING:
    import hashlib
    import subprocess
else:
    hashlib = lazy_module("hashlib")
    subprocess = lazy_module("subprocess")

__all__ = ["CACHE_NAMES", "Holder", "assess", "holders_in", "ignored_keepers", "is_cache", "main",
           "removal_targets"]

PROC = Path("/proc")
_SHOWN = 5
_COMMAND_CHARS = 120
_PID = lazy_re(r"[0-9]+")
_SUBSHELL_OPENERS = frozenset({"(", "$(", "<(", ">("})
_GIT_TIMEOUT_S = 10
_FLAG_PREFIX = ".worktree-remove-ignored-"

CACHE_NAMES = frozenset({
    "uv.lock", "__pycache__", "target", "build", "dist", "node_modules", ".pytest_cache",
    ".ruff_cache", ".mypy_cache", ".hypothesis", ".import_linter_cache", "coverage.xml",
})


@dataclass(frozen=True)
class Holder:
    """A process whose current directory lies inside a worktree about to be removed."""

    pid: int
    cwd: str
    command: str


def removal_targets(command: str, cwd: str | None, tool_name: str = "Bash") -> list[str]:
    """Absolute, symlink-resolved paths that `git worktree remove` statements in `command` delete.

    Args:
        command: the whole tool call.
        cwd: where the call starts; None leaves relative paths unreadable.
        tool_name: "Bash" or "PowerShell".

    Returns:
        One path per readable removal, in the order they run.

    Examples:
        >>> removal_targets("git worktree remove --force /r/wt", None) == [os.path.realpath("/r/wt")]
        True
        >>> removal_targets("git worktree list", "/r")
        []
    """
    masked = commands_only_aligned(command, tool_name)
    raw = blank_heredoc_bodies(command)
    segments = list(iter_segments(masked, tool_name))
    here, saved, targets = cwd, [], []
    for number, (at, segment) in enumerate(segments):
        end = at + len(segment)
        following = segments[number + 1][0] if number + 1 < len(segments) else end
        here = _judge_statement(raw[at:end], here, targets, tool_name)
        separator = masked[end:following]
        if separator in _SUBSHELL_OPENERS:
            saved.append(here)
        elif separator == ")" and saved:
            here = saved.pop()
    return targets


def _judge_statement(statement: str, here: str | None, targets: list[str], tool_name: str) -> str | None:
    """Append the path this statement removes, if any, and return the directory in force after it."""
    changed, landing = directory_change(statement, here, tool_name)
    if changed:
        return landing
    tokens = argv_for_match(statement.strip(), tool_name)
    is_worktree, where = git_segment_dir(tokens, ("worktree",), here, tool_name)
    if not is_worktree:
        return here
    path = _removed_operand(git_verb_operands(tokens, ("worktree",), tool_name) or [])
    resolved = resolve_path(path, where, tool_name) if path else None
    if resolved:
        targets.append(os.path.realpath(resolved))
    return here


def _removed_operand(operands: Sequence[str]) -> str | None:
    """The path of `worktree remove [options] [--] <path>`, or None for any other subcommand."""
    if not operands or operands[0] != "remove":
        return None
    options_end = False
    for word in operands[1:]:
        if not options_end and word == "--":
            options_end = True
        elif options_end or not word.startswith("-"):
            return word
    return None


def holders_in(targets: Iterable[str], *, proc: Path = PROC,
               exclude: frozenset[int] | None = None) -> list[Holder] | None:
    """Every process whose current directory lies inside one of `targets`, or None when unknowable.

    Args:
        targets: absolute, symlink-resolved directories.
        proc: the procfs root; a missing one means this platform cannot answer.
        exclude: pids never to count; None excludes this process and its ancestors.

    Returns:
        The holders in pid order, or None when `proc` is not there.
    """
    if not proc.is_dir():
        return None
    skip = _self_and_ancestors(proc) if exclude is None else exclude
    roots = [t.rstrip(os.sep) or os.sep for t in targets]
    found: list[Holder] = []
    for entry in os.scandir(proc):
        if not _PID.fullmatch(entry.name) or int(entry.name) in skip:
            continue
        try:
            cwd = os.readlink(os.path.join(entry.path, "cwd"))
        except OSError:
            continue                     # gone, or another user's: not visible from here
        if any(_inside(cwd, root) for root in roots):
            found.append(Holder(int(entry.name), cwd, _command_line(entry.path)))
    return sorted(found, key=lambda holder: holder.pid)


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root if root.endswith(os.sep) else root + os.sep)


def _command_line(proc_dir: str) -> str:
    try:
        raw = Path(proc_dir, "cmdline").read_bytes()
    except OSError:
        return "?"
    text = raw.rstrip(b"\0").replace(b"\0", b" ").decode("utf-8", "replace")
    return text if len(text) <= _COMMAND_CHARS else text[: _COMMAND_CHARS - 3] + "..."


def _self_and_ancestors(proc: Path) -> frozenset[int]:
    """This process and every parent up to init, read from `<proc>/<pid>/stat`."""
    chain, pid = set(), os.getpid()
    while pid > 0 and pid not in chain:
        chain.add(pid)
        try:
            stat = Path(proc, str(pid), "stat").read_text(encoding="utf-8", errors="replace")
        except OSError:
            break
        # Field 4 is the parent pid; field 2 (the name) is parenthesised and may hold spaces.
        fields = stat[stat.rfind(")") + 2:].split()
        pid = int(fields[1]) if len(fields) > 1 and _PID.fullmatch(fields[1]) else 0
    return frozenset(chain)


def is_cache(path: str) -> bool:
    """True when any component of `path` is build or cache output.

    Examples:
        >>> is_cache("a/__pycache__/"), is_cache(".venv-win/"), is_cache("notes.txt")
        (True, True, False)
    """
    return any(_cache_component(part) for part in path.replace("\\", "/").strip("/").split("/"))


def _cache_component(part: str) -> bool:
    return part in CACHE_NAMES or part.startswith(".venv") or part.endswith(".egg-info")


def ignored_keepers(worktree: str) -> list[str] | None:
    """Gitignored entries of `worktree` that are not cache, or None when git cannot list them.

    A directory whose whole content is ignored comes back as one entry ending in `/`.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        done = subprocess.run(
            # ls-files reads no file content, so the worktree's own config cannot make it run a
            # clean filter or a submodule command, as `git status` would; fsmonitor is off too.
            ["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-C", worktree,
             "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"],
            capture_output=True, env=env, timeout=_GIT_TIMEOUT_S, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    entries = done.stdout.decode("utf-8", "replace").split("\0")
    return [e for e in entries if e and not is_cache(e)]


def _first_refusal(session: object, worktree: str) -> bool:
    """Record that `session` was refused the removal of `worktree`; False when already or not storable."""
    if not isinstance(session, str) or not session.strip():
        return False
    digest = hashlib.sha256(worktree.encode("utf-8", "replace")).hexdigest()[:16]
    try:
        flag = session_state_path(session, _FLAG_PREFIX + digest)
        if flag.exists():
            return False
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text(worktree + "\n", encoding="utf-8")
    except OSError:
        return False
    return True


def assess(command: str, cwd: str | None, tool_name: str = "Bash", *, proc: Path = PROC,
           exclude: frozenset[int] | None = None, session: object = None) -> str | None:
    """The refusal message for `command`, or None when it may run.

    Args:
        command: the whole tool call.
        cwd: where the call starts.
        tool_name: "Bash" or "PowerShell".
        proc: the procfs root, a parameter so tests can point it at a missing one.
        exclude: pids never to count (see `holders_in`).
        session: the session id the ignored-files refusal is recorded under; None skips that check.

    Returns:
        The message naming each holder, or else the ignored files of a first removal, or None.
    """
    if not command or "worktree" not in command:
        return None
    targets = removal_targets(command, cwd, tool_name)
    if not targets:
        return None
    holders = holders_in(targets, proc=proc, exclude=exclude)
    if holders:
        return _message(targets, holders)
    for target in targets:
        keepers = ignored_keepers(target)
        if keepers and _first_refusal(session, target):
            return _ignored_message(target, keepers)
    return None


def _printable(name: str) -> str:
    """`name` with every character outside printable ASCII escaped, cut to _COMMAND_CHARS.

    A file name is data the model reads as part of the refusal: a newline in it must not start a
    line of its own.

    Examples:
        >>> _printable("a\\nb")
        'a\\\\nb'
    """
    text = "".join(c if " " <= c <= "~" else c.encode("unicode_escape").decode("ascii") for c in name)
    return text if len(text) <= _COMMAND_CHARS else text[: _COMMAND_CHARS - 3] + "..."


def _ignored_message(target: str, keepers: Sequence[str]) -> str:
    lines = [f"IGNORED FILES: `git worktree remove` would delete {target}, which holds gitignored "
             "files that are not build or cache output:"]
    lines += [f"  {_printable(path)}" for path in keepers[:_SHOWN]]
    if len(keepers) > _SHOWN:
        lines.append(f"  ... and {len(keepers) - _SHOWN} more")
    lines.append(
        "A `git worktree remove` deletes them without asking, and no commit holds them, so notes or "
        "a findings log written there are gone for good. Copy out what you still need, or confirm "
        "nothing is, then run the same removal again: it passes (refused once per worktree in a "
        "session)."
    )
    return "\n".join(lines)


def _message(targets: Sequence[str], holders: Sequence[Holder]) -> str:
    lines = [
        "WORKTREE IN USE: `git worktree remove` would delete "
        + ", ".join(targets)
        + " while these processes still work inside it:"
    ]
    lines += [f"  pid {h.pid}: {h.command}  (cwd {h.cwd})" for h in holders[:_SHOWN]]
    if len(holders) > _SHOWN:
        lines.append(f"  ... and {len(holders) - _SHOWN} more")
    lines.append(
        "A process whose directory is deleted under it fails for reasons unrelated to its job, and "
        "its exit code then reads as a real result (a pushed ref reported as a failed push, a green "
        "CI run reported as exit 1). Wait until each one has finished - a background task's "
        "completion notice says so - and then remove the worktree. A holder from another session "
        "means the worktree is not yours to remove yet."
    )
    return "\n".join(lines)


def main() -> int:
    try:
        event = parse_pre_tool_use(json.load(sys.stdin))
    except ValueError:                                   # no or invalid stdin: nothing to judge
        return 0
    if event is None:
        return 0
    tool_name = event.get("tool_name")
    if not is_shell_tool(tool_name):
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    cwd = event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    message = assess(command, cwd, tool_name, session=event.get("session_id"))
    return shell_text.refuse(message) if message else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                    # a broken guard must never wedge a turn
        sys.exit(0)
