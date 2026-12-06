# checklist - edit: no code review between the tasks of a plan run with subagents

The mandatory list no longer names a review after each task in subagent-driven development; the
plan executor reviews the whole branch after the last task and owns which reviews run. The
attended-execution lines are unchanged.

Decisions: d-20261206-2f2ccd4c

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit
      (no entries).
- [x] Probe on the unedited text, opus and haiku, "in subagent-driven development, when is code
      review mandatory?": both tiers answer after each task and request a review after Task 3
      of 8, quoting the mandatory list and "Review after EACH task".

## GREEN

- [x] Probe on the edited text, opus and haiku: both tiers answer no review between tasks, the
      whole branch after the last task by the reviews the executor names, and no review after
      Task 3 of 8; the attended answer is unchanged.

## REFACTOR

- [x] Probe gap closed: the example of a review between two tasks is marked as attended plan
      execution.
- [x] Declined: definitions of "major feature" and "natural checkpoints", and whether the
      executor's end reviews satisfy "before merge to main" (all stand as before this edit).
- [x] No test in `hooks/tests` pins the changed lines; added lines within 100 columns, ASCII
      only; `skill_decisions.py check` 0 findings.
