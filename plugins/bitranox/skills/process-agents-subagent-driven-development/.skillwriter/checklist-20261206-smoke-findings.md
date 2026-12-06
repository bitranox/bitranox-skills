# checklist - edit: reviewers read-only, severity rubric pasted into each rating dispatch

Source: a report-only `bitranox:coding-full-review` run over 17a7d92d (the rubric move) found
1 Important and 8 Minor defects in this skill's reviewer text; user decision 2026-12-06: "yes, fix
them".

Decisions: d-20261206-0c21ed6d, d-20261206-59c69fac, d-20261206-2693261d

## RED (text at 12.1.0)

- [x] `skill_decisions.py show <skill> --kind rejected,removed --full` read; no entry touches the
      reviewer read-only rule or the rubric's delivery.
- [x] Probe, five questions with quote-back (SKILL.md reviewer sections, final-review.md,
      reviewer-prompts.md), opus and haiku: Q1 where the final reviewer's probe files go and
      whether it stays read-only: NONE on both. Q2 how it opens the rubric: a relative link,
      not among its inputs, on both. Q3 where the pre-flight "review rubric" is defined: NONE.
      Q4 the dedicated reviewers' scale: not passed to them. Q5 who receives "Acknowledge what
      was done well": no addressee (haiku), no delivery (both).

## GREEN

- [x] Same probe on the new text, opus and haiku: Q1 quotes final-review.md instruction 5 and
      the SKILL.md paragraph; Q2 quotes the paste paragraph; Q3 and Q4 quote "the severity
      rubric (the "Severity rubric" section of" and "on the severity rubric pasted into the
      dispatch"; Q5 reports the sentence is gone.
- [x] Tests: test_plan_executor_modes_text.py gains three tests (rubric definitions inside the
      sliced section, rubric delivery at every rater, read-only rule in SKILL.md and
      final-review.md); all three fail on the 12.1.0 text and pass on the new one (36 passed
      with test_full_review_skill_text.py).

## REFACTOR

- [x] GREEN gap closed: instruction 5 and the paste paragraph had landed between instructions 3
      and 4; moved after 4. Re-probe on the final text (Q5 asks the order) reads 1-5 in order
      with the rubric below them, opus and haiku.
- [x] GREEN gap closed: instruction 3 names the pasted rubric; the `mutation_arm` clause says it
      restores the file, so the end status check holds.
- [x] Instruction counts: the SKILL.md stub and the Reference Files row say five.
- [x] Declined, pre-existing and not ruled on by the user: a plan-mandated defect only an exotic
      path reaches gets Important by the plan-mandated paragraph and Minor by the reach paragraph;
      "Critical" has no definition of its own; where a real service instance for the concurrency
      check runs. Each changes what a reviewer rates or may start, so each is a question for the
      user, not a text fix in this change.
- [x] Width and fence check over the added prose lines: nothing over 100 columns.
