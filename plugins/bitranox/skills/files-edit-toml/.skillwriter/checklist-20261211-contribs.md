# Checklist: files-edit-toml - contribution batch 2026-12-11

- [x] Change: tomlkit reference: OutOfOrderTableProxy has no .add(), use item assignment, then fix
      the missing blank line; SKILL.md pointer sentence extended.
- [x] Entries: E235
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - tomlkit 0.15.3: .add() raises AttributeError on the proxy; item assignment works and lands after
    the first [tool.*] table with no blank line: run locally.
- [x] GREEN probe (haiku, text-only): Applied: replaced .add() with item assignment and read the
      diff for the blank line. Quote: "Add the sub-table by item assignment".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check files-edit-toml`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
