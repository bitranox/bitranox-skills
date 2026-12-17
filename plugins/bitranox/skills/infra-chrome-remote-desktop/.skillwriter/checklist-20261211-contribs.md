# Checklist: infra-chrome-remote-desktop - contribution batch 2026-12-11

- [x] Change: Symptom row and section "Restart after a start-time race": the unguarded
      process.name() in display_manager_is_gdm(), and a systemd drop-in with Restart=on-failure plus
      a start limit; journalctl --directory for a stopped container's journal.
- [x] Entries: E006
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - Unguarded `process.name()` in the start script: read in package 151.0.7922.13.
  - Shipped unit restarts only on exit 41 (RestartForceExitStatus=41): read in the same package.
  - The ~10 s busy-boot timing: inherited, not re-run.
- [x] GREEN probe (haiku, text-only): Applied: refused patching the vendor script and added the
      drop-in. Quote: "Do not patch the vendor script, a package update overwrites it. Add a drop-in
      instead".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check infra-chrome-remote-desktop`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
