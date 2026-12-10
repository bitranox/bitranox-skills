"""Text checks for the two executor modes of process-agents-subagent-driven-development.

The modes are prose, so they break silently: a default that flips, a task reviewer that creeps
back between tasks, a dedicated review dropped from quality mode, a skill dropped from the list
every writer loads, a lens lost from the lens review, a mode the plan-writing handoff no longer
offers, or a final review that slides back to the broad code-reviewer template.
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
    "coding-clean-architecture",
    "coding-performance-review",
)
LENS_ITEM = re.compile(r"^(\d+)\. \*\*([A-Z][^*]+):\*\*", re.MULTILINE)


def _skill_text():
    return (EXECUTOR / "SKILL.md").read_text(encoding="utf-8")


def _section(heading):
    text = _skill_text()
    assert f"\n{heading}\n" in text, f"missing section {heading!r}"
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


DEDICATED_REVIEW_SKILLS = (
    "coding-data-architecture",
    "coding-performance-review",
    "coding-refactoring",
    "coding-consistency",
)


def _flat(text):
    return " ".join(text.split())


def test_both_modes_and_the_selection_rule_are_stated():
    choose = _section("## Choose a Mode")
    assert "| cheap (default) |" in choose
    assert "quality (default)" not in choose
    assert "`Mode: cheap` or `Mode: quality`" in choose
    assert "Nothing named means cheap." in choose
    assert "when they name none, it is the one the plan's header names" in _flat(choose)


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
                    "process-test-driven-development` and `coding-clean-architecture"):
        assert f"`{skipped}` when" in section
    assert "Skip only these four," in section
    report = (EXECUTOR / "implementer-prompt.md").read_text(encoding="utf-8")
    assert "- Skills loaded, and one line per skipped skill naming the skip condition" in report


def test_a_documentation_only_writer_skips_clean_architecture_like_tdd():
    """The clean architecture skill shapes code; a writer that changes no code skips it."""
    section = _flat(_section("## Skills Every Writer Loads"))
    assert ("one whose task changes no code (documentation only) skips "
            "`process-test-driven-development` and `coding-clean-architecture`") in section


def test_a_fix_dispatch_copies_the_template_skill_section():
    text = " ".join((EXECUTOR / "references" / "reviewer-prompts.md").read_text(
        encoding="utf-8").split())
    assert "Copy implementer-prompt.md's \"Load These Skills First\" section" in text


def test_the_lens_review_numbers_eleven_lenses_in_order():
    numbers = [int(n) for n, _ in LENS_ITEM.findall(_section("## Lens Review"))]
    assert numbers == list(range(1, 12))


def test_no_mode_runs_a_task_reviewer_and_the_end_reviews_keep_their_order():
    process = _flat(_section("## The Process"))
    assert "No task reviewer runs between tasks, in either mode" in process
    assert ("the final whole-branch review with its one fix round; in quality mode then the four"
            " dedicated skill reviews with their one fix round") in process
    assert "then the failure-modes review; then the fix-diff review over the last fix round." in process
    status = _flat(_section("## Handling Implementer Status"))
    assert "**DONE:** No reviewer is dispatched for the task, in either mode." in status
    templates = _section("## Prompt Templates")
    assert "task-reviewer-prompt.md" not in templates
    assert "Dispatch task reviewer" not in _skill_text()
    assert "dispatch task reviewer" not in _skill_text()


def test_quality_mode_is_the_four_dedicated_skill_reviews():
    dedicated = _section("## Dedicated Skill Reviews")
    assert dedicated.lstrip().startswith("**Quality mode only.**")
    assert "Cheap mode skips this section." in dedicated
    named = re.findall(r"^\| [a-z ]+\| `bitranox:([a-z-]+)`", dedicated, re.MULTILINE)
    assert sorted(named) == sorted(DEDICATED_REVIEW_SKILLS)
    for skill in DEDICATED_REVIEW_SKILLS:
        assert (SKILLS_DIR / skill / "SKILL.md").is_file()
    flat = _flat(dedicated)
    assert "ONE fix subagent for every confirmed Critical and Important finding of the four" in flat
    assert "No reviewer is dispatched a second time." in flat
    failure_modes = _flat(_section("## Failure-Modes Review"))
    assert ("in quality mode, after the fix subagent of the dedicated skill reviews instead"
            in failure_modes)


def test_the_final_review_is_the_eleven_lens_reviewer_not_the_code_reviewer_template():
    page = (EXECUTOR / "references" / "final-review.md").read_text(encoding="utf-8")
    assert "do not use its code-reviewer.md template" in page
    assert 'against every one of the 11 lenses of "Lens Review"' in page
    assert "code-reviewer.md" not in _skill_text().split("## Prompt Templates", 1)[1].split(
        "## Reference Files", 1)[0]


def test_the_plan_writing_handoff_offers_both_modes_and_attended():
    handoff = (SKILLS_DIR / "process-plan-writing-plans" / "SKILL.md").read_text(
        encoding="utf-8").split("## Execution Handoff", 1)[1]
    assert "Subagent-Driven, cheap mode (this session, the default)" in handoff
    assert "Subagent-Driven, quality mode (this session)" in handoff
    assert handoff.index("Subagent-Driven, cheap mode") < handoff.index(
        "Subagent-Driven, quality mode")
    assert "Attended" in handoff
    assert '"Choose a Mode"' in handoff
    assert "a plan with no such line runs in cheap mode" in " ".join(handoff.split())
    assert "quality mode adds four dedicated skill reviews of the whole branch" in " ".join(
        handoff.split())


def _reference(name):
    return (EXECUTOR / "references" / name).read_text(encoding="utf-8")


def _rubric_section():
    page = _reference("reviewer-prompts.md")
    assert "\n## Severity rubric\n" in page, "the rubric is no longer a section of its own"
    return _flat(page.split("\n## Severity rubric\n", 1)[1].split("\n## ", 1)[0])


def test_the_severity_rubric_section_keeps_its_definitions():
    rubric = _rubric_section()
    assert "Important means the change cannot be trusted until it is fixed" in rubric
    assert '"Coverage could be broader" and polish suggestions are Minor.' in rubric
    assert "Judge reach as well as kind; reach lowers any kind listed as Important above." in rubric
    assert "Important is wrong behaviour a caller using the change's documented entry points" in rubric
    assert "helps the implementer" not in rubric
    assert "plan or brief" not in rubric


def test_reach_decides_a_plan_mandated_defects_severity():
    rubric = _rubric_section()
    assert ("report it labeled plan-mandated, at the severity the paragraphs above give it: its"
            " reach decides, as for any defect, so one only an exotic path reaches is Minor") in rubric
    assert "report it as Important, labeled plan-mandated" not in rubric
    prompts = _flat(_reference("reviewer-prompts.md"))
    assert "a rubric defect the plan mandates is Important" not in prompts
    assert '(the "Severity rubric" section below, which rates it by its reach like any other' in prompts


def test_critical_has_a_definition_and_the_same_handling_as_important():
    rubric = _rubric_section()
    assert ("Critical is an Important defect that loses or corrupts data, opens a security hole, or"
            " breaks the change's main entry point for every caller") in rubric
    assert "it is handled exactly like Important" in rubric


def test_the_concurrency_check_runs_on_a_throwaway_instance_or_is_reported_not_made():
    final = _flat(_reference("final-review.md"))
    assert ("Run them against a throwaway instance you start yourself (a database whose files sit in"
            " your `mktemp -d` directory, a container) and remove afterwards, never a shared,"
            " deployed or production one; if you cannot start one, report the check as not made,"
            " with the reason.") in final


def test_every_rating_dispatch_carries_the_rubric_as_text_not_a_link():
    prompts = _flat(_reference("reviewer-prompts.md"))
    assert '(the "Severity rubric" section below,' in prompts
    final = _flat(_reference("final-review.md"))
    assert 'Paste into the dispatch, below the instructions, the "Severity rubric" section' in final
    assert "Re-judge each item labeled plan-mandated at the rubric's severity" in final
    constructing = _flat(_section("## Constructing Reviewer Prompts"))
    assert 'paste its "Severity rubric" section into that dispatch' in constructing
    assert "the severity rubric every rating follows" in constructing
    dedicated = _flat(_section("## Dedicated Skill Reviews"))
    assert "(Critical, Important or Minor) on the severity rubric pasted into the dispatch" in dedicated
    preflight = _flat(_section("## Pre-Flight Plan Review"))
    assert 'the severity rubric (the "Severity rubric" section of' in preflight


def test_every_dispatched_reviewer_is_read_only_with_scratch_outside_the_worktree():
    constructing = _flat(_section("## Constructing Reviewer Prompts"))
    assert ("the lens review, the final whole-branch review, the dedicated skill reviews, the"
            " failure-modes review and the fix-diff review) is read-only on the checkout"
            ) in constructing
    final = _flat(_reference("final-review.md"))
    for page in (constructing, final):
        assert "change no file, index entry, HEAD or branch" in page
        assert "with `mktemp -d` outside the worktree" in page
        assert "run `git status --porcelain` when you start and again at the end" in page
        assert "only with compuse-toolbox's `mutation_arm`" in page
    assert "the probe tree and `.out` logs of instruction 1's concurrency check included" in final


def test_the_task_reviewer_template_is_gone():
    skill_dir = EXECUTOR
    assert not (skill_dir / "task-reviewer-prompt.md").exists()
    for page in skill_dir.rglob("*.md"):
        if ".skillwriter" in page.parts:
            continue
        assert "task-reviewer-prompt" not in page.read_text(encoding="utf-8"), page
