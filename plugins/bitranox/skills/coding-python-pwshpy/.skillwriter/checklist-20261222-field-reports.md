# skill-writer checklist - coding-python-pwshpy (2026-12-22, field reports)

- [x] Change: SKILL.md: `pwshpy pack --elevate`; references/pack-runner.md: the argument limit
      under 5.1, no key prompt in an elevated run, exit code 77.
- [x] Decisions: none - the text documents what pwshpy does; no rule of the skill was dropped
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] Run on pwshpy 1.25.0 (Linux): `pack --elevate --json` prints `"elevate":true`. The runner's
      one argument variable, the unredirected stdin of the elevated child and the 1223 check were
      read in its source; the 5.1 limit is in the .NET documentation. Nothing was run on Windows.
- [x] Twin: the same text in the tool repo's copy.
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
