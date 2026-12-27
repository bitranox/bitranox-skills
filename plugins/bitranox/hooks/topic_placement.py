#!/usr/bin/env python3
"""Where a topic-bound fact's pointer lines go: the pure rules, no file access.

A fact tagged with topics is read only where its topics are: its pointer is rendered at every
level that has one of its topics and no ancestor that has one. A level HAS a topic when its
descriptor declares it (the `TOPICS:` line) or when it has two or more child levels and every
one of them has it, in which case one line at the parent replaces a copy per child. Nothing
here opens a file; memory_engine reads the tree and asks.

Decisions:
    - The tree top's topics are only the ones its descriptor declares; a topic every child has
      does not roll up into it. Why: the top's block is read by every session of the tree, so
      what it holds is the user's choice and never a computed consequence of what sits below.
      Evidence: argued (the design's safeguard that a change to the top's topics is proposed,
      never applied). Reopen if: a tree keeps one topic at every child of the top and the
      per-child copies are measured to cost more than one line at the top would.
      Pinned by: tests/test_topic_placement.py::test_a_topic_every_child_has_does_not_roll_up_into_the_top
    - A level with ONE child level takes nothing from it. Why: rolling up exists to replace
      several copies by one line, and with one child there is one copy either way, while the
      parent's own sessions would start reading a rule nobody placed there. Evidence: the
      design's example (/a/python and /b/python keep their lines, /a and /b get none).
      Reopen if: never for cost; only if a single-child container should read its child's rules.
      Pinned by: tests/test_topic_placement.py::test_a_single_child_does_not_roll_up
    - A fact whose topics no level has is placed at the top. Why: a rule nobody reads is lost,
      and a rule read too widely only costs bytes. Reopen if: never - it is the safeguard.
      Pinned by: tests/test_topic_placement.py::test_a_fact_whose_topic_no_level_has_falls_back_to_the_top
    - A bare string is refused where a topic list or a level is expected (InvalidTopic for a
      topic list, TypeError for a level). Why: a str is itself an iterable of str, so "python"
      would silently become the topics p, y, t, h, o, n and the level "ab" the path a/b; the
      caller's mistake would surface as a wrong placement far from its cause. A topic list is
      refused with InvalidTopic so a caller handles every bad topic input through one exception;
      a level is no topic, so it gets TypeError. Reopen if: never - the silent split is the bug.
      Pinned by: tests/test_topic_placement.py::test_normalise_refuses_a_bare_string_for_a_topic_list
      and tests/test_topic_placement.py::test_a_level_map_refuses_a_string_level_key
    - placements() (and placed_at(), which calls it) normalises its topics before matching them:
      a tag is stripped and deduplicated, and a tag the grammar refuses raises InvalidTopic. Why:
      the levels' topics are normalised when the map is built, so an unnormalised " python "
      would match no level and the fact would fall back to the top without a word, and an
      invalid tag would place nothing it names. Evidence: argued (one grammar for every topic the
      map compares). Reopen if: a caller needs to place by raw, unvalidated tags.
      Pinned by: tests/test_topic_placement.py::test_placements_normalises_and_refuses_as_the_decisions_block_records
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

from lazy_load import lazy_module, lazy_re

if TYPE_CHECKING:
    import hashlib
else:
    hashlib = lazy_module("hashlib")

__all__ = [
    "MAX_TOPICS",
    "TOP",
    "InvalidTopic",
    "Level",
    "LevelMap",
    "descriptor_digest",
    "descriptor_topics",
    "format_topics",
    "normalise_topics",
    "parse_topics",
    "with_descriptor_topics",
]

Level = tuple[str, ...]
"""A level as its path parts below the tree top; the top itself is the empty tuple."""

TOP: Level = ()
MAX_TOPICS = 12
"""Most topics one fact or one descriptor may carry: a bound on a field, so one item cannot make
a pointer line or a descriptor arbitrarily long."""

_TOPIC_RX = lazy_re(r"(?=[a-z0-9-]{1,32}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")
# A CR ends a line here as LF does: the store is read in text mode, which turns "\r" and "\r\n"
# into "\n", so a CR an inline --scope carries is a line break once written. Ending the match at
# LF only made such a line invisible, and the TOPICS gate then let a second line through.
_TOPICS_LINE_RX = lazy_re(r"(?m)(?:^|(?<=\r))TOPICS:[ \t]*([^\r\n]*)(?=\r|$)")
_LINE_END_RX = lazy_re(r"\r\n|\r|\n")
_LINE_END_SPLIT_RX = lazy_re(r"(\r\n|\r|\n)")


class InvalidTopic(ValueError):
    """A topic that is not a plain tag, or more topics than one item may carry."""


def normalise_topics(raw: Iterable[object]) -> tuple[str, ...]:
    """`raw` as a sorted tuple without repeats. Raises InvalidTopic for a tag that is not lower
    case letters, digits and dashes (at most 32 characters, starting and ending with a letter or
    digit, never two dashes in a row), for an element that is not a str at all, for more than
    MAX_TOPICS tags, and for a bare string given where the list belongs. Typed for any element
    because it checks each one itself: a caller holding parsed data (a JSON list, a frontmatter
    value) hands it over as it is, with no cast that claims what is not yet checked."""
    if isinstance(raw, str):
        raise InvalidTopic("a topic list must be a list of tags, not the string %r" % (raw,))
    seen: set[str] = set()
    for item in raw:
        tag = item.strip() if isinstance(item, str) else item
        if not isinstance(tag, str) or not _TOPIC_RX.fullmatch(tag):
            raise InvalidTopic("invalid topic %r - use lower case letters, digits and single dashes "
                               "between them, at most 32 characters" % (item,))
        seen.add(tag)
        if len(seen) > MAX_TOPICS:
            raise InvalidTopic("more than %d topics" % MAX_TOPICS)
    return tuple(sorted(seen))


def parse_topics(value: str) -> tuple[str, ...]:
    """The topics in a stored value: `[a, b]`, `a, b` or an empty list `[]`."""
    inner = value.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    return normalise_topics(part for part in inner.split(",") if part.strip())


def format_topics(topics: Iterable[str]) -> str:
    """The stored form of a topic list: `[a, b]`, and `[]` for none."""
    return "[%s]" % ", ".join(normalise_topics(topics))


def descriptor_topics(scope: str) -> tuple[str, ...] | None:
    """The topics a level's descriptor declares on its `TOPICS:` line; None when it has no such
    line (the level was never tagged), an empty tuple when the line is there and empty. A CR ends
    a line as LF does. Raises InvalidTopic when the line is there but does not parse: a tag the
    grammar refuses, or more than MAX_TOPICS tags."""
    m = _TOPICS_LINE_RX.search(scope or "")
    return None if m is None else parse_topics(m.group(1))


def with_descriptor_topics(scope: str, topics: Iterable[str]) -> str:
    """`scope` with its `TOPICS:` line set. A descriptor without the line gains it after the
    `STACK:` line, or at the end when it has none; every other line is kept as it is. A CR ends a
    line as LF does, and the added line ends as the `STACK:` line does (at the end, it is joined with
    the descriptor's first line end), so a CRLF or CR-only descriptor keeps one kind of line end."""
    line = "TOPICS: %s" % ", ".join(normalise_topics(topics))
    text = (scope or "").strip("\r\n")
    if _TOPICS_LINE_RX.search(text):
        return _TOPICS_LINE_RX.sub(lambda _m: line, text, count=1)
    if not text:
        return line
    parts = _LINE_END_SPLIT_RX.split(text)          # row, end, row, end, ..., row
    nl = parts[1] if len(parts) > 1 else "\n"
    rows = parts[0::2]
    for i, row in enumerate(rows):
        if row.startswith("STACK:") and i + 1 < len(rows):
            return "".join(parts[:2 * i + 2]) + line + parts[2 * i + 1] + "".join(parts[2 * i + 2:])
    return text + nl + line


def descriptor_digest(scope: str) -> str:
    """A digest of what a descriptor SAYS, its `TOPICS:` line left out and blank lines and line
    ends ignored: equal digests mean the text the topics were chosen from has not changed."""
    rows = [row.strip() for row in _LINE_END_RX.split(_TOPICS_LINE_RX.sub("", scope or ""))]
    return hashlib.sha256("\n".join(row for row in rows if row).encode("utf-8")).hexdigest()


def _as_level(level: Level) -> Level:
    """`level` as a tuple of path parts. Raises TypeError for a bare string, which tuple() would
    split into one part per character."""
    if isinstance(level, str):
        raise TypeError("a level must be a tuple of path parts, not the string %r" % (level,))
    return tuple(level)


class LevelMap:
    """The levels of one tree and the topics each one has. Holds one small record per level."""

    def __init__(self, declared: Mapping[Level, Iterable[str]]) -> None:
        self._declared = {_as_level(level): frozenset(normalise_topics(topics))
                          for level, topics in declared.items()}
        self._declared.setdefault(TOP, frozenset())
        self._children: dict[Level, list[Level]] = {level: [] for level in self._declared}
        for level in self._declared:
            parent = self.parent(level)
            if parent is not None:
                self._children[parent].append(level)
        self._effective: dict[Level, frozenset[str]] = {}
        for level in sorted(self._declared, key=len, reverse=True):   # children before parents
            self._effective[level] = self._declared[level] | self._rolled_up(level)

    def parent(self, level: Level) -> Level | None:
        """The nearest level above `level` that is in the map; None for the top."""
        for cut in range(len(level) - 1, -1, -1):
            if level[:cut] in self._declared:
                return level[:cut]
        return None

    def _rolled_up(self, level: Level) -> frozenset[str]:
        children = self._children[level]
        if level == TOP or len(children) < 2:
            return frozenset()
        first, *rest = (self._effective[child] for child in children)
        return first.intersection(*rest)

    def levels(self) -> list[Level]:
        """Every level, the top first, then by path."""
        return sorted(self._declared, key=lambda level: (len(level), level))

    def topics(self, level: Level) -> frozenset[str]:
        """The topics `level` has: declared there, or had by every one of its two or more
        child levels."""
        return self._effective[_as_level(level)]

    def placements(self, topics: Iterable[str]) -> tuple[Level, ...]:
        """The levels a fact with `topics` gets a pointer line at: each level that has one of the
        topics while no level above it does. `(TOP,)` when no level has any of them. The topics
        are normalised first, so an invalid tag raises InvalidTopic."""
        wanted = frozenset(normalise_topics(topics))
        hit = {level for level in self._declared if self._effective[level] & wanted}
        out = [level for level in hit if not self._has_ancestor_in(level, hit)]
        return tuple(sorted(out, key=lambda level: (len(level), level))) or (TOP,)

    def placed_at(self, level: Level, topics: Iterable[str]) -> bool:
        """True when a fact with `topics` gets a pointer line at `level`."""
        return _as_level(level) in self.placements(topics)

    def _has_ancestor_in(self, level: Level, hit: set[Level]) -> bool:
        parent = self.parent(level)
        while parent is not None:
            if parent in hit:
                return True
            parent = self.parent(parent)
        return False
