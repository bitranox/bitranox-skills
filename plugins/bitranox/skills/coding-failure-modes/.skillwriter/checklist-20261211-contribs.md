# skill-writer checklist - coding-failure-modes (2026-12-11, contribs)

- [x] Change: two more hidden-axis notes (axis 6 includes a kill by a default-action signal;
      axis 10 includes who can read the output); review step 1 tables first the behaviours that
      write, delete, send or run unattended on a large change; rating step adds a dispatch-named
      scale, a spec-pinned variant (no code finding, a question for the owner), a disclosed
      ASSUMED row versus a bare "known, Low", and an OS variant rated "read, not run".
- [x] Entries: E153.
- [x] Decisions: none - still ten axes and four verdicts (d-20261126-d976e7db, caa66970 hold).
- [x] Verified: measured here - SIGTERM and SIGHUP end a Python child without running its
      `finally` (SIGINT control did run it); a file copied from a 0600 source under umask 022
      comes out 0644. hooks/tests/test_failure_modes_skill_text.py passed;
      `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): 0600 backup -> finding on axis 10, rated on the dispatched
      scale; "known, Low" -> "a row like any other, rated by you ... marked 'read, not run'";
      spec-pinned SIGTERM leftover -> "No finding against the code ... a question for the spec's
      owner"; 40 behaviours -> table the write/delete/send/unattended ones first and name the
      rest. Applied all new rules.
