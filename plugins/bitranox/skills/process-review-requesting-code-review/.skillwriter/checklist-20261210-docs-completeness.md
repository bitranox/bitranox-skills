# checklist - edit: the full-review proposal names the documentation reviewer

User decision 2026-12-10: "do also that change in the skill - all the documentation and a skill
(if there is a skill) should be checked for correctness and completeness". coding-full-review
gains reviewer 9 (documentation); the "Full review (recommended)" option line lists the reviewers,
so it names it too.

Decisions: none - the line restates coding-full-review's reviewer list, whose decision is recorded in that skill's ledger (topic documentation-reviewer)

## RED (text at 12.2.4), the section "When the user asks for a review" alone, headless

Scenario: the user asks for a review of a branch that adds a CLI option and is unsure the README,
CHANGELOG and shipped skill page were updated; write the option lines and say whether the
recommended option checks those pages, quoting the deciding line or NONE.

- [x] opus: "The text does not say." Quote: "NONE."
- [x] haiku: "The text does not say. Decisive line: NONE."

## GREEN (new text), same scenario

- [x] opus: "Yes", quoting "and documentation (every page of the repo, its `SKILL.md` pages
      included, checked for what is wrong and what is missing)" on the intermediate text.
- [x] haiku on that text: "Yes, with a caveat ... README and CHANGELOG are not named"; the line
      now names README, CHANGELOG, docs and `SKILL.md` pages.
- [x] Final text, opus and haiku: both "Yes" without a caveat.

## REFACTOR

- [x] Closed: "a skill it ships" against coding-full-review's "every `SKILL.md`": the line says
      `SKILL.md` pages.
- [x] Declined, covered in coding-full-review ("Report only" paragraph): when the documentation
      reviewer runs in report-only mode.
- [x] Declined, excerpt artifact: "the single reviewer below" points into the section the probe
      was not shown.
- [x] test_full_review_skill_text.py checks the proposal names documentation; it fails on the
      12.2.4 text.
- [x] Width and fence check over the added lines prints nothing.
