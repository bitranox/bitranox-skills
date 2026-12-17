"""Text checks for the library-choice skill family, which ships no scripts.

Five properties of the family's text break silently: front matter a YAML loader rejects, a
`bitranox:<name>` cross-reference to a skill that does not exist, a routing link lost on one
side, a router that leaves a language without a companion unanswered, and a row of the Rust
std-over-crates table that states no source for its claim.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-use-modern-libraries"
COMPANIONS = ("coding-python-use-modern-libraries", "coding-rust-use-modern-libraries")
FAMILY = (GENERIC, *COMPANIONS)
# Rules every language shares: stated in the router, so a companion that repeats one can drift.
SHARED_RULES = (
    "**Vet a library before you add it:**",
    "**A subagent brief or design that names a library API passes it on as fact.**",
)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
STD_HEADING = "## std over old crates"
TABLE_ROW = re.compile(r"^\|(.+)\|$")
SOURCE = re.compile(r"since Rust 1\.[0-9]+|RUSTSEC-[0-9]{4}-[0-9]{4}")


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(skill):
    return sorted(set(REFERENCE.findall(_text(skill))))


def _flat(text):
    return " ".join(text.split())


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
    assert _front_matter(companion)["description"].endswith(f"Loads alongside bitranox:{GENERIC}.")


@pytest.mark.parametrize("rule", SHARED_RULES)
def test_a_shared_rule_is_stated_in_the_router_alone(rule):
    assert _flat(rule) in _flat(_text(GENERIC))
    repeated = [companion for companion in COMPANIONS if _flat(rule) in _flat(_text(companion))]
    assert repeated == [], f"{rule} is repeated in {repeated}"


def test_the_brief_trigger_moved_with_its_rule():
    trigger = "subagent brief or design that names a library API"
    assert trigger in _front_matter(GENERIC)["description"]
    assert trigger not in _front_matter("coding-python-use-modern-libraries")["description"]


def test_the_python_list_is_vetted_by_the_shared_rule():
    section = _text("coding-python-use-modern-libraries").split("## Adding an entry", 1)[1].split("\n## ", 1)[0]
    assert f"`bitranox:{GENERIC}`" in section


def test_the_router_maps_a_language_without_a_companion_by_role():
    assert "**Any other language**" in _text(GENERIC)
    assert "map each part by its role" in _flat(_text(GENERIC))


def test_every_std_row_names_the_source_of_its_claim():
    section = _text("coding-rust-use-modern-libraries").split(STD_HEADING, 1)[1].split("\n## ", 1)[0]
    rows = [m.group(1) for line in section.split("\n") if (m := TABLE_ROW.match(line.strip()))]
    body = rows[2:]
    assert body, f"no table rows under {STD_HEADING!r}, so this check examined nothing"
    unsourced = [row for row in body if not SOURCE.search(row.split("|")[-1])]
    assert unsourced == [], f"rows whose Why cell names no source: {unsourced}"
