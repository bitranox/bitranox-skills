# checklist - edit: two executor modes (quality, cheap), writer skills, lens review

Replaces the single-mode flow with quality (per-task review) and cheap (none), both with the lens
review of the plan, the eight writer skills, the 11-lens final review with one fix round, and the
failure-modes review. Parallel waves become an opt-in option. Attended Mode is unchanged.

Decisions: d-20261129-b3b5ec08, d-20261129-401588d8, d-20261129-094c9b51, d-20261129-ec4d6892, d-20261129-d2083593

## RED

- [x] Modes A/B 2026-11-28 (shipped flow, cheap arm, quality arm on one real plan) is the
      baseline; the frozen inputs are the cheap arm's flow and the quality arm's 11 hunks.
- [x] `skill_decisions.py show` read before the first edit; no live rule anchor removed
      (`check` 0 findings after every edit).

## GREEN

- [x] Walkthrough probe, opus and haiku, seven questions over SKILL.md plus
      references/final-review.md: both tiers answered all seven as the text intends (dispatch
      order per mode, cheap-mode step after DONE, skill skips per task, default mode, one fix
      round, what waves change, the per-task reviewer's skills).
- [x] Text test `test_plan_executor_modes_text.py` (14 cases); two mutations (a writer skill
      removed, a lens renumbered) each turned it red through `mutation_arm.py`.
- [x] Token load measured by `claude -p` request usage against a repeated empty baseline: the
      generic writer set adds about 52.5k tokens per implementer, about 103.5k with the Python
      companions, about 80k with the Rust ones (opus and haiku agree within 700).

## REFACTOR

- [x] Probe gaps closed: the DONE paragraph points cheap mode at its own step, a cheap-mode
      ledger line, the final-review trigger for cheap mode, the resource and TDD skips defined,
      lens-review questions joined to the pre-flight batch, the wave dependency test aligned with
      Park and Carry On.
- [x] Declined: a fixer model tier in this change (the general tier rule already covers it);
      a live dry dispatch of a two-task plan (logged as a deviation: the walkthrough probe tests
      the same text without a paid run).
- [x] `test_plan_executor_failure_modes_review_text.py` follows the renamed final-review node.
