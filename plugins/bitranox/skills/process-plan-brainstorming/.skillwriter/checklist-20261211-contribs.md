# checklist - edit: options backed by evidence, earlier decided designs, ignored design docs

Every option put to the user names the evidence its premise rests on or says "unverified" (code
behaviour quoted by `file:line`, recorded incidents mapped onto the cases, the measured method
named with untried methods listed as "unmeasured", a prior-art default justified for this project
or dropped), an overturned option is asked again and recorded as superseding, a reply removing
one reason of a recommendation has the other reasons checked before switching, the first question
is built on an earlier decided design found in the backlog or `docs/plans/`, and the design doc
is committed only after `git check-ignore`.

Entries: E015, E029, E039, E040, E041, E190, E197 (E015, E029, E190 and E197 merged into the one
"Back every option with the evidence" rule).

- [x] Decisions: none - rules added, no recorded decision reversed or alternative rejected

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit; no
      entry touches these rules.
- [x] Text probe (haiku, baseline-probe) on the pre-edit text with six scenarios (backlog design,
      unread code premise, prior-art default, measured method, a removed reason, committing the
      design doc): every scenario answered NONE for a governing line; the answers it gave came
      from its own judgement or from outside the excerpt.

## GREEN

- [x] Same probe on the edited text, eight scenarios (adds incident mapping and an overturned
      option), haiku: each answer quotes the new line, e.g. "Back every option with the evidence
      its premise rests on, or write 'unverified' into the option itself", "map every recorded
      incident ... onto those cases", "list a method nobody tried as an option of its own, marked
      'unmeasured'", "what peers do is not a requirement", "list its other reasons and check each
      still holds before switching", "after `git check-ignore -q <path>`".
- [x] `git check-ignore -q` exit codes run in a scratch repo: 0 for an ignored path, 1 for a
      tracked one, as the text says.

## REFACTOR

- [x] Declined gap: where the superseding answer is recorded (the project's own decision log; the
      skill names none on purpose).
- [x] Declined gap: a backlog design conflicting with `docs/plans/` (judgement left open).
- [x] Declined gap: a review arriving after approval - covered by "When a later review overturns
      a chosen option, ask it again with the evidence".
- [x] Added lines: none over 100 columns, ASCII only; `skill_decisions.py check` 0 findings;
      on-invoke size 2.7k before, 3.5k after; `test_plan_design_skills_text.py` passes.
