"""Text checks for docs-write-architecture.

The skill is the one home of the lean architecture-doc rule (four sections), the why-not-what
comment rule and the Quickstart notebook rules. The checks fail when the front matter stops
parsing, a section of the doc standard or a notebook rule is dropped, the template loses a
section, or a forbidden doc content returns to the template.
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILL_DIR = Path(__file__).resolve().parents[2] / "skills" / "docs-write-architecture"
SKILL = SKILL_DIR / "SKILL.md"
TEMPLATE = SKILL_DIR / "references" / "architecture-doc-template.md"
DOC_SECTIONS = ("**Context**", "**Components**", "**One diagram**", "**Key decisions**")
TEMPLATE_HEADINGS = ("## Context", "## Components", "## Data flow", "## Key decisions")
RULES = (
    "A block that needs a comment to say WHAT it does becomes a function whose name says it",
    "Describe the current design, never its history",
    "per-function inputs and outputs, file paths with line numbers",
    "`assert _exit_code == 0` after EVERY `!` line",
    "`!{sys.executable} -m <package.module> <args>`",
    "nbformat 4.5",
    "ships `.env.example`",
)
FORBIDDEN_IN_TEMPLATE = ("Input", "Output", "Location", "Version History", "Testing Approach")


def _flat(text):
    return " ".join(text.split())


def test_front_matter_parses_to_name_and_description():
    lines = SKILL.read_text(encoding="utf-8").split("\n")
    meta = yaml.safe_load("\n".join(lines[1 : lines.index("---", 1)]))
    assert sorted(meta) == ["description", "name"]
    assert meta["name"] == "docs-write-architecture"
    assert meta["description"].startswith("Use when")
    assert len(meta["description"]) <= 1024


@pytest.mark.parametrize("section", DOC_SECTIONS)
def test_doc_standard_names_each_section(section):
    assert section in SKILL.read_text(encoding="utf-8")


@pytest.mark.parametrize("rule", RULES)
def test_skill_states_each_rule(rule):
    assert _flat(rule) in _flat(SKILL.read_text(encoding="utf-8"))


@pytest.mark.parametrize("heading", TEMPLATE_HEADINGS)
def test_template_has_each_section(heading):
    assert heading in TEMPLATE.read_text(encoding="utf-8").split("\n")


@pytest.mark.parametrize("word", FORBIDDEN_IN_TEMPLATE)
def test_template_carries_no_code_level_content(word):
    assert word not in TEMPLATE.read_text(encoding="utf-8")


def test_skill_links_the_template():
    assert "references/architecture-doc-template.md" in SKILL.read_text(encoding="utf-8")
