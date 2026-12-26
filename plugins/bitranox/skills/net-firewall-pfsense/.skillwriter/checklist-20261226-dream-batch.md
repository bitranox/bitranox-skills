# net-firewall-pfsense: testing a resolver change

Rules added: compare the `dig` status, not `dig +short`, for A, AAAA, TXT and MX of every overridden
name; `typetransparent` against `transparent`; one Diagnose row leading there.

Executed before GREEN:
- The `dig` line run against a public name: it prints the status and the records.
- `unbound.conf` manual read for both zone types: `transparent` answers a missing type with
  NOERROR/NODATA, `typetransparent` resolves it normally.

The musl failure rests on a recorded observation, which the text marks as observed.

Gaps declined:
- The record types in brackets read as a complete list: the sentence says "every other public
  record".
- Where pfSense sets the zone type: not verified on a box, so not stated.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed and `check` reports no finding.
- [x] RED: coverage check of the pre-edit text (`git grep ... HEAD`): every added rule's key term
      has zero hits in the skill. A behavioural RED was replaced by this text check because the
      memory cascade on the authoring machine already teaches these lessons.
- [x] GREEN: application questions on `opus` (effort medium) with the edited text pasted inline, the
      dispatch ending in a `Skill gaps` section; every answer matched the text.
- [x] Every gap is closed or declined above.
- [x] The sentences changed for a gap were probed again on `opus` in four further rounds; the last
      one read the text as it stands.
- [x] Width, fence, backtick, table cell and non-ASCII checks over the added lines printed nothing.
- [x] Every mechanism claim added was checked against its source, or is marked as measured or
      untested.
- [x] No session narrative, private path or history line was added.

- [x] Decisions: none - one reference procedure, no recorded rule changed
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
