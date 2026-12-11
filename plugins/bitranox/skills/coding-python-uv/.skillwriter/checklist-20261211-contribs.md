# Checklist: coding-python-uv - contribution batch 2026-12-11

- [x] Change: 07: exemption flag form, when an upgrade retrofits a cooldown into the receipt, Git
      deps not held back, moving a tool to a newer Python; 05: per-file cutoff and updating uv
      itself under a cooldown; 10: the uvx lag after a release; SKILL.md: two routing rows.
- [x] Entries: E042, E044, E069, E166
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - uv 0.13.0: `uv tool upgrade --python 3.15 --managed-python` moves the tool, a second run prints
    Nothing to upgrade; measured in a scratch UV_TOOL_DIR.
  - uv 0.13.0: a no-op upgrade with --exclude-newer leaves the receipt unchanged (the entry said it
    retrofits; corrected); an upgrade that changes something writes it.
  - uv 0.13.0: `uv self update` ignores UV_EXCLUDE_NEWER, `uv pip compile` honours it; the snippet
    run with --dry-run.
  - Per-file sdist cutoff (E166 part 1) and Git deps not filtered (E044): inherited, not re-run.
  - The uvx lag right after a release (E166 part 2): inherited, not re-run.
- [x] GREEN probe (haiku, text-only): Applied all four scenarios: --python 3.15 --managed-python in
      the launcher, install --force to retrofit, the compile-then-self-update script, wait and retry
      after a release. Quote: "An upgrade that prints `Nothing to upgrade` leaves the receipt as it
      was, so retrofit with `uv tool install --force`".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check coding-python-uv`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
