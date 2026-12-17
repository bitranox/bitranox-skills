# Checklist: infra-windows-servicing - contribution batch 2026-12-11

- [x] Change: False-signals row for ResultCode 0 with 0x80240016 (USO installing); paragraph on a
      second TrustedInstaller restart and capping consecutive ssh failures.
- [x] Entries: E119, E120
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - WU_E_INSTALL_NOT_ALLOWED = 0x80240016: checked against the documented WUA error table.
  - Concurrent USO install and the second TrustedInstaller restart (event 1074), the 5400 s waiter
    and the cap of 6: inherited, not re-run.
- [x] GREEN probe (haiku, text-only): Applied: retried the pass instead of DISM; counted consecutive
      ssh failures with a cap of 6. Quote: "retry the pass unchanged".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check infra-windows-servicing`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
