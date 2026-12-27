# infra-windows-servicing: idle test, elevation over ssh, three new traps

Rules added: the 0-byte payload of a superseded component, `DirtyBitSet` instead of `fsutil dirty`
in a script, WinRE after two resets or reboots within two minutes of boot completion. Corrected: an
administrator's ssh session is elevated (the page said both), and servicing idle is "no CPU and no
`CBS.log` growth", not "no `TiWorker` process".

Executed before GREEN:
- Microsoft's WinRE technical reference read for the boot rule: it lists two consecutive unexpected
  shutdowns and, separately, two consecutive reboots.
- The `Win32_Volume` class page read for `DirtyBitSet`.
- The idle rule compared with the other `TiWorker` passages of the skill: the one under
  "Durations: measure, do not quote" already reads CPU growth, so both use the same signal.

Claims that rest on recorded measurements: high integrity over ssh, the idle `TiWorker` figures, the
`fsutil` exit code, and the 0-byte payload, which the text calls one observed case.

Gaps declined:
- Ownership and ACLs for writing the payload: the recorded case does not say how access was gained.
- One quiet 30 s pair against several: no measured value exists, and the text says to re-sample.
- "power it off cleanly" read as a reboot: the same item names reboots as unsafe.
- How to repair a snapshot: depends on the hypervisor.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed and `check` reports no finding.
- [x] RED: coverage check of the pre-edit text (`git grep ... HEAD`): every added rule's key term
      has zero hits in the skill. A behavioural RED was replaced by this text check because the
      memory cascade on the authoring machine already teaches these lessons.
- [x] GREEN: application questions on `opus` (effort medium) with the edited text pasted inline, the
      dispatch ending in a `Skill gaps` section; every answer matched the text.
- [x] Every gap is closed or declined above.
- [x] The sentences changed for a gap were probed again on `opus` in two further rounds; after the
      last one only line breaks changed.
- [x] Width, fence, backtick, table cell and non-ASCII checks over the added lines printed nothing.
- [x] Every mechanism claim added was checked against its source, or is marked as measured or
      untested.
- [x] No session narrative, private path or history line was added.

- [x] Decisions: none - reference facts and two corrections, no recorded rule changed
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
