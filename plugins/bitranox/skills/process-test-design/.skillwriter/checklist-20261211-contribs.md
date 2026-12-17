# skill-writer checklist - process-test-design (2026-12-11, contribs)

- [x] Change: references/silent-test-defeaters.md gains five entries: a killed child is gone
      when its OWNER says so (pid reuse on Windows, `os.kill(pid, 0)` is CTRL_C_EVENT there, read
      the owner before a kill-on-close cleanup); a property framework's per-example deadline
      times one-time work (one conftest profile with `deadline=None`); a refusal test on a machine
      with the real tool empties PATH and points a configured path away; a hang guard for a
      child-process client covers its interpreter start; the rare-flake A/B logs each run's
      margin to the threshold. SKILL.md: one pointer sentence in the roomy-budget bullet and new
      trigger phrases in the references pointer; the reference intro carries the same triggers.
- [x] Entries: E008, E012, E047, E054, E088 (E087 dropped as covered).
- [x] Decisions: none - additions in the reference page; no ledger rule touched.
- [x] Verified: Hypothesis deadline measured here, 3 runs per arm with a 350 ms one-time cost:
      without the profile 3 of 3 failed with FlakyFailure/DeadlineExceeded, with the conftest
      profile 3 of 3 passed. The pid-reuse, PATH and hang-guard figures are the entries' own
      measurements, quoted as such. SKILL.md grew by under 500 characters (detail moved to the
      reference). Clock choice (user vs thread CPU) not touched. `skill_decisions.py check`: 0.
- [x] GREEN probe (haiku, text only): pid_exists flake -> "Delete the pid_exists assertion ...
      Read the job's active-process count before teardown closes the handle"; Hypothesis ->
      "register and load a profile once in the conftest ... Do not add @settings(deadline=None)";
      docker refusal -> empty PATH, assert which is None, and point DOCKER_BIN at a missing file;
      fake server -> "Raise the timeout to tens of seconds ... End the passing run when the
      expected number of connections has been accepted". Applied all new rules.
