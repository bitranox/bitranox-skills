#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell) guard: `sed '1,/re/d'` deletes one block more than you meant.

sed's `1,/re/` range starts hunting for the END pattern at line 2. So on a file whose line 1 is the
opening delimiter, the range already closes on the CLOSING delimiter - the frame is gone in ONE
pass, and a second chained sed then runs from the new line 1 to EOF and takes the payload with it.

Measured 2026-08-02: two curated memory bodies stripped this way lost their whole content (33 -> 15
and 28 -> 13 lines). Both still parsed and still rendered as valid entries, so the loss was
invisible until the line counts were compared against the originals. That silence is why this is
worth a hook rather than another line of prose.

A command that only PRINTS the result stays a NUDGE (`additionalContext`, exit 0): `1,/re/d` has
legitimate uses and a printed result can be read. A command that also WRITES a file - `sed -i`, or
an output redirect anywhere in the command, chained seds included - is REFUSED with exit 2, because
the truncated text lands where a later step consumes it: 2026-11-06 the nudge arrived, the command
ran anyway, and a memory fact body was truncated and applied before a manual cat caught it.

Only the DELETE form is flagged. `1,/re/p` shows you what it selected, so an off-by-one is visible
rather than silent. An exact `1,5d` has no regex end and cannot overshoot.

The scan runs with heredoc bodies AND data-sink statements stripped: both are DATA, and a guard that
reads them fires on the prose documenting the very footgun it guards.
"""

import json
import re
import sys

from hook_event import parse_pre_tool_use
from lazy_load import lazy_re
from shell_text import commands_only, is_shell_tool, refuse, strip_data_sink_statements, strip_heredoc_bodies

# `sed`/`gsed` at a command position, then a 1,/regex/ range ending in `d`. The end pattern is
# matched non-greedily up to an unescaped `/`, so `1,/^---$/d` and `1,/^BEGIN$/d` both hit while
# `1,5d` (no regex) and `2,/re/d` (not anchored at line 1) do not.
#
# The command position is a NEGATIVE LOOKBEHIND, not a list of the characters that may precede
# `sed`, and that is the whole point. This started as `(?:^|[;&|]|\s)`, which missed a quote, so
# `ssh host 'sed ...'` was invisible; adding quotes then still missed a path separator, so
# `/usr/bin/sed ...` was invisible too. An ENUMERATED boundary is wrong every time it omits a
# character, it omits them silently, and each omission looks like a whole class of command the
# guard cannot see. Asking instead what a command may NOT follow - a word character or a hyphen,
# so `mysed`, `parsed` and `--use-sed` are excluded - makes the omission unrepresentable.
#
# This is the anchor block-pgrep-self-match already uses, so the two now fail the same way or not
# at all. Widening a command anchor can only ever ADD a firing, never remove one, which is the
# tolerable direction for a nudge; it is NOT the exec-carrier recursion that was declined, because
# nothing here re-interprets the quoted text or changes what any other guard sees.
_TRAP = lazy_re(
    r"""(?<![\w-])g?sed\b(?P<flags>(?:\s+-[^\s]+)*)\s*['"]?\s*1\s*,\s*/(?P<end>(?:\\.|[^/\\])+)/\s*d""",
    re.M,
)

# An output redirect on the masked command: `>` or `>>` at a word start, not `2>`, `&>`-free `>&2`,
# and not to /dev/null, where nothing is written that a later step could consume.
_WRITES = lazy_re(r"(?<![\w&<>])>>?\s*(?!&|/dev/null\b)[^\s<>&|]")


def _writes_a_file(text, match, tool_name):
    """True when the trap's sed edits in place or the command redirects output to a file."""
    if re.search(r"(?:^|\s)-(?:i\S*|-in-place\S*)", match.group("flags")):
        return True
    return bool(_WRITES.search(commands_only(text, tool_name or "Bash")))


def notice(command, tool_name=None):
    """The warning text when this command uses the trap range, else None.

    `tool_name` decides how the sink strip splits the command into argv - the Bash tool is POSIX
    even on Windows, the PowerShell tool's backslash is a path separator. Passing it is not
    optional in `main`; the default exists only for the direct callers in the tests.
    """
    if not command or not isinstance(command, str):
        return None
    try:
        # Heredoc bodies, then whole statements whose program does not execute its argument.
        #
        # NOT blank_unexpanded_text and NOT mask_data_regions: a real sed range is itself written
        # single-quoted (`sed -i '1,/^---$/d'`), so blanking single quotes deletes exactly what
        # this nudge looks for - measured, it took four tests down. The question was never whether
        # the text is quoted but WHICH PROGRAM the quote belongs to, and that is what
        # strip_data_sink_statements answers: echo prints its argument, ssh runs it.
        text = strip_data_sink_statements(strip_heredoc_bodies(command), tool_name)
    except Exception:  # noqa: BLE001 - a nudge must never wedge a turn
        return None
    match = _TRAP.search(text)
    if not match:
        return None
    return (
        "`sed '1,/%s/d'` deletes ONE BLOCK MORE than you mean: sed's `1,/re/` range starts hunting "
        "for the end pattern at LINE 2, so when line 1 is the opening delimiter the range closes on "
        "the CLOSING one and the frame is already gone in a single pass. Chaining a second sed then "
        "runs to EOF and takes the payload with it - measured as two memory bodies truncated 33->15 "
        "and 28->13 lines, both still parsing so the loss was invisible. To unwrap a YAML frame use "
        "Python: `raw.split(\"\\n---\\n\", 1)[1]`. If you really want the shell form, verify the "
        "output size against the input before using it."
        % match.group("end")
    )


def refused(command, tool_name=None):
    """True when `notice` fires AND the same command writes the result to a file."""
    try:
        text = strip_data_sink_statements(strip_heredoc_bodies(command), tool_name)
    except Exception:  # noqa: BLE001 - a guard must never wedge a turn
        return False
    match = _TRAP.search(text)
    return bool(match) and _writes_a_file(text, match, tool_name)


def main(raw: str | None = None) -> int:
    """Read the hook event, emit additionalContext when the shape matches. Always exits 0."""
    try:
        payload = parse_pre_tool_use(json.loads(raw if raw is not None else sys.stdin.read() or "{}"))
    except (ValueError, TypeError):
        return 0
    if payload is None or not is_shell_tool(payload.get("tool_name")):
        return 0
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    try:
        text = notice(command, payload.get("tool_name"))
    except Exception:  # noqa: BLE001
        return 0
    if not text:
        return 0
    if refused(command, payload.get("tool_name")):
        return refuse("REFUSED: this command also writes the result to a file, so the truncation "
                      "would land where a later step reads it. An exact numeric range (`1,5d`) "
                      "is not refused.\n" + text)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
