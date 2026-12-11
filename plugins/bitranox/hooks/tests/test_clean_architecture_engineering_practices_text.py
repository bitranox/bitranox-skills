"""Text checks for the router's language-neutral engineering practices.

The section "Engineering practices around the layers" holds the rules from the retired core
engineering prompt that no other skill carries. The checks fail when a practice is dropped, when
the section moves past the compaction window, or when a companion repeats the heading.
"""

from pathlib import Path

import pytest

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
ROUTER = SKILLS_DIR / "coding-clean-architecture" / "SKILL.md"
COMPANIONS = (
    "coding-python-clean-architecture",
    "coding-rust-clean-architecture",
    "coding-bash-clean-architecture",
)
HEADING = "## Engineering practices around the layers"
COMPACTION_KEEP = 20_000
PRACTICES = (
    "Add an extension point only with two real variants.",
    "A port that keeps an outer dependency (a provider SDK, a database) out of the inner layers is not such a choice",
    "State the assumptions and the alternative you rejected.",
    "A deliberate violation is recorded.",
    "a port past about seven methods serves several clients",
    "Time is timezone-aware UTC",
    "A schema migration ships with its down step and a test that runs both",
    "behind a feature flag or kill switch",
    "each adapter gets the narrowest credential that works",
    "A cache states its invalidation rule",
    "Each finding carries a severity (Blocker, High, Medium, Low)",
)
TESTING_LINE = "a property-based test for an invariant, a golden file for a rendered output"


def _flat(text):
    return " ".join(text.split())


def _body(path):
    return path.read_text(encoding="utf-8").split("\n---\n", 1)[1]


def _section(body):
    start = body.index(HEADING)
    end = body.find("\n## ", start + len(HEADING))
    return body[start:] if end == -1 else body[start:end]


@pytest.mark.parametrize("practice", PRACTICES)
def test_router_states_each_practice(practice):
    assert _flat(practice) in _flat(_section(_body(ROUTER)))


def test_section_survives_a_compaction():
    body = _body(ROUTER)
    assert body.index(HEADING) + len(_section(body)) <= COMPACTION_KEEP


def test_testing_strategy_names_property_and_golden_tests():
    assert TESTING_LINE in _flat(_body(ROUTER))


@pytest.mark.parametrize("companion", COMPANIONS)
def test_no_companion_repeats_the_section(companion):
    assert HEADING not in _body(SKILLS_DIR / companion / "SKILL.md")
