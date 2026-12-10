"""Text checks for how the plan executor ends a run and settles a task's gate line.

Each check pins one user decision of 2026-12-07 and 2026-12-10 (OPEN-WORK [46], cases 2-7): the
fix-diff review over the last fix round, one retry for a fix that does not hold, a controller
re-run after a red gate line, the decisions handed to the dedicated skill reviewers, the end
reviews under Parallel Execution and Attended Mode, and no review between plan tasks even for a
major feature. The rules are prose, so a later edit can drop one with every other test green.
"""

from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
EXECUTOR = SKILLS_DIR / "process-agents-subagent-driven-development"
REQUESTING = SKILLS_DIR / "process-review-requesting-code-review"


def _flat(text):
    return " ".join(text.split())


def _skill_text():
    return (EXECUTOR / "SKILL.md").read_text(encoding="utf-8")


def _section(heading):
    text = _skill_text()
    assert f"\n{heading}\n" in text, f"missing section {heading!r}"
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def _reference(name):
    return (EXECUTOR / "references" / name).read_text(encoding="utf-8")


def test_the_fix_diff_review_ends_every_subagent_run_after_the_last_fix_round():
    process = _flat(_section("## The Process"))
    assert (
        "then the failure-modes review; then the fix-diff review over the last fix round."
        in process
    )
    assert (
        '"Dispatch failure-modes reviewer subagent (bitranox:coding-failure-modes, reviewer side'
        ' only), then ONE fix subagent" -> "Dispatch one consistency reviewer over the last fix'
        " round's diff (Fix-Diff Review), then ONE fix subagent\""
    ) in process
    fix_diff = _flat(_section("## Fix-Diff Review"))
    assert (
        "**Every run in the subagent flow ends with one consistency reviewer over the diff of its"
        " last fix round.**"
    ) in fix_diff
    assert (
        "That small round ends the run: you check it as every fix round, and no reviewer reads it again."
        in fix_diff
    )
    assert "references/fix-diff-review.md" in fix_diff


def test_the_fix_diff_dispatch_reads_the_round_from_its_real_parent_with_the_consistency_skill():
    page = _flat(_reference("fix-diff-review.md"))
    assert "from its REAL parent, the commit the round's first fixer started from, to HEAD" in page
    assert "never `HEAD~1`" in page
    assert (
        'Load `bitranox:coding-consistency` and follow its section "When you review the change"'
        in page
    )
    consistency = (SKILLS_DIR / "coding-consistency" / "SKILL.md").read_text(encoding="utf-8")
    assert "\n## When you review the change\n" in consistency
    assert "when no round committed, skip it and say so in the final message" in page


def test_a_fix_that_does_not_hold_gets_one_retry_then_blocks_the_merge():
    section = _flat(_section("## A Fix That Does Not Hold"))
    assert (
        "dispatch the fixer ONCE more for those findings only, with what your check found"
        in section
    )
    assert "right after your check, before the next review, so a later review reads it" in section
    assert (
        "name each one in the final message as open and blocking the merge, and add it to the"
        " repo's `OPEN-WORK.md` backlog"
    ) in section
    assert "Never a third attempt, and never a silent end." in section
    prompts = _flat(_reference("reviewer-prompts.md"))
    assert "gets ONE retry dispatch with what you found" in prompts


def test_a_controller_rerun_settles_a_missing_gate_line_but_a_red_one_needs_its_cause():
    status = _flat(_section("## Handling Implementer Status"))
    assert "Your own green re-run settles a MISSING gate line." in status
    assert "After a RED line it counts only once you have named why the two runs differ" in status
    assert "A difference you cannot name sends the task back, with the red output" in status
    assert "`gate checked, red explained: <cause>`" in status


def test_the_dedicated_reviewers_get_the_decisions_but_not_the_progress_ledger():
    dedicated = _flat(_section("## Dedicated Skill Reviews"))
    for name in (
        "`USER-DECISIONS.jsonl`",
        "`.bitranox/sdd/decisions.md`",
        "`EXECUTION-USER-REVIEW.md`",
    ):
        assert name in dedicated
    assert "Not the progress ledger" in dedicated


def test_parallel_and_attended_runs_keep_the_dedicated_reviews_of_quality_mode():
    parallel = _flat(_section("## Parallel Execution (an option)"))
    assert "parallel tasks change how the tasks run, never which end reviews run" in parallel
    attended = _flat(_section("## Attended Mode"))
    assert (
        "When quality mode was named (by your partner, or by the plan's header), dispatch the four"
        ' reviewers of "Dedicated Skill Reviews"'
    ) in attended
    choose = _flat(_section("## Choose a Mode"))
    assert "runs the dedicated skill reviews when quality mode was named" in choose
    assert "ends with the end reviews of its mode" in choose


def test_a_major_feature_task_of_a_plan_run_gets_no_review_of_its_own():
    text = _flat((REQUESTING / "SKILL.md").read_text(encoding="utf-8"))
    assert (
        "After completing a major feature, except a task of a plan run with subagents: the end"
        " reviews cover it"
    ) in text
    assert "- After completing major feature " not in text
