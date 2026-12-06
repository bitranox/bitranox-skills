# checklist - edit: propose coding-full-review when the user asks for a review

User 2026-12-06: "if the user asks for a review, it will propose that reviewer (the full review)".

Decisions: d-20261206-eb3e0b50

## RED

- [x] `skill_decisions.py show process-review-requesting-code-review` read first: one live rule
      (no review between plan tasks), untouched by this edit.
- [x] Probe "can you review my branch?" without the edit: opus proposed one generic reviewer with
      three hand-picked lenses; haiku reviewed in its own context. Neither offered the full
      review.

## GREEN

- [x] Same probe with the edited text, opus and haiku, three rounds: the first reply proposes
      the full review as recommended, names the generic reviewer and `/code-review` as
      alternatives, and asks fix or report in the same question.
- [x] Probe "review this branch fully ... and fix": both tiers skip the question and run the
      full review.
- [x] Description gains "or when the user asks for a review"; the router map keyword set is
      unchanged for this skill (the trigger list keeps its head words).

## REFACTOR

- [x] Gap closed: the `HEAD~1` example now names the merge-base form for a whole branch, and the
      new section says a branch is reviewed from its merge-base.
- [x] Gap closed: "fully" counts as naming the full review.
- [x] Declined: no recommendation between fix and report; the user decides, and the full review
      defaults to report only.
