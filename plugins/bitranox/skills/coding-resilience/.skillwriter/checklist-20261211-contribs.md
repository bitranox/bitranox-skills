# skill-writer checklist - coding-resilience (2026-12-11, contribs)

- [x] Change: new pattern "A client timeout ends the WAIT, not the work": a timed-out call to a
      server, pool job or child that keeps working has an UNKNOWN outcome; re-read the state
      before retrying a non-idempotent call, report "outcome unknown" when it cannot be read.
- [x] Entries: E163.
- [x] Decisions: none - no ledger rule touched.
- [x] Verified: measured here that `subprocess.run(..., timeout=1)` raises TimeoutExpired while
      the grandchild of `sh -c "sleep & wait"` keeps running; the text names no project.
      `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): start_vm timeout -> "should not retry on the timeout alone
      ... re-read the VM's state"; status unreachable -> "an 'outcome unknown' report ... not a
      retry"; review comment -> "The timeout protects the caller's time, not the system's state".
      Applied the rule.
