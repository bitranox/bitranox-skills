# skill-writer checklist - coding-python-layered-config (2026-12-22, field reports)

- [x] Change: the admin-only reader `read_file_layers` before "Redaction helpers".
- [x] Decisions: d-20261222-581b6be6
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] The documented call was run on lib_layered_config 9.2.1: with a moved root variable, an env
      override, a `.env` and a user file all set, it returned the value below `system_root`; with
      `Layer.USER` in `layers=` it returned the user file's value; `read_config` on the same
      setup returned the env value (control).
- [x] Twin: the same text in the tool repo's copy; `repo-gate.py --mirrors` reports the pair in
      sync.
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
