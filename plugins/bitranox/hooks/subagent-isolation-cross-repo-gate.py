#!/usr/bin/env python3
"""PreToolUse(Task|Agent) gate: an isolation worktree cannot hold git work meant for another repo.

`isolation: "worktree"` gives the subagent a worktree of the SESSION's repository. A brief that
tells it to commit, push or branch in a different repository gets no isolation there: the agent
either commits on whatever branch that repo's checkout holds (often its main checkout, which other
sessions share) or makes a worktree there by hand, while the isolation worktree it was given sits
unused. Measured in the replay of 82 past isolation dispatches: a dispatch from one application
repository, told to implement and commit in a library repository beside it, did exactly that.

So the first such dispatch is refused, naming the other repositories and the lines that asked for
the work, and telling the caller to dispatch WITHOUT isolation and have the agent create its own
worktree in the target repository. The same dispatch sent again passes: a path that is only a
read reference on a line that happens to say "branch" is a false hit (the replay held one), and
the caller is the one who can tell.

Decisions (user decision 2026-12-17, OPEN-WORK [42], "Build it, refuse once (Recommended)"):

- Only lines that carry a git-write word are read, and only paths on those lines: the replay's
  word set, `commit`, `push`, `branch`, `rebase`, `merge`, `cherry-pick`, `git add` and
  `git worktree add`. A path elsewhere in the prompt is context, not an instruction to write.
- A path names a repository by its git common dir, so another worktree of the session's own
  repository is the same repository, not another. A path that does not exist is resolved from its
  nearest existing parent; one that leads to no repository is ignored.
- The Claude config dir (CLAUDE_CONFIG_DIR, else `~/.claude`) is never "another repository", even
  where it is a git repository itself: a brief names its memory store and plans there.
- The refusal is recorded per session and SET of other repositories before it is shown; a session
  with no id, a cwd outside any repository, or a state dir that cannot be written lets the dispatch
  through, since a refusal that cannot be recorded would refuse the retry forever.
- A path starting with two separators (`//host/share`, `\\\\host\\share`, `\\\\?\\`) is dropped
  before any filesystem access: on Windows, checking it would contact that host.
- At most _MAX_PATHS distinct paths are resolved per dispatch, each git call bounded by a timeout.

Measured before building: about 4 of 82 past isolation dispatches would have been refused, 2 of
them the real failure.

Exit 0 always; the refusal is a permissionDecision on stdout. ASCII only.
"""

import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from claude_paths import config_dir
from hook_event import parse_pre_tool_use
from lazy_load import lazy_module, lazy_re
from self_improve_signals import session_state_path

if TYPE_CHECKING:
    import hashlib
    import subprocess
else:
    hashlib = lazy_module("hashlib")
    subprocess = lazy_module("subprocess")

__all__ = ["Hit", "assess", "common_dir", "cross_repo_hits", "main"]

_WRITE = lazy_re(
    r"\b(?:commit|push|branch|rebase|merge|cherry-pick|git add|git worktree add)\b", re.IGNORECASE)
# An absolute path (POSIX, `~/`, or a drive letter), never a relative one: a relative path would be
# resolved against the hook's own directory and name an unrelated repository.
_PATH = lazy_re(r"(?<![\w.~/\\?:-])((?:~|[A-Za-z]:)?[/\\][^\s`'\"<>()\[\]{},;|*?]+)")
_TRAILING = ".:!"
_NETWORK = lazy_re(r"(?:[A-Za-z]:)?[/\\]{2}")
_MAX_PATHS = 20
_GIT_TIMEOUT_S = 5
_LINE_CHARS = 160
_FLAG_PREFIX = ".agent-isolation-cross-repo-"


@dataclass(frozen=True)
class Hit:
    """A repository other than the session's, named on a prompt line that asks for git writes."""

    repo: str
    line: str


def common_dir(path: str) -> str | None:
    """The absolute git common dir of the repository holding `path`, or None.

    A path that does not exist is resolved from its nearest existing parent.
    """
    probe = Path(path)
    while not probe.exists():
        if probe.parent == probe:
            return None
        probe = probe.parent
    where = probe if probe.is_dir() else probe.parent
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        done = subprocess.run(
            ["git", "-C", str(where), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, env=env, timeout=_GIT_TIMEOUT_S, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    out = done.stdout.decode("utf-8", "replace").strip()
    return os.path.realpath(out) if out else None


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def _config_roots() -> list[str]:
    try:
        return [os.path.realpath(config_dir())]
    except Exception:  # noqa: BLE001 - an unreadable config dir only narrows the exclusion
        return []


def _paths_on(line: str) -> list[str]:
    found = []
    for raw in _PATH.findall(line):
        path = raw.rstrip(_TRAILING)
        if _NETWORK.match(path):
            continue                     # a UNC or device path: touching it contacts another host
        if path.startswith("~"):
            path = str(Path.home()) + path[1:]
        if len(path) > 1:
            found.append(path)
    return found


def cross_repo_hits(prompt: str, own: str) -> list[Hit]:
    """The other repositories that write-asking lines of `prompt` name, first line per repository.

    Args:
        prompt: the dispatch brief.
        own: the git common dir of the session's repository.

    Returns:
        One Hit per other repository, in the order the prompt names them.

    Examples:
        >>> cross_repo_hits("read the docs in /nonexistent/x", "/r/.git")
        []
    """
    excluded = _config_roots()
    resolved: dict[str, str | None] = {}
    hits: dict[str, Hit] = {}
    for line in prompt.splitlines():
        if not _WRITE.search(line):
            continue
        for path in _paths_on(line):
            if path not in resolved:
                if len(resolved) >= _MAX_PATHS:
                    break
                real = os.path.realpath(path)
                resolved[path] = None if any(_inside(real, r) for r in excluded) else common_dir(real)
            repo = resolved[path]
            if repo and repo != own and repo not in hits:
                hits[repo] = Hit(repo, line.strip()[:_LINE_CHARS])
    return list(hits.values())


def _first_refusal(session: object, hits: Sequence[Hit]) -> bool:
    """Record that `session` was refused for this set of repositories; False if already or unstorable."""
    if not isinstance(session, str) or not session.strip():
        return False
    key = "\n".join(sorted(hit.repo for hit in hits))
    digest = hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:16]
    try:
        flag = session_state_path(session, _FLAG_PREFIX + digest)
        if flag.exists():
            return False
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text(key + "\n", encoding="utf-8")
    except OSError:
        return False
    return True


def _worktree_root(repo_common_dir: str) -> str:
    """The directory a reader knows the repository by: the common dir's parent for a `.git`."""
    path = Path(repo_common_dir)
    return str(path.parent) if path.name == ".git" else str(path)


def assess(tool_input: Mapping[str, object], cwd: str | None, session: object) -> str | None:
    """The refusal reason for this dispatch, or None when it may run.

    Args:
        tool_input: the Agent/Task tool input.
        cwd: the session's working directory.
        session: the session id the refusal is recorded under.

    Returns:
        The reason naming each other repository and its line, or None.
    """
    if tool_input.get("isolation") != "worktree" or not cwd:
        return None
    prompt = tool_input.get("prompt")
    if not isinstance(prompt, str) or not _WRITE.search(prompt):
        return None
    own = common_dir(cwd)
    if own is None:
        return None
    hits = cross_repo_hits(prompt, own)
    if not hits or not _first_refusal(session, hits):
        return None
    return _message(_worktree_root(own), hits)


def _printable(text: str) -> str:
    """`text` with every character outside printable ASCII escaped, so it cannot start a new line."""
    return "".join(c if " " <= c <= "~" else c.encode("unicode_escape").decode("ascii") for c in text)


def _message(own_root: str, hits: Sequence[Hit]) -> str:
    lines = [
        f"CROSS-REPO WORK IN AN ISOLATION WORKTREE: isolation \"worktree\" gives the agent a worktree "
        f"of {_printable(own_root)}, but the brief asks for git work in another repository:"
    ]
    lines += [f"  {_printable(_worktree_root(hit.repo))}: {_printable(hit.line)}" for hit in hits]
    lines.append(
        "The isolation does not reach that repository: the agent commits on whatever branch its "
        "checkout holds (often a main checkout other sessions share) or builds a worktree there by "
        "hand. Dispatch WITHOUT isolation and tell the agent to create its own worktree in the "
        "target repository first (git -C <repo> worktree add <path> -b <branch> origin/<default>), "
        "naming that path. If the repository is only something to read, send the same dispatch "
        "again: it passes (refused once per set of repositories in a session)."
    )
    return "\n".join(lines)


def main() -> int:
    try:
        event = parse_pre_tool_use(json.load(sys.stdin))
    except Exception:  # noqa: BLE001 - no/invalid stdin: do nothing
        return 0
    if event is None or event.get("tool_name") not in ("Agent", "Task"):
        return 0
    tool_input = event.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        return 0
    reason = assess(tool_input, event.get("cwd"), event.get("session_id"))
    if reason:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - a broken gate must never wedge a turn
        sys.exit(0)
