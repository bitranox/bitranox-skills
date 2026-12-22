# skill-writer checklist - process-plan-writing-plans (2026-12-22, field reports)

- [x] Change: SKILL.md Self-Review items 5, 9, 16 and 17; references/proving-the-plan.md: gate
      churn in the replay, twin edits in one step.
- [x] Decisions: d-20261222-51c9821e, d-20261222-62a2dc97, d-20261222-e30a8ce4, d-20261222-3b1ab01c, d-20261222-5b049577, d-20261222-0cf2e4f0
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] Run on ruff 0.17.8: `format --check` on a plan file passes with a bare `<!-- fmt:off -->`,
      and fails without it or with extra text in the comment.
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
