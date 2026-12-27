#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell) guard: refuse a `||` verdict after a tool whose failure has two causes.

Registered for both shells with its siblings; a PowerShell call is passed unjudged, since the
grep/diff exit-code contract below is a POSIX one.

grep, rg, diff and cmp report two different things through a non-zero exit:

    grep:  0 match      1 no match      2+ could not look (missing file, bad regex, bad option)
    diff:  0 same       1 different     2+ trouble (missing file, unreadable, bad option)
    cmp:   0 same       1 different     2+ trouble

`||` fires on BOTH. So a fallback that names the answer

    grep -inE 'co-authored|claude' msg.txt -P || echo "no attribution"
    diff -q a.conf b.conf 2>/dev/null || echo "different"

prints its verdict whenever the tool could not look at all - and the verdict it prints is
exactly the reassuring one ("clean", "no hits", "not found") or the alarming one ("different"),
never "I did not check". The first line above is real: `-i -E` plus `-P` makes grep exit 2
("conflicting matchers"), the fallback printed "no attribution", and the commit went out
unexamined. The same shape recurred three times in one fact's history before this guard
(mem:feedback-never-attach-a-diagnosis-to-a-bare-a-non-zero-exit-is-often-the-finding).

It is a REFUSAL, not a nudge, at the user's request after the third recurrence: a nudge sits
beside output that already reads as an answer, and the answer is what gets acted on.

What is refused, and only this:
  - a grep-family program (grep, egrep, fgrep, zgrep, rg, git grep), diff, cmp or git diff, as
    the PROGRAM of its statement or pipeline element (a launcher such as `timeout 5`, `env -u X`
    or `LC_ALL=C` in front is skipped; `which grep` and `cat grep.txt` are not grep runs);
  - followed in the same pipeline element by `|| echo|printf <label>`, optionally through an
    intermediate `&& echo ...` (`grep -q X f && echo found || echo "not found"`: the `||` arm
    still runs on rc 2);
  - where the label names a verdict: clean, no ..., none, nothing, not found, missing, absent,
    identical, same, different, differs, unchanged, empty, ok.

What passes:
  - a label that names its own uncertainty ("no match or grep error", "rc=$?", "grep failed");
  - `|| echo 0` and other counts (the count shape is `nudge-detector-footguns`' business);
  - `|| true`, `|| :`, `|| exit 1`, and a fallback that is not an echo;
  - a pipeline that does not END in the tool (`grep X f | head || ...` is head's status);
  - the tool under `!` (the negation inverts what `||` means);
  - text that is data: a quoted string, an echo operand, a comment, a heredoc body. A command
    string handed to another shell (`ssh host '...'`, `bash -c '...'`) is quoted and therefore
    NOT inspected - a deliberate miss, since this guard blocks and a quoted span is far more
    often documentation than code. `$(...)` command substitution IS inspected: it runs here.

The refusal names a command form this guard passes (pinned by a test that feeds it back): read
the exit code once and branch on it, so rc 2 cannot borrow rc 1's sentence.

Corpus replay before shipping (guard_replay.py, 2026-11-06, 205,309 recorded Bash calls): 224
firings, 0.109%. Every firing is the shape by construction, so the question was how many LIED:
joined to their recorded output, 2 printed the verdict beside grep's own error (the motivating
`-iE ... -P` conflict, and `grep -q . && echo OK || echo NO` over a missing file); 22 more sent
the tool's stderr to /dev/null first, so an error could not have shown. A random 35 of the 224
read by hand were all genuine instances, none a quoting or parsing false positive. Per program:
grep 178, git diff/grep 20, cmp 15, diff 11. Grep reading a PIPE stays in scope on purpose: the
motivating case read a pipe, and an option or pattern error needs no file.

Decisions:
- A start whose program word matched but whose element held no verdict skips every later start
  up to the end of that element (`_matches`): those starts read a suffix of the same element and
  meet the same `||`, so they cannot match. Without it `grep (grep (grep ...` cost 43x to 65x for
  8x the input. Replayed against the earlier finditer over 5,204 recorded Bash commands holding
  `||`, 30,000 random token strings and 10,000 strings built around process substitution, brace
  words and redirections: 0 differences; two planted changes gave 22 and 313. Pinned by the
  "failing" cases in test_quadratic_regex_starts.py and
  test_process_substitution_and_brace_words_keep_their_reading.
- Each element character has one reading (`_ELEMENT_CHAR`): an `&` passes only next to a `>`.
  The token form `[0-9]?>&[0-9-]?` read `2>&1` four ways, so a failing element retried 4**k
  parses (12 redirections took 7 s per Bash call). Same replay, same pins, plus
  test_redirections_in_a_failing_element_cost_linear_time_not_exponential.

Pure standard library. Reads the PreToolUse event JSON on stdin. Exit 2 blocks the call and
shows stderr to the model; every other path, including any internal error, exits 0, so a broken
guard never wedges a turn.
"""

import json
import re
import sys
from collections.abc import Iterator
from typing import cast

from lazy_load import lazy_re
import shell_text
from shell_text import blank_heredoc_bodies, mask_data_regions

# Where a program word can start: the start of the text, after a list or pipe separator, inside a
# subshell or group, or after a compound-command keyword. `!` is absent on purpose (see above).
_START = r"(?:^|(?<=[;&|(\n{])|(?<=\bthen)|(?<=\bdo)|(?<=\belse)|(?<=\belif)|(?<=\btime))"

# The launcher and program words below are built from these two pieces, never from \S and \s.
# Every `;`, `&`, `|`, `(` and `{` is a start of its own, so a word that could run over one
# rescanned the rest of the text from each start: a value or path prefix (`\S*/`, `A=\S*`) ran to
# the end of a run of `&` or `(`, and a launcher chain (`sudo\s+`) ran down every following line,
# quadratic in the run (a 4000-character run of `(` cost 39x the 500-character one, not 8x). A
# word stops where the next start begins, which is also where the shell ends it: the command
# text is masked first, so `$(...)` and `${...}` inside a value are filler by then, and a newline
# ends the command, so `sudo` on one line does not launch the program on the next.
_WORD = r"[^\s;&|({]"
_BLANK = r"[^\S\n]"

# Launchers that leave the next word the real program. A leading `NAME=value` is an assignment
# prefix for the same reason.
# Joined with `+`, not an f-string: the perf-review regex finder folds constant concatenation and
# checks the result for quadratic starts, while an f-string is a pattern built at run time to it.
_OPTION = _BLANK + r"+-" + _WORD + r"+"
_LAUNCHER = (
    r"(?:(?:sudo|nice|command|nohup"
    r"|stdbuf(?:" + _OPTION + r")+"
    r"|timeout(?:" + _OPTION + r")*" + _BLANK + r"+" + _WORD + r"+"
    r"|env(?:" + _BLANK + r"+-u" + _BLANK + r"+" + _WORD + r"+|" + _OPTION
    + r"|" + _BLANK + r"+[A-Za-z_]\w*=" + _WORD + r"*)*"
    r"|[A-Za-z_]\w*=" + _WORD + r"*)" + _BLANK + r"+)*"
)

_PROGRAM = (
    r"(?P<prog>(?:" + _WORD + r"*/)?(?:[efz]?grep|rg|diff|cmp)"
    r"|git(?:" + _BLANK + r"+-C" + _BLANK + r"+" + _WORD + r"+|" + _BLANK + r"+-c" + _BLANK + r"+"
    + _WORD + r"+|" + _BLANK + r"+--no-pager)*"
    + _BLANK + r"+(?:grep|diff))(?=[\s)]|$)"
)

# One pipeline element's worth of text: no list separator, no pipe, no newline. `2>&1`, `>&2`
# and `&>` are redirections, not separators, so an `&` next to a `>` is allowed through. Each
# character has ONE way to be read: the token form `[0-9]?>&[0-9-]?` let `2>&1` be read four
# ways, so a failing element holding k of them was retried 4**k times (12 took 7 s).
_ELEMENT_CHAR = r"(?:[^;&|\n]|(?<=>)&|&(?=>))"
_ELEMENT = _ELEMENT_CHAR + r"*?"

# Blanks after a start never cross a newline: every newline is a start of its own, and a
# blanked heredoc is lines of whitespace, so \s* there rescanned the rest of the heredoc from
# each line, quadratic in its length (2000 lines took 2.4 s per Bash call).
_PATTERN = lazy_re(
    _START + r"[^\S\n]*" + _LAUNCHER + _PROGRAM
    + r"(?P<args>" + _ELEMENT + r")"
    + r"(?:&&\s*(?:echo|printf)\b" + _ELEMENT + r")?"
    + r"(?P<op>\|\|)\s*[{(]?\s*(?P<echo>echo|printf)\b(?P<label>[^;&|\n)}]*)"
)

# A start where a program word matched: the whole element is then read to its end for the `||`.
_HEAD = lazy_re(_START + r"[^\S\n]*" + _LAUNCHER + _PROGRAM)
_START_AT = lazy_re(_START)
_REACH = lazy_re(_ELEMENT_CHAR + r"*")

_VERDICT = lazy_re(
    r"\b(?:clean|no|none|nothing|not[\s_-]?found|missing|absent|identical|same|different|differs?"
    r"|unchanged|empty|ok|okay)\b",
    re.IGNORECASE,
)

# A label that already says it may not have looked is honest; let it through.
_HONEST = lazy_re(
    r"\b(?:err(?:or)?s?|fail(?:ed|ure|s)?|rc|exit|status|unreadable|cannot|can't|couldn't|"
    r"unknown|unverified|or\s+(?:an?\s+)?(?:error|problem))\b|\$\?|\$\{?rc\b",
    re.IGNORECASE,
)

_MAX_DEPTH = 3


def _substitutions(text: str) -> list[str]:
    """The inner text of each top-level `$(...)` in `text`, quote-aware, arithmetic excluded."""
    inner: list[str] = []
    i, size = 0, len(text)
    while i < size:
        ch = text[i]
        if ch == "'":
            close = text.find("'", i + 1)
            i = size if close < 0 else close + 1
            continue
        if ch == "\\":
            i += 2
            continue
        if text.startswith("$(", i) and not text.startswith("$((", i):
            depth, j, quote = 1, i + 2, None
            while j < size and depth:
                c = text[j]
                if quote:
                    if c == quote:
                        quote = None
                    elif c == "\\" and quote == '"':
                        j += 1
                elif c in "'\"":
                    quote = c
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                j += 1
            inner.append(text[i + 2:j - 1] if depth == 0 else text[i + 2:])
            i = j
            continue
        i += 1
    return inner


def _verdict_label(raw_label: str) -> bool:
    """True when an echo's operand words name a verdict and do not admit doubt."""
    words = raw_label.strip()
    if not words or not _VERDICT.search(words):
        return False
    return not _HONEST.search(words)


def _matches(masked: str) -> Iterator[re.Match[str]]:
    """What `_PATTERN.finditer(masked)` yields, without rescanning one element from every start.

    A program word that repeats inside one element (`grep (grep (grep ...`) is a start at each
    repeat, and each start read the rest of the element looking for `||`: 52x to 62x the cost for
    8x the input. A later start in the same element reads a suffix of what the earlier one read
    and meets the same `||` and label, so once a start whose program word matched has failed,
    every start up to the end of its element fails too and is skipped."""
    pos, size = 0, len(masked)
    while pos <= size:
        start = _START_AT.search(masked, pos)
        if start is None:
            return
        at = start.start()
        match = _PATTERN.match(masked, at)
        if match is not None:
            yield match
            pos = match.end()
        elif _HEAD.match(masked, at) is not None:
            pos = max(at + 1, cast(re.Match[str], _REACH.match(masked, at)).end())
        else:
            pos = at + 1


def _scan(text: str, depth: int = 0) -> str | None:
    masked = mask_data_regions(text, tool_name="Bash")
    for match in _matches(masked):
        label = text[match.start("label"):match.end("label")]
        if _verdict_label(label):
            return text[match.start("prog"):match.end("label")].strip()
    if depth >= _MAX_DEPTH:
        return None
    for inner in _substitutions(text):
        found = _scan(inner, depth + 1)
        if found is not None:
            return found
    return None


def refused_shape(command: str, tool_name: str = "Bash") -> str | None:
    """The offending `<tool> ... || echo <verdict>` text, or None when the command passes."""
    if tool_name != "Bash" or "||" not in (command or ""):
        return None
    return _scan(blank_heredoc_bodies(command))


def _message(shape: str) -> str:
    prog = shape.split()[0].rsplit("/", 1)[-1]
    is_diff = prog in ("diff", "cmp") or shape.startswith("git") and " diff" in shape[:40]
    if is_diff:
        fix = ('diff -q A B; rc=$?; [ $rc -eq 0 ] && echo identical; [ $rc -eq 1 ] && echo different; '
               '[ $rc -gt 1 ] && echo "diff FAILED rc=$rc"')
        codes = "0 same, 1 different, 2+ trouble (missing or unreadable file, bad option)"
    else:
        fix = ('grep -n PAT FILE; rc=$?; [ $rc -eq 1 ] && echo "no match"; '
               '[ $rc -gt 1 ] && echo "grep FAILED rc=$rc"')
        codes = "0 match, 1 no match, 2+ could not look (missing file, bad regex, conflicting options)"
    return (
        f"Refused: `{shape[:120]}` prints its verdict on ANY non-zero exit. {prog} exits {codes}, "
        "and `||` fires on both, so the verdict also prints when the tool never looked - measured: "
        "`grep -i -E ... -P` exited 2 and its `|| echo` printed a clean all-clear.\n"
        f"Read the exit code once and branch on it, e.g.:\n    {fix}\n"
        "or say the doubt in the label (`|| echo \"no match or error (rc=$?)\"`)."
    )


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    try:
        command = str(event.get("tool_input", {}).get("command", ""))
        shape = refused_shape(command, str(event.get("tool_name") or "Bash"))
    except Exception:  # noqa: BLE001 - a broken guard must never wedge a turn
        return 0
    if shape is None:
        return 0
    return shell_text.refuse(_message(shape))


if __name__ == "__main__":
    sys.exit(main())
