"""Text checks for the Python house rules in coding-python-clean-architecture.

The section "Code inside a module" is the one skill home of the function-level Python rules:
signatures, command-query separation, types, imports, exports, exceptions, subprocess calls,
docstrings and two test rules. The checks fail when a rule is dropped, when the section moves
past the part of the body a compaction keeps, or when the description stops routing
function-level work to the skill.
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILL = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "coding-python-clean-architecture"
    / "SKILL.md"
)
HEADING = "## Code inside a module"
COMPACTION_KEEP = 20_000
RULES = (
    "make the rest keyword-only",
    "a function either returns a value or changes state, not both",
    "write `X | None`, never `Optional[X]`",
    "`# noqa: PLC0415 - <reason>`",
    "every module states its public surface with `__all__`",
    "re-raise with context (`raise NewError(...) from exc`)",
    "`subprocess.run([...], check=True, timeout=...)`",
    "a one-line imperative summary of at most 79 characters",
    "`Examples` holds a doctest showing typical use and one edge case",
    "Do not fake the operating system to reach another OS's code path.",
    "5 parameters, ruff `PLR0913`",
    "**bitranox:coding-refactoring**",
)


def _flat(text):
    return " ".join(text.split())


def _parts():
    text = SKILL.read_text(encoding="utf-8")
    front, body = text.split("\n---\n", 1)
    return front, body


def _section():
    body = _parts()[1]
    start = body.index(HEADING)
    end = body.find("\n## ", start + len(HEADING))
    return body[start:] if end == -1 else body[start:end]


@pytest.mark.parametrize("rule", RULES)
def test_section_states_each_house_rule(rule):
    assert _flat(rule) in _flat(_section())


def test_section_survives_a_compaction():
    body = _parts()[1]
    assert body.index(HEADING) + len(_section()) <= COMPACTION_KEEP


def test_description_routes_function_level_work_here():
    meta = yaml.safe_load(_parts()[0].removeprefix("---\n"))
    assert "Google-style docstrings" in meta["description"]
    assert "keyword-only parameters" in meta["description"]
    assert len(meta["description"]) <= 1024
