"""Which file names count as a context checkpoint (a handover).

Two hooks must answer this question identically. `context-watcher.py` decides whether the tool call
behind a PostToolUse wrote the checkpoint, so that write answers the save request instead of
earning a second one; `compact-resume.py` decides which files it may hand back after the
compaction. If the two disagreed, a write the watcher counted as the checkpoint would never be
handed back, or a file the resume hands back would draw a fresh request first. One module owns the
rule so they cannot drift apart.

The name to WRITE is `handover-<session name>.md` (`handover_name`; the session's name comes from
session_handover.py). Decision (user, 2026-12-26): several sessions work in one directory, and with
one fixed `handover.md` each overwrote the others' file. A session without a name of its own gets
the start of its id, never `handover.md`: unnamed sessions would meet there again. The name is cut
down to letters, digits, `-` and `_`, so no session name can leave the directory, or end in
`.prev` and pass for a backup.

The names READ as a checkpoint: `handover-<anything>.md`, the fixed `handover.md`, and
`<anything>-handover.md`, which sessions were measured to improvise (a worktree outside any repo,
`wt-feature-handover.md`). An open part must not be empty, so `-handover.md` and `handover-.md` do
not count. A name ending in `.prev.md` is the backup of an earlier checkpoint and never counts.
Matching is exact and case-sensitive. Whether an improvised name must also carry the checkpoint heading is the
resume's own concern, not part of this rule.

Pure standard library, ASCII only; imported by name from the hooks directory, which run-python.sh
puts first on sys.path for every hook it launches.
"""


from lazy_load import lazy_re

__all__ = ["CHECKPOINT_NAME", "IMPROVISED_PREFIX", "IMPROVISED_SUFFIX", "backup_name",
           "handover_name", "is_checkpoint_name", "session_part"]

#: The fixed name with no session in it: read as a checkpoint, written only when nothing is known
#: about the session.
CHECKPOINT_NAME = "handover.md"
#: An improvised name ending in this, with something in front of it.
IMPROVISED_SUFFIX = "-handover.md"
#: A name starting with this and ending in `.md`, with the session (or a topic) between the two.
IMPROVISED_PREFIX = "handover-"
_MD = ".md"
_BACKUP = ".prev.md"
_UNSAFE = lazy_re(r"[^A-Za-z0-9_]+")
_MAX_PART = 60          # a file name holds 255 bytes on every platform; a title can be far longer
_ID_CHARS = 8


def session_part(text: object) -> str:
    """`text` as the session part of a file name, or "" when nothing usable is left. PURE.

    Examples:
        >>> session_part("My Session"), session_part("../x.prev"), session_part(None)
        ('My-Session', 'x-prev', '')
    """
    if not isinstance(text, str):
        return ""
    return _UNSAFE.sub("-", text).strip("-")[:_MAX_PART].strip("-")


def handover_name(name: object, session_id: str, *, with_id: bool = False) -> str:
    """The checkpoint file of the session called `name`, or named by its id without one. PURE.

    Args:
        name: The session's name; anything unusable counts as no name.
        session_id: The session's id; its first 8 characters stand in for a missing name.
        with_id: Add the id to the name too, for a session whose name another live one shares.

    Returns:
        A bare file name.

    Examples:
        >>> handover_name("alpha", "0a1b2c3d-11"), handover_name("", "0a1b2c3d-11")
        ('handover-alpha.md', 'handover-0a1b2c3d.md')
        >>> handover_name("alpha", "0a1b2c3d-11", with_id=True), handover_name("", "")
        ('handover-alpha-0a1b2c3d.md', 'handover.md')
    """
    named, short_id = session_part(name), session_part(session_id[:_ID_CHARS])
    parts = [named, short_id] if with_id and named else [named or short_id]
    part = "-".join(p for p in parts if p)
    return f"{IMPROVISED_PREFIX}{part}{_MD}" if part else CHECKPOINT_NAME


def backup_name(name: str) -> str:
    """The backup beside checkpoint `name`: `handover-a.md` -> `handover-a.prev.md`. PURE."""
    return name.removesuffix(_MD) + _BACKUP


def is_checkpoint_name(name: str) -> bool:
    """True for `handover.md`, `handover-<session>.md` and `<anything>-handover.md`. PURE.

    Args:
        name: A bare file name, never a path: callers pass the last path component.

    Returns:
        Whether a file of that name can hold a checkpoint.

    Examples:
        >>> [is_checkpoint_name(n) for n in ("handover.md", "wt-x-handover.md", "handover-a.md")]
        [True, True, True]
        >>> [is_checkpoint_name(n) for n in ("-handover.md", "handover-.md", "handover.prev.md")]
        [False, False, False]
    """
    if name.endswith(_BACKUP):
        return False
    if name == CHECKPOINT_NAME:
        return True
    if name.endswith(IMPROVISED_SUFFIX) and len(name) > len(IMPROVISED_SUFFIX):
        return True
    return (name.startswith(IMPROVISED_PREFIX) and name.endswith(_MD)
            and len(name) > len(IMPROVISED_PREFIX) + len(_MD))
