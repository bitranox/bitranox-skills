#!/usr/bin/env python3
"""PreToolUse nudge: a work session is about to fix the plugin source in place. Queue it instead.

The shape it catches: a session whose cwd is some project's work (not a plugin marketplace repo,
not the memory store) writes into a marketplace repo - an Edit or Write whose path is inside one,
or a Bash write verb naming a path inside one (`sed -i`, a redirect, `tee`, `cp`/`mv`, a Python
heredoc calling `write_text`, or a `git commit`/`push`/`add` run there). Measured over 21 days of
transcripts (2026-09-04): 93 such episodes of three or more edit, commit or test calls into the
marketplace from work projects, and the tool fixed in place was then gated, bumped, pushed and
CI-watched from a project that had nothing to do with it - 2,096 minutes of skills-repo detours,
a third of all instrumentation time in work sessions, and the share grew week on week.

What it asks for is the other route: `contrib_queue.py add` with the symptom, then back to the
work; the dream drains the queue. It is a NUDGE, because the user may well have asked for the fix
- non-blocking additionalContext, once per session, and silent in a session that invoked a
`meta-dream-*` skill, whose job the maintenance IS.

The room test is structural, never a directory name. The plugin's SOURCE is the marketplace repo
whose `.claude-plugin/marketplace.json` carries the name of the marketplace this plugin runs from
(CLAUDE_PLUGIN_ROOT is `<cache>/<marketplace>/<plugin>/<version>`, so the name is two levels up);
a linked worktree of it carries its own marketplace.json and is the same room. A repo that merely
ships its own usage skill is a marketplace too, and is NOT the plugin's source - measured on the
corpus, treating every marketplace.json as the source made ordinary work in those tool repos read
as a detour. The store is the directory named MEMORY_DIRNAME. With no plugin root to name the
source, the hook is silent rather than guessing by directory name.

Fail-open on any error. ASCII only.
"""

import functools
import json
import os
import sys
from pathlib import Path

from lazy_load import lazy_re
import self_improve_signals as sig
from shell_text import (
    directory_change,
    is_shell_tool,
    iter_segments,
    mask_data_regions,
    resolve_path,
    strip_heredoc_bodies,
)

_MARKETPLACE_MARKER = Path(".claude-plugin") / "marketplace.json"
_EDIT_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
_DREAM_SKILL = lazy_re(r"meta-dream-")

# A statement is a WRITE when one of these sits in it. Redirections count because `printf x > f`
# is how a one-liner overwrites a hook (a redirect to /dev/null lands nothing); `tee` and `cp`/`mv`
# because they land a file; the git verbs because a commit or push in the marketplace is the
# detour's last step and the one that ships it. A verb must END at the word (`merge`, not
# `merge-base`): the read-only question was measured firing as the write.
_WRITE_VERB = lazy_re(
    r"(?:^|[\s;&|(])(?:sed\s+(?:-[a-zA-Z]*i|--in-place)|tee|cp|mv|rm|rsync|install)\b"
    r"|(?:^|[\s;&|(])git\b.*?\s(?:commit|push|add|apply|am|cherry-pick|rebase|merge|checkout)(?=\s|$)"
)
# A redirect is judged on its own TARGET, never on the rest of the statement: `python3 <shipped
# script> > scratch.log` names the tool and writes the log. Measured 35 of 549 corpus firings.
#: `->` and `=>` are prose arrows, not redirects; a `$VAR` target cannot be resolved, so it is
#: never claimed to land in the repo.
_REDIRECT_TARGET = lazy_re(r"(?<![<>=-])>>?\s*(?!&)['\"]?(?!\$)([^\s'\";|&()<>]+)")
# Inside a heredoc body, a Python or shell write to a path is the shape that edits a shipped file.
_BODY_WRITE = lazy_re(r"write_text\(|write_bytes\(|open\([^)]*['\"][wa]|\.write\(|sed\s+-i|>\s*['\"]?/")
#: A path token is POSIX-absolute, home-relative, dot-relative, or a Windows drive path - the last
#: because a Bash tool on Windows (Git Bash) still carries `C:\...` paths, and a scanner that knows
#: only `/` never sees the marketplace there: measured as three green-on-POSIX tests red on the
#: windows-latest cell. A repr'd path doubles the backslashes; Path() collapses them.
_PATH_TOKEN = lazy_re(
    r"(?<![\w./-])(/[^\s'\";|&()<>]+|~/[^\s'\";|&()<>]+|\.{0,2}/[^\s'\";|&()<>]+"
    r"|[A-Za-z]:[\\/][^\s'\";|&()<>]+)"
)
_GIT_VERB = lazy_re(r"(?:^|[\s;&|(])git\b")

_NOTICE = (
    "TOOLING DETOUR: this call writes into the plugin source at %(root)s from a session whose "
    "project is %(cwd)s. Unless the user asked for this fix, do not make it here: record the "
    "symptom in one line with `contrib_queue.py add --what ... --target <hook|skill> --why ...` "
    "(home: `<plugin>/skills/meta-self-improve/`, launch via `hooks/run-python.sh`) and return "
    "to the work - the dream drains the queue. Measured over three weeks: a tool fixed in place "
    "from a work session was then gated, bumped, pushed and CI-watched there, a third of all "
    "instrumentation time in work sessions. This is said once per session."
)


def own_marketplace_name():
    """The name of the marketplace this plugin runs from, read off CLAUDE_PLUGIN_ROOT; None when
    the hook runs outside a plugin install, in which case nothing can be the plugin's source."""
    return _marketplace_name_of(os.environ.get("CLAUDE_PLUGIN_ROOT") or "")


@functools.lru_cache(maxsize=4)
def _marketplace_name_of(root):
    """`own_marketplace_name` for one CLAUDE_PLUGIN_ROOT value. Cached by the value: it is asked
    for every ancestor of every path token a command names, and resolving it is a filesystem walk
    whose answer cannot change while the value does not."""
    if not root:
        return None
    try:
        return Path(root).resolve().parents[1].name or None
    except (IndexError, OSError):
        return None


def _is_marketplace_root(d: Path) -> bool:
    """True when `d` is the source repo of THIS plugin: a marketplace.json naming our marketplace."""
    own = own_marketplace_name()
    if not own:
        return False
    try:
        marker = d / _MARKETPLACE_MARKER
        if not marker.is_file():
            return False
        return json.loads(marker.read_text(encoding="utf-8")).get("name") == own
    except (OSError, ValueError, AttributeError):
        return False


def marketplace_root(path, is_root=_is_marketplace_root):
    """The nearest ancestor (or the path itself) that is a marketplace repo, else None. PURE given
    `is_root`: the filesystem question is the seam, so the shape is testable in a tmp tree."""
    try:
        p = Path(path)
    except (TypeError, ValueError):
        return None
    for d in (p, *p.parents):
        if is_root(d):
            return d
    return None


def in_dream_room(cwd, is_root=_is_marketplace_root) -> bool:
    """True when the session's cwd is inside a marketplace repo or the memory store."""
    try:
        p = Path(cwd)
    except (TypeError, ValueError):
        return False
    if any(part == sig.MEMORY_DIRNAME for part in p.parts):
        return True
    return marketplace_root(p, is_root) is not None


def _resolve(token, cwd):
    """`token` as a path from `cwd`; None for a relative token when `cwd` is unknown (a `cd` this
    hook could not follow), which `marketplace_root` then reads as "not in a marketplace"."""
    t = token.strip("'\"")
    if t.startswith("~/"):
        return Path.home() / t[2:]
    p = Path(t)
    if p.is_absolute():
        return p
    return None if cwd is None else Path(cwd) / p


def _resolve_word(token, cwd, tool_name="Bash"):
    """`token`, a word of a shell statement, as a path from `cwd`, or None when it cannot be placed.

    `_resolve` reads a path the way a native program does, which is right for a Write path and a
    script body but not for the shell's own words: on Windows Git Bash reads `/c/repo` as drive C
    and `/tmp/x` through its mount table, where pathlib joined both onto the cwd. `resolve_path`
    gives Git Bash's reading, and None for a mount it cannot place.
    """
    t = token.strip("'\"")
    if t.startswith("~/"):
        return Path.home() / t[2:]
    found = resolve_path(t, cwd, tool_name)
    return None if found is None else Path(found)


def notice_path(path, cwd, is_root=_is_marketplace_root):
    """The nudge text when a write to `path` from a session at `cwd` is a detour, else None."""
    if not path or not cwd or in_dream_room(cwd, is_root):
        return None
    root = marketplace_root(_resolve(str(path), cwd), is_root)
    if root is None:
        return None
    return _NOTICE % {"root": root, "cwd": cwd}


def _heredoc_bodies(command: str) -> str:
    kept = set(strip_heredoc_bodies(command).split("\n"))
    return "\n".join(line for line in command.split("\n") if line not in kept)


def notice_bash(command, cwd, is_root=_is_marketplace_root, tool_name="Bash"):
    """The nudge text when a shell WRITE names a path inside a marketplace repo, else None.

    Statements are judged with heredoc bodies stripped, so prose naming the tool is not a write to
    it; a body is judged on its own only when it contains a write call - the Python-heredoc edit
    that is the commonest inline fix - and names such a path.
    """
    if not command or not isinstance(command, str) or not cwd or in_dream_room(cwd, is_root):
        return None
    # A `cd` earlier in the same command moves every later statement: `cd <mkt> && git commit`
    # names no path in the statement that writes, so the effective cwd is what gets judged. A cd
    # whose destination cannot be read leaves `here` unknown, and a relative path after it is then
    # not attributed anywhere. The hook runs as the user whose shell runs the command, so `~` is
    # that user's home.
    here = cwd
    for _at, seg in iter_segments(strip_heredoc_bodies(command), tool_name):
        changed, here = directory_change(seg, here, tool_name, expand_home=True)
        if changed:
            continue
        root = None
        for target in _redirect_targets(seg, tool_name):
            root = root or marketplace_root(_resolve_word(target, here, tool_name), is_root)
        if root is None and _WRITE_VERB.search(seg):
            root = _first_marketplace_path(seg, here, is_root, shell_tool=tool_name or "Bash")
            if root is None and _GIT_VERB.search(seg):
                root = marketplace_root(here, is_root)
        if root is not None:
            return _NOTICE % {"root": root, "cwd": cwd}
    body = _heredoc_bodies(command)
    if body and _BODY_WRITE.search(body):
        root = _first_marketplace_path(body, cwd, is_root)
        if root is not None:
            return _NOTICE % {"root": root, "cwd": cwd}
    return None


def _redirect_targets(seg, tool_name="Bash"):
    """The targets of the redirections in one statement, with quoted regions ignored.

    A `>` inside quotes is data - a comparison in `python3 -c "... if n > 126"`, an awk program -
    and measured 56 firings before this. The mask is length-preserving, so a match found on the
    masked text is read off the RAW text at the same offsets; the target itself may be quoted
    (`> "plugins/x.py"`), which the mask hides, so the raw slice is what gets resolved.
    """
    masked = mask_data_regions(seg, tool_name=tool_name)
    out = []
    for m in _REDIRECT_TARGET.finditer(masked):
        raw = seg[m.start(1):m.end(1)].strip("'\"")
        if raw and not raw.startswith("$"):
            out.append(raw)
    return out


def _first_marketplace_path(text, cwd, is_root, *, shell_tool=None):
    """The marketplace root of the first path in `text` that lies inside one, else None.

    `shell_tool` names the shell whose statement `text` is, so its words get that shell's reading
    (`_resolve_word`); None is a script body, whose paths a native interpreter opens (`_resolve`).
    """
    for m in _PATH_TOKEN.finditer(text):
        token = m.group(1)
        path = _resolve(token, cwd) if shell_tool is None else _resolve_word(token, cwd, shell_tool)
        root = marketplace_root(path, is_root)
        if root is not None:
            return root
    return None


def _flag(session, suffix):
    return sig.session_state_path(session, suffix)


def _touch(path):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("1\n", encoding="utf-8")
    except OSError:
        pass


def decide(event):
    """The nudge text for this event, or None. Handles the dream flag as a side effect."""
    session = str(event.get("session_id") or "")
    tool = event.get("tool_name")
    inp = event.get("tool_input") or {}
    if tool == "Skill":
        if session and _DREAM_SKILL.search(str(inp.get("skill") or "")):
            _touch(_flag(session, ".dream-session"))
        return None
    if session and (_flag(session, ".dream-session").exists()
                    or _flag(session, ".tooling-detour-said").exists()):
        return None
    cwd = event.get("cwd") or ""
    if tool in _EDIT_TOOLS:
        # NotebookEdit names its target `notebook_path`; every other tool in _EDIT_TOOLS uses
        # `file_path`. Without the fallback a notebook edit inside the marketplace was silently
        # never noticed - the field this rule reads simply did not exist on that event.
        text = notice_path(inp.get("file_path") or inp.get("notebook_path"), cwd)
    elif is_shell_tool(tool):
        text = notice_bash(inp.get("command"), cwd, tool_name=tool)
    else:
        return None
    if text and session:
        _touch(_flag(session, ".tooling-detour-said"))
    return text


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception:  # noqa: BLE001 - no/invalid stdin: do nothing
        return 0
    if not isinstance(event, dict):
        return 0
    message = decide(event)
    if message:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": message,
        }}) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - a broken hook must never wedge a turn
        sys.exit(0)
