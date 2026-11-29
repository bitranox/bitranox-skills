"""Text checks for the two executor modes of process-agents-subagent-driven-development.

The modes are prose, so they break silently: a skill dropped from the list every writer loads, a
lens lost from the lens review, a mode the plan-writing handoff no longer offers, or a final review
that slides back to the broad code-reviewer template.
"""

import re
from pathlib import Path

import pytest

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
EXECUTOR = SKILLS_DIR / "process-agents-subagent-driven-development"
WRITER_SKILLS = (
    "process-test-driven-development",
    "coding-consistency",
    "coding-failure-modes",
    "coding-input-sanitization",
    "coding-resilience",
    "coding-refactoring",
    "coding-data-architecture",
    "coding-performance-review",
)
LENS_ITEM = re.compile(r"^(\d+)\. \*\*([A-Z][^*]+):\*\*", re.MULTILINE)


def _skill_text():
    return (EXECUTOR / "SKILL.md").read_text(encoding="utf-8")


def _section(heading):
    text = _skill_text()
    assert f"\n{heading}\n" in text, f"missing section {heading!r}"
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def test_both_modes_and_the_selection_rule_are_stated():
    choose = _section("## Choose a Mode")
    assert "quality (default)" in choose
    assert "`Mode: cheap` or `Mode: quality`" in choose
    assert "Nothing named means quality." in choose
    assert "\n## Cheap Mode\n" in _skill_text()


@pytest.mark.parametrize("skill", WRITER_SKILLS)
def test_every_writer_skill_is_listed_and_exists(skill):
    assert f"- `bitranox:{skill}`" in _section("## Skills Every Writer Loads")
    assert (SKILLS_DIR / skill / "SKILL.md").is_file()


def test_the_writer_skill_list_holds_exactly_the_named_skills():
    listed = re.findall(r"^- `bitranox:([a-z-]+)`$", _section("## Skills Every Writer Loads"),
                        re.MULTILINE)
    assert sorted(listed) == sorted(WRITER_SKILLS)


def _template_skill_section():
    text = (EXECUTOR / "implementer-prompt.md").read_text(encoding="utf-8")
    heading = "\n    ## Load These Skills First\n"
    assert heading in text, "implementer-prompt.md lost its skill section"
    return text.split(heading, 1)[1].split("\n    ## ", 1)[0]


def test_the_implementer_template_lists_the_same_writer_skills_in_order():
    """A brief built from the template must carry the list; SKILL.md alone reached no writer."""
    in_skill = re.findall(r"^- `bitranox:([a-z-]+)`$", _section("## Skills Every Writer Loads"),
                          re.MULTILINE)
    in_template = re.findall(r"^    - `bitranox:([a-z-]+)`$", _template_skill_section(),
                             re.MULTILINE)
    assert in_template == in_skill


def test_the_implementer_template_names_each_skip_and_asks_for_it_in_the_report():
    section = " ".join(_template_skill_section().split())
    for skipped in ("coding-input-sanitization", "coding-resilience",
                    "process-test-driven-development"):
        assert f"`{skipped}` when" in section
    report = (EXECUTOR / "implementer-prompt.md").read_text(encoding="utf-8")
    assert "- Skills loaded, and one line per skipped skill naming the skip condition" in report


def test_a_fix_dispatch_copies_the_template_skill_section():
    text = " ".join((EXECUTOR / "references" / "reviewer-prompts.md").read_text(
        encoding="utf-8").split())
    assert "Copy implementer-prompt.md's \"Load These Skills First\" section" in text


def test_the_lens_review_numbers_eleven_lenses_in_order():
    numbers = [int(n) for n, _ in LENS_ITEM.findall(_section("## Lens Review"))]
    assert numbers == list(range(1, 12))


def test_cheap_mode_keeps_the_end_reviews_and_drops_only_the_task_review():
    cheap = _section("## Cheap Mode")
    assert "No task reviewer runs" in cheap
    assert "the final whole-branch review with its one fix round, then the" in cheap
    assert "failure-modes review" in cheap


def test_the_final_review_is_the_eleven_lens_reviewer_not_the_code_reviewer_template():
    page = (EXECUTOR / "references" / "final-review.md").read_text(encoding="utf-8")
    assert "do not use its code-reviewer.md template" in page
    assert 'against every one of the 11 lenses of "Lens Review"' in page
    assert "code-reviewer.md" not in _skill_text().split("## Prompt Templates", 1)[1].split(
        "## Reference Files", 1)[0]


def test_the_plan_writing_handoff_offers_both_modes_and_attended():
    handoff = (SKILLS_DIR / "process-plan-writing-plans" / "SKILL.md").read_text(
        encoding="utf-8").split("## Execution Handoff", 1)[1]
    assert "Subagent-Driven, quality mode" in handoff
    assert "Subagent-Driven, cheap mode" in handoff
    assert "Attended" in handoff
    assert '"Choose a Mode"' in handoff
