"""Text checks for the input-sanitization skill family, which ships no scripts.

Four properties of the family's text break silently: front matter a YAML loader rejects, a
`bitranox:<name>` cross-reference to a skill that does not exist, a routing link lost on one
side, and a sink the router names that a companion never answers.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-input-sanitization"
COMPANIONS = (
    "coding-python-input-sanitization",
    "coding-rust-input-sanitization",
    "coding-bash-input-sanitization",
)
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
SINK_ROW = re.compile(r"^\| ([A-Z][A-Za-z /()]+?) +\| ", re.MULTILINE)
EXPECTED_SINKS = 8


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(skill):
    return sorted(set(REFERENCE.findall(_text(skill))))


def _router_sinks():
    table = _text(GENERIC).split("## On the way OUT", 1)[1].split("\n## ", 1)[0]
    return [name.strip() for name in SINK_ROW.findall(table) if name.strip() != "Sink"]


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


def test_the_router_names_the_expected_number_of_sinks():
    assert len(_router_sinks()) == EXPECTED_SINKS, _router_sinks()


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_answers_every_sink_the_router_names(companion):
    headings = {line[4:].strip() for line in _text(companion).split("\n") if line.startswith("### ")}
    missing = [sink for sink in _router_sinks() if sink not in headings]
    assert missing == [], f"{companion} has no '### <sink>' heading for: {missing}"
