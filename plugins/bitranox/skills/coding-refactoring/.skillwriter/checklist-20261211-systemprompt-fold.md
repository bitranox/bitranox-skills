# Review: house size numbers, two gates (systemprompt fold)

Change: `references/refactoring-job.md` sets the fallback targets to 20 lines and nesting depth 2,
names cyclomatic complexity 10 (ruff `C90`) and 5 Python parameters (ruff `PLR0913`) as gates
because both bitranox templates select `C90` and `PLR`, and moves every command line (lizard,
pylint, clippy.toml) to the new numbers.

- Decisions: d-20261211-4b2eec24, d-20261211-690cb49a
- [x] Step 0b: the rejected entry d-20261129-13eb5540 (hard size gates) is superseded, not
      ignored: the new rejected entry keeps length, nesting, cognitive complexity and module
      length out of the gates and says why cyclomatic complexity and parameters left it.
- [x] Premise checked: both template pyproject files select `C90` and `PLR` with no mccabe or
      pylint section, so the defaults (max-complexity 10, max-args 5) apply.
- [x] RED test: `test_refactoring_skill_family_text.py` new cases fail on 12.7.1 (9 failed).
- [x] RED probe (12.7.1 text, opus and haiku): both answered that nothing fails the gate and
      quoted "Targets, never gates."
- [x] GREEN probe (edited text, opus and haiku): both named complexity 11 and six parameters as
      gate failures and quoted "Two numbers are gates: the bitranox templates select ruff `C90`".
- [x] Gaps: "PLR0913 or PLR0917" declined (the row names `max-args`, which counts every
      argument); "what if the project removed the settings" declined (the page already says a
      limit is the project's only when its config sets it).
- [x] Word budget: the page grew to 2048 words; `JOB_MAX_WORDS` raised to 2100 with the reason.
