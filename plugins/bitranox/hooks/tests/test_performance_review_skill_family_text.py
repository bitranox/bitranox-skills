"""Text checks for the performance-review skill family.

Four properties of the family's text break silently: a `bitranox:<name>` cross-reference to a
skill that does not exist, a routing link lost on one side, a router that leaves a language
without a companion unanswered, and a Rust fix that moves work to a blocking thread without saying
that the work cannot be cancelled there.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-performance-review"
RUST = "coding-rust-performance-review"
COMPANIONS = ("coding-python-performance-review", RUST)
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(text):
    return sorted(set(REFERENCE.findall(text)))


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
    refs = _references(_text(skill))
    assert refs, f"{skill}: no bitranox: reference found, so this check examined nothing"
    missing = [ref for ref in refs if not (SKILLS_DIR / ref / "SKILL.md").is_file()]
    assert missing == [], f"{skill} points at skills that do not exist: {missing}"


@pytest.mark.parametrize("companion", COMPANIONS)
def test_router_and_companion_name_each_other(companion):
    assert companion in _references(_text(GENERIC))
    assert companion in _front_matter(GENERIC)["description"]
    assert GENERIC in _references(_text(companion))


def test_the_router_maps_a_language_without_a_companion_by_role():
    section = _flat(_text(GENERIC).split("## Route by language", 1)[1].split("\n## ", 1)[0])
    assert "nothing: this skill alone; map each part by its role, as below" in section
    assert "**Any other language**" in section
    assert "has no companion: map each part by its role." in section


def test_the_spawn_blocking_fix_says_the_closure_cannot_be_cancelled():
    rows = [line for line in _text(RUST).split("\n") if line.startswith("| Blocking calls in async code")]
    assert len(rows) == 1, f"expected one row on blocking calls, found {len(rows)}"
    assert "cannot be cancelled" in rows[0]
    assert "coding-rust-resilience" in _references(rows[0])
