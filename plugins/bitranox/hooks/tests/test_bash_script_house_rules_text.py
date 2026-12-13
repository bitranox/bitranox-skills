"""Text checks for the Bash house rules in coding-bash-clean-architecture.

The section "House rules for scripts" holds the script-level Bash rules from the retired Bash
prompts. The checks fail when a rule is dropped, when the section moves past the compaction
window, or when Common Mistakes again suggests `|| true` for an expected failure.
"""

from pathlib import Path

import pytest

SKILL = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "coding-bash-clean-architecture"
    / "SKILL.md"
)
HEADING = "## House rules for scripts"
COMPACTION_KEEP = 20_000
RULES = (
    "# shellcheck shell=bash",
    "set -Eeuo pipefail",
    "trap 'on_err \"$LINENO\" \"$?\" \"$BASH_COMMAND\"' ERR",
    "Never silence a failure with `|| true`.",
    "a `require_cmd` adapter runs `command -v` for each external tool",
    "never parse `ls` and never loop `for f in $(find ...)`",
    "refuse an empty path or `/`",
    "`umask 077` before writing a secret",
    "colour only when stderr is a terminal and `NO_COLOR` is unset",
    "a second run with the same input changes nothing more",
    "never from `$PWD` or a `cd` the caller made",
    "run them under `LC_ALL=C TZ=UTC`",
)
OLD_ROW = "handle expected failures with `\\| true` or `if`"


def _flat(text):
    return " ".join(text.split())


def _body():
    return SKILL.read_text(encoding="utf-8").split("\n---\n", 1)[1]


def _section():
    body = _body()
    start = body.index(HEADING)
    end = body.find("\n## ", start + len(HEADING))
    return body[start:] if end == -1 else body[start:end]


@pytest.mark.parametrize("rule", RULES)
def test_section_states_each_house_rule(rule):
    assert _flat(rule) in _flat(_section())


def test_section_survives_a_compaction():
    assert _body().index(HEADING) + len(_section()) <= COMPACTION_KEEP


def test_common_mistakes_no_longer_suggests_or_true():
    assert OLD_ROW not in _body()
    assert "never `\\|\\| true`" in _body()


def test_every_strict_mode_line_has_the_errtrace_flag():
    assert "set -euo pipefail" not in _body()
