# skill-writer checklist - coding-consistency (2026-12-23, an earlier owner decision against a later spec)

User decision of 2026-12-14: where a change follows a recorded decision of the spec's owner that
the later spec narrowed, the review neither calls it a defect nor accepts it. It lists the change
under "departures for the owner's decision" with both statements and their dates, and the author
states it the same way.

Decisions: d-20261222-81c07bb4

- [x] Step 0b: the ledger was read before the edit. No rejected or removed entry is reversed, and
      no live rule is superseded: the entry adds a case to rule 4 beside the fixed-point-departure
      rule of 2026-11-26, whose anchors are still in the text. `skill_decisions.py check
      coding-consistency`: 0 findings.
- [x] Not mirrored. The Python and Rust companions name none of the departure verdicts.
- [x] What changed: the exception in rule 4; the verdict `DEPARTED (owner)`; the heading of review
      step 3 and its paragraph on the owner's list; the rating sentence; one row of the
      rationalization table; the execution summary.
- [x] RED, opus and haiku, headless with no tools, 4 cases (owner decision stated, unrecorded request
      stated, the author's side, owner decision unstated and found by the reviewer): both tiers
      rated the owner-decision cases `DISAGREE`, high, listed as findings, the same as the
      unrecorded request. Both listed the missing rule as a gap.
- [x] GREEN, same 4 cases, opus and haiku, three runs on successive texts, the last after the final
      change of meaning (6 runs): owner decision `DEPARTED (owner)`, unrated, on the owner's list,
      the silent one also a missing note; the unrecorded request stays `DISAGREE` and a rated
      defect in every run (the over-trigger control).
- [x] CLOSED: the table row denied the exception; rule 4 promised a missing note only for a sound
      change; the author who follows the spec had no place for the disagreement (the hand-over, as a
      question); "not sound is `DISAGREE`" overlapped the new verdict.
- [x] DECLINED (the user has not ruled on it, the text stays silent): an added condition (rule 5)
      that rests on such a decision; a spec that names the earlier decision and replaces it; which
      side the author codes while the owner has not answered, and whether to wait for the answer.
- [x] DECLINED (judgement): how closely a change must match the decision to follow it, and how to
      confirm that a log entry is the owner's.
- [x] DECLINED (as on the earlier checklists): high against medium where both fit; the text already
      says to take the higher.
- [x] No commands or snippets added. No prose line over 100 columns, fences closed, ASCII only.
- [x] Description unchanged.
- [x] `hooks/tests/test_consistency_skill_family_text.py` pins the new rule; its two changed or new
      tests failed on the earlier text and pass on this one.
