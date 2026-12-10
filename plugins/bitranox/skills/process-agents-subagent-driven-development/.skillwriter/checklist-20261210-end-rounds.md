# checklist - edit: fix-diff review, a fix that does not hold, gate re-run, end reviews per flow

Five cases of OPEN-WORK [46] that the 12.0.0 modes change left unruled, each settled by a user
decision: case 7 "Review the fix diff (Recommended)" (2026-12-07), case 2 "One retry, then report
(Recommended)", case 3 "Missing: yes; red: explain it (Recommended)", case 4 "Add the decisions
(Recommended)", case 5 "Both run them (Recommended)" (2026-12-10).

Decisions: d-20261210-1f78b055, d-20261210-6aff77ee, d-20261210-2f175ecf, d-20261210-83566c65, d-20261210-bff5cbd9, d-20261210-993c3868

## RED (text at 12.3.1, unchanged since 12.2.3)

- [x] `skill_decisions.py show <skill> --kind rejected,removed` read; no entry is reversed (the
      removed per-task review stays removed; the fix-diff review reads a fix round, not a task).
- [x] Probe, six questions with quote-back (SKILL.md, reviewer-prompts.md and
      process-review-requesting-code-review in full), opus and haiku. Q1 (who reads the last fix
      commits): "No reviewer reads that last fix round." Q2 (a fix that does not hold): NONE.
      Q3 (red gate line, green re-run): DONE "by implication", no cause required. Q4 (dedicated
      reviewer inputs): no USER-DECISIONS.jsonl, no decisions file. Q5 (parallel / attended in
      quality mode): parallel yes, attended "probably not ... the text never says explicitly".

## GREEN

- [x] Same probe on the new text, opus and haiku: Q1 quotes the fix-diff review's "after the last
      fix round of the run has committed, retry included"; Q2 quotes "dispatch the fixer ONCE
      more" and "open and blocking the merge"; Q3 quotes "After a RED line it counts only once
      you have named why the two runs differ"; Q4 lists the three decision files and "Not the
      progress ledger"; Q5 quotes "parallel tasks change how the tasks run, never which end
      reviews run" and Attended step 5.
- [x] Tests: new test_plan_executor_fix_rounds_text.py, 7 tests; all 7 fail on the 12.3.1 text
      (git archive of origin/master) and pass on the new one. The two older tests that pinned
      the failure-modes review as the last step now pin failure-modes -> fix-diff -> finish
      (51 passed with the other executor text tests).

## REFACTOR

- [x] GREEN gaps closed: the retry of an earlier round goes "right after your check, before the
      next review"; the fix-diff round's own retry is read by no reviewer (said); the package
      range runs from the round's first fixer's start to HEAD, retry included; a plan header
      naming quality mode counts for Attended Mode as for the subagent flow; the red-gate cause
      goes into the task's ledger line after `gate checked`; Attended Mode makes the fixes itself
      in place of the fix subagents the review sections name. Re-probe on the final text, both
      tiers: all six answers as in GREEN.
- [x] The fix-diff dispatch (which round, range, inputs, instructions) moved to
      references/fix-diff-review.md, listed in the Reference Files table, to limit growth:
      on-invoke 22.2k before, 25.4k after (already past 10k; splitting is OPEN-WORK [60]).
- [x] Argued, not asked: the fix-diff review runs in the subagent flow only, not in Attended
      Mode (the case 7 question named the two plan-executor modes; Attended Mode is not one).
      Ledger d-20261210-993c3868, tier argued.
- [x] Declined, pre-existing: whether the dedicated reviewers get the global-constraints block
      (reviewer-prompts.md says every reviewer gets it; the inputs list predates this change).
- [x] Declined, judgement: what the final message says about a retry that held; the merge
      wording in a "no human" run (the finding stays open and goes to OPEN-WORK.md either way).
- [x] Found, out of scope: process-review-requesting-code-review's "Attended plan execution:
      review after each task" against this skill's Attended Mode ("your partner's feedback takes
      the place of the task and final reviews"); recorded as an OPEN-WORK item.
- [x] Width check over the added prose lines: nothing over 100 columns; all ASCII.
