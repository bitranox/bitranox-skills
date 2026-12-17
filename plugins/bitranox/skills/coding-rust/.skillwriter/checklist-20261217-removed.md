# skill-writer checklist - coding-rust (2026-12-17, removed)

This skill is removed by this change. Its rules moved to the Rust companions in the same
release: errors and type design to `coding-rust-data-architecture`, secrets to
`coding-rust-input-sanitization`, crate choices to `coding-rust-use-modern-libraries`, the
workspace build to `coding-rust-refactoring`. This file is the shipped receipt for the deletion
of the SKILL.md path; the work is recorded in the checklists of those skills.

Decisions: none - the skill kept no ledger; each moved rule is recorded in the ledger of the skill that now holds it

- [x] Every rule of the removed text lives in a companion (pinned by test_each_rule_of_the_retired_rust_skill_lives_in_a_companion).
- [x] The retired name is absent from every live file outside CHANGELOG, docs/plans and `.skillwriter` (pinned by test_no_live_file_names_a_retired_skill).
- [x] No alias: the 11.0.0 precedent; the triggers moved into the companions' descriptions.
- [x] Routing probe (descriptions of the seven `coding-rust-*` skills and `coding-input-sanitization`,
      opus and haiku): a token check with `==` loaded `coding-rust-input-sanitization`, two Options set
      together `coding-rust-data-architecture`, the image crate for JPEGs only
      `coding-rust-use-modern-libraries`. 6 of 6 cells.
