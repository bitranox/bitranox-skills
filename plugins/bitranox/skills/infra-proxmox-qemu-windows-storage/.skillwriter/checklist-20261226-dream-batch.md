# infra-proxmox-qemu-windows-storage: StartOverride overrules Start=0

Rules added: a boot storage driver with `Start=0` can still be demand start through its
`StartOverride` subkey; how to see it, when to delete it, and how to check the delete.

Executed before GREEN:
- The commands were not run here. The behaviour rests on recorded measurements with the `pvscsi`
  driver, and the text says that `vioscsi` is untested.

Checked and not added: a resize making a thinned zvol thick again. libzfs re-adds the reservation
only when the old one equals the automatic value (`zfs_add_synthetic_resv`), so a volume with
`refreservation=none` keeps it.

Gaps declined:
- Reading the key on a guest that no longer boots, a value other than `3`, and a delete that
  does not take: no measured answer exists.
- "the last run before the move" read as the last planned session: the next clause covers it.
- A `Start` that is not 0: the paragraph is about `Start=0` only.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed and `check` reports no finding.
- [x] RED: coverage check of the pre-edit text (`git grep ... HEAD`): every added rule's key term
      has zero hits in the skill. A behavioural RED was replaced by this text check because the
      memory cascade on the authoring machine already teaches these lessons.
- [x] GREEN: application questions on `opus` (effort medium) with the edited text pasted inline, the
      dispatch ending in a `Skill gaps` section; every answer matched the text.
- [x] Every gap is closed or declined above.
- [x] The block was changed and probed again on `opus` in three further rounds; the last one read
      the text as it stands.
- [x] Width, fence, backtick, table cell and non-ASCII checks over the added lines printed nothing.
- [x] Every mechanism claim added was checked against its source, or is marked as measured or
      untested.
- [x] No session narrative, private path or history line was added.

- [x] Decisions: none - one reference fact, no alternative was weighed that a later edit could undo
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
