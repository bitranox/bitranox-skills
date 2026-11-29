"""Text checks for the refactoring skill family, which ships no scripts.

Four properties of the family's text break silently: front matter a YAML loader rejects, a
`bitranox:<name>` cross-reference to a skill that does not exist, a routing link lost on one
side, and a companion that drops the proof section the router's steps send the reader to.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-refactoring"
COMPANIONS = ("coding-python-refactoring", "coding-rust-refactoring")
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
PROOF_HEADING = "## Proving the refactor changed nothing"


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(skill):
    return sorted(set(REFERENCE.findall(_text(skill))))


def _headings(skill):
    return [line for line in _text(skill).split("\n") if line.startswith("## ")]


@pytest.mark.parametrize("skill", FAMILY)
def test_front_matter_parses_to_name_and_description_only(skill):
    meta = _front_matter(skill)
    assert sorted(meta) == ["description", "name"]
    assert meta["name"] == skill
    assert meta["description"].startswith("Use when ")
    assert len(meta["description"]) <= 1024


@pytest.mark.parametrize("skill", FAMILY)
def test_every_cross_reference_names_an_existing_skill(skill):
    refs = _references(skill)
    assert refs, f"{skill}: no bitranox: reference found, so this check examined nothing"
    missing = [ref for ref in refs if not (SKILLS_DIR / ref / "SKILL.md").is_file()]
    assert missing == [], f"{skill} points at skills that do not exist: {missing}"


def test_the_router_routes_to_each_companion_in_body_and_description():
    refs = _references(GENERIC)
    description = _front_matter(GENERIC)["description"]
    for companion in COMPANIONS:
        assert companion in refs, f"{GENERIC} body does not route to {companion}"
        assert companion in description, f"{GENERIC} description does not name {companion}"


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_loads_the_router(companion):
    assert GENERIC in _references(companion)
    assert f"bitranox:{GENERIC}" in _front_matter(companion)["description"]


def test_the_router_defines_behaviour_and_the_proof_steps():
    headings = _headings(GENERIC)
    assert "## Prove nothing observable moved" in headings, headings
    assert "**Behaviour** is everything a caller outside the changed code can see" in _text(GENERIC)


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_carries_the_proof_section_and_a_checklist(companion):
    headings = _headings(companion)
    assert PROOF_HEADING in headings, f"{companion} lacks {PROOF_HEADING!r}: {headings}"
    assert any(h.startswith("## Checklist") for h in headings), headings
