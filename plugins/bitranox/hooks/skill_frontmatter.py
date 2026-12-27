"""The ONE reader of a SKILL.md front matter's `name:` and `description:` values.

The commit gate lints a description, the trigger-map builder turns it into router keywords, the
catalog builder prints it, the mirror audit matches twins by it, the listing-budget hook measures
it and the Jev router catalogue offers it. Each of them used to parse it with its own regex, so a
malformation one reader forgave the other read differently - the gate passed a description whose
following `# comment` line the builder shipped as keywords. Every one of them reads through here,
so they cannot disagree.

A value is the rest of its key's line plus any INDENTED continuation lines (a YAML plain scalar
may also begin on the next indented line), including empty lines that sit BETWEEN two of them, as
a block scalar's paragraph break does. A line at column 0 - the next key of any shape, a
comment - ends it, and a key with nothing after it reads as absent rather than capturing the next
line. A leading UTF-8 BOM is dropped, and undecodable bytes are replaced rather than raised.

The block is everything between the opening `---` and the next `---`, the split every reader
already used; `harness_checks` separately reports a delimiter glued to a value and a second block.
`split_frontmatter` hands back the body too, and `scalar_text` decodes a value's quotes or block
header, for a consumer that reads a third-party skill or command file rather than linting one.
Pure standard library; ASCII.
"""
import os
import re
from pathlib import Path

from lazy_load import lazy_re

__all__ = ["description", "field", "frontmatter_block", "name", "read_frontmatter", "read_text",
           "scalar_text", "split_frontmatter"]

_FIELD_RX: dict[str, re.Pattern[str]] = {}
# A YAML block-scalar header: `|` or `>`, an optional chomping sign and indentation digit in
# either order, then the end of the header.
_BLOCK_HEADER = lazy_re(r"^[|>](?:[1-9][+-]?|[+-][1-9]?)?(?:\s+|$)")
# A YAML comment on a PLAIN scalar: `#` at the start of a line, or preceded by whitespace - never
# a `#` glued to a word, which is ordinary text (`C#`, a hashtag). Comments do not exist inside a
# quoted or block-scalar value, so this is applied only when `_is_plain_scalar` says so.
_COMMENT_RX = lazy_re(r"(?:^|(?<=[ \t]))#.*")


def _field_rx(key: str) -> re.Pattern[str]:
    rx = _FIELD_RX.get(key)
    if rx is None:
        # Continuation lines are indented; empty lines between two of them belong to the value
        # too (a block scalar's paragraph break), but only when an indented line follows.
        rx = re.compile(r"^%s:[ \t]*(.*(?:(?:\n[ \t\r]*(?=\n))*\n[ \t]+.*)*)" % re.escape(key),
                        re.M)
        _FIELD_RX[key] = rx
    return rx


def split_frontmatter(text: str) -> tuple[str | None, str]:
    """(front-matter block, body) of a SKILL.md's contents. With no block the first is None and
    the body is the whole text; a block that never closes leaves an empty body."""
    text = text.lstrip("\ufeff")
    if not text.startswith("---"):
        return None, text
    parts = text.split("---", 2)
    return parts[1], parts[2] if len(parts) > 2 else ""


def frontmatter_block(text: str) -> str | None:
    """The front-matter text of a SKILL.md's contents, or None when it opens with none."""
    return split_frontmatter(text)[0]


def read_text(path: str | os.PathLike[str]) -> str | None:
    """The contents of the file at `path` decoded as every reader here decodes it, or None."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    return data.decode("utf-8-sig", errors="replace")


def read_frontmatter(path: str | os.PathLike[str]) -> str | None:
    """The front-matter text of the SKILL.md at `path`, or None (no block, or unreadable)."""
    text = read_text(path)
    return None if text is None else frontmatter_block(text)


def _is_plain_scalar(raw: str) -> bool:
    """True unless `raw` (the captured, still multi-line value) opens as a quoted or block-scalar
    YAML value - the only two forms where a `#` is literal text rather than a comment."""
    first = raw.split("\n", 1)[0]
    return first[:1] not in ("'", '"') and _BLOCK_HEADER.match(first) is None


def _drop_comment(line: str) -> str:
    """`line` with a YAML plain-scalar comment (see `_COMMENT_RX`) cut off; unchanged without
    one. A continuation line that is ONLY a comment (once its indentation is consumed by the same
    match) is left holding just that indentation, which `field`'s whitespace collapse then drops
    like any other blank line - so it never joins the value at all."""
    m = _COMMENT_RX.search(line)
    return line[:m.start()] if m else line


def field(block: str | None, key: str) -> str | None:
    """`key`'s value in a front-matter block, collapsed to one line; None when absent or empty.

    A plain (unquoted, non-block) value has any `# comment` cut off first - a trailing one on its
    own line, or a whole continuation line that is nothing but a comment - matching how YAML
    reads it. Inside a quoted or block-scalar value `#` is literal text and is left alone.
    """
    if block is None:
        return None
    match = _field_rx(key).search(block)
    if not match:
        return None
    raw = match.group(1)
    if _is_plain_scalar(raw):
        raw = "\n".join(_drop_comment(line) for line in raw.split("\n"))
    value = " ".join(raw.split())
    return value or None


def scalar_text(value: str | None) -> str | None:
    """The text a `field` value means as a YAML scalar: a block-scalar header (`>-`, `|`) dropped,
    one pair of enclosing quotes removed with their escapes undone. None stays None, and so does a
    value that is only a header.

    `field` itself keeps the value as written, because the commit gate rejects a quoted or
    block-scalar description by its first character; this is for a consumer that offers a
    third-party skill's text, where both forms are common.
    """
    if value is None:
        return None
    header = _BLOCK_HEADER.match(value)
    if header:
        return value[header.end():] or None
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'") or None
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1].replace('\\"', '"').replace("\\\\", "\\") or None
    return value


def description(path: str | os.PathLike[str]) -> str | None:
    """The `description:` of the SKILL.md at `path`, or None."""
    return field(read_frontmatter(path), "description")


def name(path: str | os.PathLike[str]) -> str | None:
    """The `name:` of the SKILL.md at `path`, or None."""
    return field(read_frontmatter(path), "name")
