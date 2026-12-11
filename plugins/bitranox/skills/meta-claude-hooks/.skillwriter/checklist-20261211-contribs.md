# skill-writer checklist - meta-claude-hooks (2026-12-11, contribs)

- [x] Change: the `Interrupt` hook event (v2.1.335+) documented across events, configuration,
      io-contract and authoring; bashEditDiff `createdFiles`/`deletedFiles`; event count 34 -> 35,
      stamp and baseline refreshed (`hookdoc_stamp.py stamp --write`, `baseline --write`), test
      fixtures (three sample docs and stamp-sample.json, regenerated with the tool) carry Interrupt.
      io-contract: what the reader sees per block form (exit 2 and PostToolUse/Stop JSON block are
      headed by the whole command; only a PreToolUse JSON deny shows the reason alone).
      configuration: `onFailure` on `mcp_tool` (2.1.328+, upstream hooks.md), unreadable answers,
      what an `input` template carries (enumerate keys by AST, `${tool_input}` whole object,
      absent field ""), a plugin's own resident server (scoped name, one process per session,
      fd 0/1 hygiene), a resident loopback `http` server as a guard with its debug markers.
      authoring: isolated plugin probe (`--safe-mode` skips `--plugin-dir` hooks), per-event
      outcome attachments, portable per-event timing, replays through hook processes drop
      commit/push/test-gate/release payloads. events: UserPromptSubmit timeout notice and onFailure.
- [x] Entries: E082, E084, E086, E089, E091, E092, E093, E094, E118.
- [x] Decisions: none - every change documents platform behaviour; no ledger rule touched.
- [x] Verified: upstream hooks.md fetched today (onFailure on mcp_tool from v2.1.328; transcript
      notice for a timed-out UserPromptSubmit hook; Interrupt section); `hookdoc_stamp.py coverage`
      complete (35 events, 85 required names), `selftest` all four fixtures as expected; the
      skill's tests 127 passed with the CI dependency set; a local transcript's `hook_cancelled`
      attachment read to confirm the field names (hookEvent, timedOut, durationMs, timeoutMs);
      `${tool_input}`, absent-field, concurrency and server-lifetime facts read from the repo's
      docs/plans/2026-12-05-mcp-tool-hook-spike.md measurements. The display forms (E086/E118),
      the http timing and the 185-call replay timeout are taken from the entries' live
      measurements, not re-run here. `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): moving to a JSON deny -> "the reason text must contain the
      guard's own name"; mcp_tool input missing tool_use_id -> "not safe ... the passing parity
      test proves nothing", add it, AST-enumerate, `onFailure: "block"` 2.1.328+; replay ->
      "Drop the git push payloads ... report how many events were dropped" and read every
      event's outcome attachments. Applied all new rules.
