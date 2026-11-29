# checklist - coding-refactoring: test edits a refactor commit may make

The "changes no test assertion" bullet allowed test edits only for imports of a moved or renamed
name. It now also allows calls of a changed unpublished signature (expected values unchanged) and
moved `mock.patch` / `monkeypatch` targets; a deleted helper's own tests and their imports go in
the dead-code commit once its behaviour is pinned through its caller; the commit message names
each test edit or deletion. "An inline" joins the list of change kinds (six), and proof step 3
allows the collected ids to lose a deleted helper's tests. Matches references/refactoring-job.md,
"Judge the result".

Decisions: d-20261129-718fb45e

## RED

- [x] Probe, opus and haiku, given the router and the Python companion SKILL.md: three planned
      commits (move with a test import and a `mock.patch` string, a keyword-only signature
      change, inlining a helper that has its own unit test). Both tiers' Skill gaps named the
      conflict between the import-only rule and the companion's patch-target rule, and both said
      deleting the helper's own test was undecided. Opus: "Changed signatures have no clear rule
      for test edits."

## GREEN and fix rounds

- [x] GREEN, both tiers, same question: each answered from the new bullet. New gaps closed in the
      text: inlining was not a named kind (added, six kinds); the deleted helper's import line in
      a test (named); when the helper's test may go (after pinning through the caller, steps 1
      and 2); the companions' "collect-only identical" checks now allow the deleted helper's
      tests to be missing (Python and Rust companions, own checklists); "internal" signature was
      undefined (now "unpublished", the router's own published definition).
- [x] Final quote-back probe, opus and haiku, four questions (in-repo keyword-only change with a
      call inside an assert line, the same change in a released package, the deleted helper's
      test, the commit message): all four answered with a direct quote of the new text on both
      tiers (8 cells); question 2 answered "not allowed, report and ask" on both.

## Declined gaps

- [x] "Move in steps" versus "change every caller in the same commit" for an in-repo signature:
      covered, the router's published-interface paragraph says "change every caller in the same
      commit instead" inside one application.
- [x] No recipe for keeping a positional call working after a keyword-only change of a published
      function: a language-companion detail, and the router already sends a published break to
      the user.
- [x] Whether the package is published is not given in the scenario: a scenario gap, not a text
      gap; the text gives both branches.

## Checks

- [x] Added lines within 100 columns; no typographic tells; router at 1,892 words (cap raised to
      1,900 in test_refactoring_skill_family_text.py, which passes, 18 tests).
- [x] `skill_decisions.py check coding-refactoring`: 0 findings.
