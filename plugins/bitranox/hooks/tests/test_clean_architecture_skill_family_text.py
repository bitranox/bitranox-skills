"""Text checks for the clean-architecture skill family, which ships no scripts.

The family is a language-neutral router and one companion per language. Its text breaks silently
in five ways: front matter a YAML loader rejects, a `bitranox:<name>` cross-reference to a skill
that does not exist, a routing link lost on one side, the router's language table losing a
companion, and a companion growing back a copy of a section the router owns (two copies drift).
Two more pin the router's split: the reference page that holds the boundary and decoupling detail,
and the must-hold sections sitting inside the 20,000 characters a compaction keeps.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-clean-architecture"
COMPANIONS = (
    "coding-python-clean-architecture",
    "coding-rust-clean-architecture",
    "coding-bash-clean-architecture",
)
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
# Sections the router owns: the language-neutral method. A companion with the same heading holds a
# second copy of it.
ROUTER_SECTIONS = (
    "## Route by language",
    "## Layers & Dependency Rule",
    "## Design Principles",
    "## Engineering practices around the layers",
    "## Core Patterns",
    "## Non-Negotiables Checklist",
    "## Boundaries, packaging and decoupling",
    "## Testing Strategy",
    "## Refactoring Path (framework-centric -> layered architecture)",
)
# The detail the router's "Boundaries, packaging and decoupling" section points at.
REFERENCE_LINK = "references/boundaries-and-decoupling.md"
REFERENCE_SECTIONS = (
    "## Boundaries",
    "## Package Organization",
    "## Cross-Bounded-Context Communication",
    "## Independence & Decoupling",
    "## Deployment vs Architecture",
    "## Details (What Is NOT Architecture)",
    "## Glossary",
)
OWNED_BY_ROUTER_ONLY = REFERENCE_SECTIONS[2:6]
# After a compaction Claude Code keeps the first 20,000 characters of an invoked skill, the
# directory line included; these sections must start inside that window.
MUST_HOLD = ("## Route by language", "## Layers & Dependency Rule", "## Non-Negotiables Checklist")
COMPACTION_KEEP = 20_000 - 300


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


def _route_section(skill):
    lines = _text(skill).split("\n")
    start = lines.index("## Route by language")
    rest = lines[start + 1 :]
    ends = [i for i, line in enumerate(rest) if line.startswith("## ")]
    return "\n".join(rest[: ends[0]] if ends else rest)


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
    route = _route_section(GENERIC)
    description = _front_matter(GENERIC)["description"]
    for companion in COMPANIONS:
        assert f"`bitranox:{companion}`" in route, f"Route by language lacks {companion}"
        assert companion in description, f"{GENERIC} description does not name {companion}"


def test_the_router_maps_a_language_without_a_companion_by_role():
    route = " ".join(_route_section(GENERIC).split())
    assert "**Any other language** (Go, TypeScript, Java, C#, ...) has no companion" in route
    assert "planting one violation and watching it go red" in route


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_loads_the_router(companion):
    assert GENERIC in _references(companion)
    assert _front_matter(companion)["description"].endswith(f"Loads alongside bitranox:{GENERIC}.")
    head = " ".join(_text(companion).split("\n## Overview\n", 1)[1][:400].split())
    assert head.startswith(f"Invoke `bitranox:{GENERIC}` as well"), head


def test_the_router_holds_the_language_neutral_method():
    headings = _headings(GENERIC)
    missing = [h for h in ROUTER_SECTIONS if h not in headings]
    assert missing == [], f"{GENERIC} lost sections: {missing}"


@pytest.mark.parametrize("companion", COMPANIONS)
def test_no_companion_keeps_a_copy_of_a_router_only_section(companion):
    copies = [h for h in OWNED_BY_ROUTER_ONLY if h in _headings(companion)]
    assert copies == [], f"{companion} repeats router sections: {copies}"


def test_the_router_links_the_reference_page_that_holds_the_moved_sections():
    assert REFERENCE_LINK in _text(GENERIC), f"{GENERIC} does not link {REFERENCE_LINK}"
    page = (SKILLS_DIR / GENERIC / REFERENCE_LINK).read_text(encoding="utf-8")
    headings = [line for line in page.split("\n") if line.startswith("## ")]
    assert tuple(headings) == REFERENCE_SECTIONS, headings
    copies = [h for h in REFERENCE_SECTIONS if h in _headings(GENERIC)]
    assert copies == [], f"{GENERIC} SKILL.md repeats sections of its reference page: {copies}"


@pytest.mark.parametrize("heading", MUST_HOLD)
def test_a_must_hold_section_survives_a_compaction(heading):
    body = _text(GENERIC).split("\n---\n", 1)[1]
    offset = body.index("\n" + heading + "\n")
    assert offset < COMPACTION_KEEP, f"{heading} starts at body character {offset}"


# The import-linter detail the Python companion's "Import Enforcement" section points at.
PY_IMPORT_PAGE = "import-enforcement.md"
PY_IMPORT_RULES = (
    "**A `layers` list runs from the HIGHEST layer to the lowest.**",
    'type = "forbidden"',
    "an `independence` contract needs 2+ modules to assert anything",
    "A `forbidden` contract cannot name a SUBMODULE of an external package",
)


def test_the_python_companion_links_its_import_enforcement_page():
    skill = "coding-python-clean-architecture"
    assert f"`{PY_IMPORT_PAGE}`" in _text(skill)
    page = (SKILLS_DIR / skill / PY_IMPORT_PAGE).read_text(encoding="utf-8")
    flat = " ".join(page.split())
    missing = [rule for rule in PY_IMPORT_RULES if " ".join(rule.split()) not in flat]
    assert missing == [], f"{PY_IMPORT_PAGE} lost: {missing}"
