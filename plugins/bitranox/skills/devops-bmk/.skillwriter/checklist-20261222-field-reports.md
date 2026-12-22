# skill-writer checklist - devops-bmk (2026-12-22, field reports)

- [x] Change: three references pages: exit 78 without a table, the launcher name of a standalone
      build, a stopped gate and its Windows stage, early checks and the one-time release without
      own `rel` stages, an advisory with no fixed release.
- [x] Decisions: d-20261222-7be1f569, d-20261222-3d82227d, d-20261222-13c1d396, d-20261222-0b287284, d-20261222-abb5e02e, d-20261222-f5e1e106, d-20261222-5beb36d2
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] Run on bmk 3.40.2 in a scratch project with no remote: `build-exe` without a table exits
      78; an empty `[pipelines.rel]` table skips the project's own stage while the built-in
      `release` stage runs. `release` then refused for want of a `test-all` pass, so no tag was
      made and nothing was pushed.
- [x] Run on Nuitka 4.4.4 (Linux): the `is a module not a package` failure with a script named
      after the package in the launcher's folder, and a build that works without it.
- [x] Read, not run: that the audit and pytest share one batch, and that the ssh runner ends only
      the local ssh.
- [x] Twin: the same text in the tool repo's copy; `repo-gate.py --mirrors` reports the pair in
      sync.
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
