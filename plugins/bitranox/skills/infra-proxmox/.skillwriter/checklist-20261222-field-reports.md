# skill-writer checklist - infra-proxmox (2026-12-22, field reports)

- [x] Change: the Snapshot/backup row names the characters a snapshot name may hold.
- [x] Decisions: none - the row states a fact of PVE, no rule of the skill was dropped
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] The rule is read from the PVE source (`pve-snapshot-name`: format `pve-configid`, at most
      40 characters); not run on a host.
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
