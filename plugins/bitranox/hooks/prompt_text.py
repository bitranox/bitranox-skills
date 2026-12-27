"""The part of a prompt a keyword or trigger matcher may score.

A keyword matcher sees one flat string, so it cannot tell prose from a path, an id or an XML
envelope - and a path on this machine carries project names, tool names and the word `claude`,
which are exactly the topical terms a trigger map is built from. Measured 2026-09-22 on
`skill-router.py`: a 409-character `<task-notification>` turn reached the 2-keyword threshold for
ELEVEN skills, `claude`, `code` and `bitranox` all coming from its output-file path. The nudge is
false by construction, and because a skill nudges at most once per session, every such match
silenced a skill for the prompt where it would have been right.

Two answers, and a caller needs both: `typed_by_a_person` rejects a whole machine-generated turn,
`prose` removes what is not prose from the rest, and `scorable_prose` composes them. Whitespace is
collapsed, because every consumer is a keyword scan that cannot see it.

Pure standard library; shared by `skill-router.py` and `recall-memory.py`, which take the same
input and therefore had the same defect.
"""

import re
import sys
from pathlib import Path

_HOOKS_DIR = Path(__file__).resolve().parent
if str(_HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOKS_DIR))

from lazy_load import lazy_re
import transcript_turns  # noqa: E402

# Tag markup, not the prose between tags: `<system-reminder priority="high">` carries `system`,
# `reminder`, `priority` and `high`, none of which the person said. Only a TAG-SHAPED span counts:
# a name (or `!`/`?`) right after the `<`, so a comparison ("free < 3 GB ... is > 90%", "x < y and
# y > z") keeps the words between its `<` and a later `>`. An opening tag must also not be glued
# to a word, which keeps the type in `Vec<String>`; a closing tag may be (`failed</x>`). Bounded so
# an unclosed `<` cannot swallow the rest of the line.
_TAG = lazy_re(r"</[A-Za-z][^<>]{0,400}>|(?<!\w)<[A-Za-z!?][^<>]{0,400}>")

_WINDOWS_DRIVE = lazy_re(r"^[A-Za-z]:[\\/]")
_FILENAME_TAIL = lazy_re(r"/[^/]*\.[A-Za-z0-9]{1,8}$")
# The `:12`, `:12:5` or `:84-85` a traceback, linter or `grep -n` appends to a file name, or the
# `#L12` / `#L12-L20` a GitHub URL uses for the same thing. None of it is part of the name, and
# left on it hid the file from the one-separator test and stuck to the file type.
# The colon form is cut by `_strip_line_suffix`, not by an end-anchored `(?::\d+(?:-\d+)?)+$`
# search: such a search retries from every colon of a run like `:0:0:0...x` and walks to its end
# each time, quadratic in the run.
_LINE_PART = lazy_re(r"\d+(?:-\d+)?")
_GITHUB_LINES = lazy_re(r"#L\d+(?:-L\d+)?$")

# Opaque identifiers: a uuid, a long hex run (a sha or an id fragment), a Claude tool-use id. The
# bar is 16 hex characters because the SHORT hex codes are real trigger keywords - `0xc1900200`
# and `0x7b` are what a user in trouble types verbatim, and dropping them would silence exactly
# the skill they need.
_OPAQUE_ID = lazy_re(
    r"^(?:"
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"|[0-9a-fA-F]{16,}"
    r"|toolu[A-Za-z0-9_-]*"
    r")$")

# A dashed path slug (`-media-srv-main-softdev-projects-public`, a ~/.claude/projects key). Real
# hyphenated terms top out around three hyphens (`non-constant-time`), which is the same bar
# gather_scan._is_junk_token uses, so the two siblings agree on what an identifier looks like.
_SLUG_HYPHENS = 4

_EDGE_PUNCTUATION = "\"'`,;:.!?()[]{}<>"


def typed_by_a_person(prompt):
    """False for a whole turn the person did not type: a task notification, a slash-command echo
    or its output, a teammate message, an interruption notice, a shell escape.
    `transcript_turns.looks_typed` owns the shapes, so one added for the Stop gate is never
    missing here."""
    return transcript_turns.looks_typed(prompt)


def _strip_line_suffix(core):
    """`core` without a trailing `:12`, `:12:5`, `:84-85` or `#L12-L20` line suffix.

    `core` is one whitespace-free token. The colon form cuts every trailing `:`-separated part
    that is a line number or range, so the cut starts at the earliest colon all later parts
    agree with - the same span an end-anchored search for it takes, in one pass from the end.
    """
    github = _GITHUB_LINES.search(core)
    if github:
        return core[:github.start()]
    parts = core.split(":")
    keep = len(parts)
    while keep > 1 and _LINE_PART.fullmatch(parts[keep - 1]):
        keep -= 1
    return core if keep == len(parts) else ":".join(parts[:keep])


def _looks_like_a_path(token):
    """True for a filesystem path. One separator is not enough on its own - `and/or`, `yes/no` and
    `24/7` are prose - so a single-separator token counts only when a segment names a file."""
    core = _strip_line_suffix(token.strip(_EDGE_PUNCTUATION))
    if not core:
        return False
    if core.startswith(("/", "~/", "./", "../")) or _WINDOWS_DRIVE.match(core):
        return True
    separators = core.count("/") + core.count("\\")
    if separators == 0:
        return False
    if separators >= 2:
        return True
    return bool(_FILENAME_TAIL.search(core.replace("\\", "/")))


def _is_not_prose(token):
    core = token.strip(_EDGE_PUNCTUATION)
    return bool(_OPAQUE_ID.match(core)) or core.count("-") >= _SLUG_HYPHENS


def _file_type(token):
    """A path's extension, which is all of it that is prose - or "" when it has none.

    Measured over 3,483 typed prompts from the transcript corpus: dropping a path whole cost one
    genuine match (a request about `src/<pkg>/defaultconfig.toml` stopped reaching
    `files-edit-toml`), and keeping the BASENAME recovered it but admitted two false firings, from
    a git branch name and a device node. Keeping only the extension recovered that match and
    admitted nothing - the directories carry project and tool names, the stem carries a branch or
    a scratch script, and the extension carries the file TYPE a request is usually about.
    """
    core = _strip_line_suffix(token.strip(_EDGE_PUNCTUATION))
    base = core.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1] if "." in base[1:] else ""


def prose(text):
    """`text` with tag markup, ids, hashes and dashed slugs removed, and each path reduced to its
    file type."""
    out = []
    for token in _TAG.sub(" ", text or "").split():
        if _looks_like_a_path(token):
            kind = _file_type(token)
            if kind and not _is_not_prose(kind):
                out.append(kind)
            continue
        if not _is_not_prose(token):
            out.append(token)
    return " ".join(out)


def scorable_prose(prompt):
    """What a keyword matcher may score in `prompt`: its prose, or "" for a machine turn."""
    return prose(prompt) if typed_by_a_person(prompt) else ""


# A prompt that asks to resume THIS project's own handover or backlog. On such a prompt recall's
# cross-project block was read as the handover skill reading OTHER projects' handovers, so recall
# stays silent there. The match is the WHOLE prompt, never a substring: "write a handover function
# for the API" and "continue the refactor" carry the same words with a subject of their own, and
# those must still recall. A leading list bullet, one label ending in a colon and a politeness word
# open the sentence without changing it, so each is stripped first, as subagent-probe-capability-
# gate does for its declarations.
_LEAD_IN = lazy_re(
    r"^\s*(?:[-*+\u2022]\s+|\d+[.)]\s+)?(?:[A-Za-z][A-Za-z ]*:\s+)?(?:(?:please|kindly)\b,?\s*)?",
    re.IGNORECASE)
# The "show open" tail, the dropped or swapped letters (wht, whast) and the German forms are the
# whole-prompt misses a Jev shadow question measured; anything longer is left to recall. That
# question was then dropped: judged blind on its disagreements with this pattern it was wrong
# more often, swaying with the reply before the prompt. Re-propose a model here only with new
# evidence, not to catch a paraphrase - add the paraphrase below instead.
_SHOW_OPEN = r"show (?:the )?open(?: points| items)?"
_OWN_BACKLOG = lazy_re(
    r"read (?:the )?handover(?:\.md)?(?:,? (?:and|then) continue)?"
    r"|(?:ok,? )?continue"
    r"|wh(?:at|t|ast)(?:'?s| is)? next(?:[,.]? " + _SHOW_OPEN + r")?"
    r"|what(?:'?s| is) (?:still |else |now )?open(?: now)?"
    r"|what else is open"
    r"|" + _SHOW_OPEN +
    r"|mach weiter(?:,? wo (?:(?:du|wir) )?aufgeh(?:\u00f6|oe)rt(?: hast| haben)?)?"
    r"|was ist (?:noch )?offen",
    re.IGNORECASE)
# `what's` typed in a word processor or on a phone arrives with U+2019, which the bare form misses.
_APOSTROPHES = {ord(c): "'" for c in (chr(0x2019), chr(0x02BC), chr(0xFF07))}


def asks_for_own_backlog(prompt):
    """True when the whole typed prompt asks to read this project's handover or backlog and go on:
    "read handover and continue", "continue", "what's next", "what is still open"."""
    if not typed_by_a_person(prompt):
        return False
    text = " ".join((prompt or "").translate(_APOSTROPHES).split())
    text = _LEAD_IN.sub("", text, count=1).rstrip(" .!?")
    return bool(text) and _OWN_BACKLOG.fullmatch(text) is not None


# A task notification stores one child element per line - <task-id>, <tool-use-id>, <output-file>,
# <status>, <summary>. Only the last two say anything: the ids are opaque and the path is what
# made the envelope match eleven skills, so neither is read.
_NOTIFICATION_TAG = "<task-notification"
_NOTIFICATION_FIELDS = (("task_status", "status"), ("task_summary", "summary"))


def _element(text, name):
    """The text of the first `<name>...</name>` element, whitespace collapsed, else ""."""
    match = re.search(r"<%s>(.*?)</%s>" % (name, name), text, re.DOTALL)
    return " ".join(match.group(1).split()) if match else ""


def notification_fields(prompt):
    """A `<task-notification>` turn as the named fields worth judging, else {}.

    The envelope is not a prompt, so it must not be sent as one - but a background task that has
    just FAILED can genuinely need a skill, which is why the turn is still worth a classifier
    question. Its output file is deliberately NOT read: the path comes from the turn's own text,
    so reading it would let a forged envelope name any file on the machine and send it to the API.
    """
    text = prompt or ""
    if not text.lstrip().startswith(_NOTIFICATION_TAG):
        return {}
    fields = {name: _element(text, element) for name, element in _NOTIFICATION_FIELDS}
    return {k: v for k, v in fields.items() if v} if any(fields.values()) else {}


# The envelope has no element saying what kind of task it reports: an agent, a monitor and a
# background command all carry the same <status>. Only the summary's opening words tell a
# background command apart, so a reworded summary reads as "not one" - the safe side, since that
# notification is then handled exactly as every other kind is.
_BACKGROUND_COMMAND = "Background command "


def failed_background_command(prompt):
    """True for the notification of a background command that FAILED (non-zero exit), else False.

    It is the one notification kind a skill measurably fits: over 964 shadowed notifications Jev
    picked a skill on 67 of 70 failed commands and on almost nothing else."""
    fields = notification_fields(prompt)
    return (fields.get("task_status") == "failed"
            and fields.get("task_summary", "").startswith(_BACKGROUND_COMMAND))
