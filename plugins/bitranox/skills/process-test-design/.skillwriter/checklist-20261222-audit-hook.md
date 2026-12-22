# skill-writer checklist - process-test-design (2026-12-22, audit hook)

- [x] Change: references/silent-test-defeaters.md gains the entry "Observe or interrupt a stdlib
      call inside real code with an audit hook" (reading a file's mode at the `os.chmod` event,
      a temp file's ACL at the source `open`, raising on one `os.mkdir` to fail a real loop
      part-way, a typed example hook, and bullets on removal, gating, umask, re-entry, narrowing
      `args[0]` and proving the hook fires). SKILL.md: one sentence in the "Avoid monkeypatching"
      bullet pointing at the entry, and a trigger sentence in the references pointer; the
      reference intro carries the same trigger.
- [x] Decisions: d-20261222-477b935d
- [x] RED (headless claude -p, text only, haiku and opus, SKILL.md plus the reference page):
      both tiers answered NOT STATED to all four questions (intermediate mode during
      `shutil.copy2`, failing the third `mkdir` of a loop, removing or gating an audit hook, a
      hook that runs `icacls`).
- [x] Every snippet executed before GREEN: the example hook ran on Python 3.10 and 3.14
      (`0o666` read at the `os.chmod` event of `shutil.copy2` under umask 0, final `0o600`;
      the interrupt on the third of five `mkdir` calls left two made) and passed
      `pyright --pythonversion 3.10` in strict mode with 0 errors. Measured besides: no
      `sys.removeaudithook` exists; a hook running a subprocess sees `subprocess.Popen` and
      `_posixsubprocess.fork_exec`, and without a busy flag re-entered itself to depth 5 (1 with
      the flag); `os.lstat`, `os.stat` and `os.path.exists` raise no audit event; `os.open`
      raises `open` with the path.
- [x] GREEN, round 1 (haiku and opus, six questions): every answer a direct quote of the new
      entry. Skill gaps worked: "seam" used two ways (closed: reference now says "nothing
      patched and nothing injected", SKILL.md "no injected collaborator"); third directory in
      prose vs a path in code (closed: "a path the test names"); state reset (closed);
      `lstat` inside the hook (closed: no audit event, measured); bytes paths and descriptors
      (closed); a fix that removes the watched call (closed in round 2).
- [x] GREEN, round 2 (haiku and opus, six questions on the touched text): all quoted. Gaps
      closed: the ACL case names its event (the source `open` after the temp exists); reset at
      the start of the window, not in the `finally`, which would empty `modes` before the
      assertion (round 3); `all(...)` passes an empty list, so it goes with the end state.
- [x] GREEN, round 3 (haiku and opus, the two last fixes): both quoted
      "Clearing `modes` in the `finally` would empty it before the assertion reads it." and the
      `all(...)` sentence; the one new gap ("end state" undefined) closed with "the file's final
      mode".
- [x] Declined gaps: busy-flag code and `icacls` output parsing (Windows-specific detail the
      reader writes for their own ACL reader; the entry states the mechanism); widening
      `_as_path` for bytes (a one-line change the bullet names); thread safety of the
      process-wide hook (the example matches by target path, so events from other threads on
      other paths are ignored, line `if event == "os.chmod" and path == _Watch.target`); where
      the RED arm lives (owned by process-test-driven-development).
- [x] Fix-round checks: no added line over 100 columns, fences balanced, no non-ASCII.
- [x] `skill_decisions.py check process-test-design`: 0 findings.
