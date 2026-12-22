# Review checklist - the packed runner's verbose switch (2026-12-22)

Change: `references/pack-runner.md` names `-PwshPyVerbose` / `--pwshpy-verbose`, and that an elevated
run prints one line with the number of `PATH` directories left off uv's `PATH` without it.
Twin: pwshpy `skills/using-pwsh/references/pack-runner.md`, the same text.

- [x] Decisions: none - the text documents what pwshpy does; no rule of the skill was dropped.
- [x] Ledger read (`skill_decisions.py show coding-python-pwshpy`): no entries.
- [x] RED (text-only probe on the old paragraph, haiku): asked which
      command line names the directories left off, both questions (`.ps1`, `.sh`) got NOT STATED.
- [x] GREEN (the same questions on the new paragraph, haiku): both named
      the right switch, `-PwshPyVerbose` and `--pwshpy-verbose`, quoting the new sentence.
- [x] The behaviour is covered by pwshpy's runner tests for both runners: the one line with the
      number, the per-directory lines with the switch, the switch passed on by the elevated relaunch.
- [x] SKILL.md unchanged; it already routes packed-runner questions to this page.
- [x] ASCII only; no line over 100 columns; present tense, no host names or private paths.
