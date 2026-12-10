# checklist - edit: a major-feature task of a plan run gets no review of its own

OPEN-WORK [46] case 6: the mandatory list says "After completing major feature" while the same
page says a plan run with subagents gets no review after a task. User decision 2026-12-10:
"No review between tasks (Recommended)".

Decisions: d-20261210-45fcfe4b

## RED (text at 12.3.1)

- [x] `skill_decisions.py show process-review-requesting-code-review --kind rejected,removed`
      read; nothing reversed.
- [x] Probe Q6 (task 3 of 9 is itself a major feature), opus and haiku: both answered no review,
      and both reported the two rules conflicting ("the general exception settles it only
      because it is unconditional"; "it conflicts in spirit with the mandatory list").

## GREEN

- [x] The mandatory line now reads "After completing a major feature, except a task of a plan
      run with subagents: the end reviews cover it". Re-probe, both tiers: "No. The end reviews
      cover it", quoting that line, with no conflict reported for the subagent case.
- [x] Test test_a_major_feature_task_of_a_plan_run_gets_no_review_of_its_own fails on the 12.3.1
      text and passes on the new one.

## REFACTOR

- [x] Found, out of scope: this page's "Attended plan execution: review after each task" against
      the executor's Attended Mode, where the partner's feedback replaces the task reviews;
      recorded as an OPEN-WORK item, not decided here.
