# skill-writer checklist - coding-bash-clean-architecture (2026-12-22, field reports)

- [x] Change: the EXIT trap reads script-level variables: a house rule in SKILL.md, the
      script-mode template and its rules, a comment in the canonical example.
- [x] Decisions: d-20261222-81219fbc
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] Run on bash 5.3.9: a `local` of `main` in the trap (success, `set -e` failure, without `set
      -u`, explicit `exit` in `main`) and the script-level form.
- [x] The changed script-mode template was extracted and run: exit code 0, no directory left;
      `bash -n` and shellcheck report nothing new.
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
