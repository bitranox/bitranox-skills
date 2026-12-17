# Checklist: net-firewall-pfsense - contribution batch 2026-12-11

- [x] Change: Trap "The console shell is tcsh, not sh"; two diagnose rows; new
      references/vm-install-and-migration.md (installer, ISO hand-off of secret files, bare-metal to
      VM with the old MACs, leases not in config.xml, tailscaled restart).
- [x] Entries: E175, E177, E179, E180, E181
- [x] Decisions: none - additions only; rejected d-20261121-3f7e19df and d-20261203-4ce3e57b are
      about shaper fractions and dns list, untouched
- [x] Verified:
  - genisoimage -r builds the ISO: run locally. pfsense.py sends only `php` with stdin
    (scripts/pfsense.py line 1194), so the tcsh note scopes itself to typed commands.
  - tests/test_pfsense.py and tests/test_pfsense_cutover_verbs.py (they read SKILL.md): 336 passed.
  - Installer behaviour, external config loader hash, HMP CD swap refusal, MAC reuse and the
    lease-table gap: inherited, not re-run. No real host name, address, MAC or VM id was copied.
- [x] GREEN probe (haiku, text-only): Applied: `>& file` on the console, leases checked before the
      cut-over, ISO hand-off with a sha256 check. Gaps fixed: `|&` for piping both streams, and the
      reservation now keeps the address the host holds (shrinking the pool first).
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check net-firewall-pfsense`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
