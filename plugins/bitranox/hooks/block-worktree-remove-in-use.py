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

NOT GUARDED, deliberately: an IDLE subagent that will be resumed into the worktree. Between its
calls no process sits there, so nothing on the machine says it will come back; the git-worktrees
skill covers that case in prose.

Exit 2 through `shell_text.refuse`; every other path, any error included, exits 0. ASCII only.
"""

import json
import os
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from hook_event import parse_pre_tool_use
import shell_text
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

__all__ = ["Holder", "assess", "holders_in", "main", "removal_targets"]

PROC = Path("/proc")
_SHOWN = 5
_COMMAND_CHARS = 120
_PID = re.compile(r"[0-9]+")
_SUBSHELL_OPENERS = frozenset({"(", "$(", "<(", ">("})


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


def assess(command: str, cwd: str | None, tool_name: str = "Bash", *, proc: Path = PROC,
           exclude: frozenset[int] | None = None) -> str | None:
    """The refusal message for `command`, or None when it may run.

    Args:
        command: the whole tool call.
        cwd: where the call starts.
        tool_name: "Bash" or "PowerShell".
        proc: the procfs root, a parameter so tests can point it at a missing one.
        exclude: pids never to count (see `holders_in`).

    Returns:
        The message naming each holder, or None.
    """
    if not command or "worktree" not in command:
        return None
    targets = removal_targets(command, cwd, tool_name)
    if not targets:
        return None
    holders = holders_in(targets, proc=proc, exclude=exclude)
    return _message(targets, holders) if holders else None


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
    message = assess(command, cwd, tool_name)
    return shell_text.refuse(message) if message else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                    # a broken guard must never wedge a turn
        sys.exit(0)
