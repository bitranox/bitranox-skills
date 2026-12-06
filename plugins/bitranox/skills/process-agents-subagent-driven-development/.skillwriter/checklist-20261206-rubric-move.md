# checklist - edit: delete task-reviewer-prompt.md, move its severity rubric

User decision 2026-12-06 on backlog [46] case 1: delete the template, which no mode dispatches
since 12.0.0, and move its Calibration section, the only part still cited, into a "Severity
rubric" section of references/reviewer-prompts.md.

Decisions: d-20261206-341f1563, d-20261206-a3a2e60b, d-20261206-509c380e

## RED

- [x] `skill_decisions.py show` read before the first edit; the entry it supersedes is
      d-20261206-a456fc68 (template kept as the rubric's source).
- [x] The new test `test_the_severity_rubric_lives_in_reviewer_prompts_and_the_task_reviewer_template_is_gone`
      fails with the template restored from HEAD (1 failed).
- [x] No behaviour probe: the move changes no dispatched text and no mode; the rubric is
      reworded from "this task" to "the change" only, since no task reviewer reads it now.

## GREEN

- [x] The rubric text sits under `## Severity rubric` at the end of reviewer-prompts.md; the
      plan-mandated bullet there and final-review.md step 3 point at it.
- [x] SKILL.md's Prompt Templates list no longer names the template; the Reference Files row for
      reviewer-prompts.md names the severity rubric.
- [x] `grep -rn task-reviewer-prompt` over the skill finds only `.skillwriter/` history.
- [x] The plan-executor text tests pass (57).
