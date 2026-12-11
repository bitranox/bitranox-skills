# Checklist: net-tailscale - contribution batch 2026-12-11

- [x] Change: Paragraph: replacing the NAT or firewall in front of running nodes silently kills
      their control connection; restart tailscaled on each node once the new firewall carries the
      traffic.
- [x] Entries: E176
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - Offline status, map long-poll timeouts and the ~10 s recovery after restart: inherited, not
    re-run.
- [x] GREEN probe (haiku, text-only): Applied: planned the restart per node and acted instead of
      waiting. Gap: ordering against the swap was unstated; fixed ("run once the new firewall
      carries the traffic").
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check net-tailscale`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
