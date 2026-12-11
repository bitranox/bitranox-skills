"""Text checks: plan writing and brainstorming load the design-side coding skills.

The rules are prose, so they break silently: a design skill dropped from the list a plan author
loads before writing tasks, a condition that turns resilience or input sanitization into an
always-load, the per-task skill line lost from the task template, or the rule sliding past the
first 20,000 characters a compaction keeps of an invoked skill.
"""

from pathlib import Path

import pytest

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
WRITING_PLANS = SKILLS_DIR / "process-plan-writing-plans" / "SKILL.md"
BRAINSTORMING = SKILLS_DIR / "process-plan-brainstorming" / "SKILL.md"
ALWAYS = ("coding-clean-architecture", "coding-data-architecture", "coding-failure-modes")
CONDITIONAL = ("coding-resilience", "coding-input-sanitization")
# Claude Code keeps this much of an invoked skill's body after a compaction, less the
# "Base directory" line it prepends.
COMPACTION_KEEP = 19_700


def _flat(text):
    return " ".join(text.split())


def _body(path):
    return path.read_text(encoding="utf-8").split("\n---\n", 1)[1]


def _section(path, heading):
    body = _body(path)
    assert f"\n{heading}\n" in body, f"missing section {heading!r}"
    return body.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize("skill", ALWAYS + CONDITIONAL)
def test_each_design_skill_exists(skill):
    assert (SKILLS_DIR / skill / "SKILL.md").is_file()


def test_the_plan_author_loads_the_design_skills_before_writing_tasks():
    section = _flat(_section(WRITING_PLANS, "## Design Skills Before the Tasks"))
    assert section.startswith("Before writing tasks for a plan that adds or changes code, load")
    assert ("`bitranox:coding-clean-architecture`, `bitranox:coding-data-architecture` and "
            "`bitranox:coding-failure-modes`") in section
    assert ("plus `bitranox:coding-resilience` when the code uses an external resource at run "
            "time") in section
    assert ("and `bitranox:coding-input-sanitization` when it takes untrusted input") in section
    assert "The author of a documentation-only plan loads none of them." in section


def test_each_task_names_its_skills_beyond_the_executor_list():
    section = _flat(_section(WRITING_PLANS, "## Design Skills Before the Tasks"))
    assert "**Each task names its skills on one line,** `**Skills:**` in its header" in section
    assert "beyond the executor's standing list (\"Skills Every Writer Loads\" in" in section
    assert "which already holds the five above" in section
    template = _section(WRITING_PLANS, "## Task Structure")
    _, rest = template.split("**Files:**", 1)
    assert "**Skills:** [coding skills beyond the executor's standing list" in rest
    assert rest.index("**Skills:**") < rest.index("**Interfaces:**")


def test_the_design_skills_rule_survives_a_compaction():
    body = _body(WRITING_PLANS)
    end = body.index("\n## ", body.index("\n## Design Skills Before the Tasks\n") + 1)
    assert end < COMPACTION_KEEP


def test_a_brainstorm_that_settles_a_design_loads_the_same_skills_first():
    text = _flat(_body(BRAINSTORMING))
    assert ("When the brainstorm settles any part of a design (structure, data model, failure "
            "handling), load the design-side skills with the Skill tool before proposing "
            "approaches or the design:") in text
    rule = text.split("before proposing approaches or the design:", 1)[1].split(" - ", 1)[0]
    for skill in ALWAYS + CONDITIONAL:
        assert f"`bitranox:{skill}`" in rule
    assert "`bitranox:coding-resilience` when the code uses an external resource" in rule
    assert "`bitranox:coding-input-sanitization` when it takes untrusted input" in rule


def test_brainstorming_counts_an_item_that_decides_the_outcome():
    assert (
        "an item that must still decide the outcome is counted, never dropped"
        in _flat(_body(BRAINSTORMING))
    )
