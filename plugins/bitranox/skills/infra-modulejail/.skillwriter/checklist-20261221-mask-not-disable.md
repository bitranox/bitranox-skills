# skill-writer checklist - infra-modulejail (2026-12-21, mask an unneeded service, not disable)

Change: the "Not every refusal is a module to keep" paragraph said the fix for a refusal from an
unneeded auto-installed service is "disabling that service". It now says to `systemctl mask` the
service AND any `.socket` of the same name, with the reason (a disabled service is still started
by its enabled socket).

Decisions: d-20261221-7f48e34e

- [x] Step 0b: `skill_decisions.py show infra-modulejail` read; d-20261202-a0bfd55a anchors the
      old sentence. The new rule entry supersedes it and carries the new anchor.
- [x] Claim checked against the system, not recall: `/lib/systemd/system/multipathd.socket` is its
      own unit with `WantedBy=sysinit.target`, and `multipathd.service` has no `Also=` line, so
      `systemctl disable multipathd.service` leaves the socket enabled. A fleet node that masks its
      unused SAN units reads `masked` for both units (`systemctl is-enabled`).
- [x] RED, old text, haiku and opus (excerpt plus scenario: dm_multipath refused, no SAN). Both
      answered mask, on their own judgement, and both listed the same gaps: the text says
      disabling, is silent on the socket unit, and never mentions masking. The haiku arm cited
      knowledge from outside the excerpt, so this RED is contaminated by the machine's memory;
      the shared text gap is the failing evidence, not the arms' actions.
- [x] GREEN, new text, haiku and opus (iscsid case the text does not name, socket present): both
      answered `systemctl mask iscsid.service iscsid.socket` and quoted the governing sentence and
      the reason verbatim. 2 tiers x 2 arms.
- [x] GREEN gaps, each declined:
  - stop a running unit too (`--now`): the triggering service failed when its module was refused,
    so nothing is running to stop.
  - why mask rather than disabling both units: the text states the measured reason only; a further
    reason would be an unmeasured claim.
  - how to verify: covered by the skill's loop, "repeat until the list is empty while the feature
    works" (SKILL.md, the paragraph above this one).
  - other unit types of the package, and making the mask lasting through a machine repo: outside
    this paragraph's scope.
- [x] Width check: no added line over 100 columns; no fence opened or closed.
- [x] The paragraph after the insertion point ("Worked example - a zram swap device") does not
      refer back to this sentence.
- [x] No version-history wording, no private address or path added.
