# skill-writer checklist - coding-consistency (2026-12-11, contribs)

- [x] Change: pairing 4 gains "a literal that equals the held value TODAY" (configured value:
      DISAGREE with the held value changed as the input; code-edit constant: AGREE plus a
      suspicion); source 6 covers help text, CHANGELOG and prose that still describes a departed
      point; four cases the verdicts left open (a split row, a sound departure its sibling does not
      follow, a condition that ADDS output, a spec rule a library makes impossible); a
      dispatch-named scale (the full review's Severity rubric) replaces high/medium/low.
- [x] Entries: E146 (narrowed), E151 (router part), E152.
- [x] Decisions: none - no new verdict name (the library case maps onto DEPARTED (sound) or
      DISAGREE); no ledger rule touched.
- [x] Verified: hooks/tests/test_consistency_skill_family_text.py passed; the E146 part about a
      recorded user decision overriding a ruling is not applied (left for the user).
      `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): `--help` "16M" vs configured max_bytes -> DISAGREE with
      max_bytes set to 32 MiB; sibling writer -> "Row A ... DEPARTED (sound) ... Row B ...
      pairing-1 row of its own"; no-cache warning -> "ADDED (unsound)"; library case -> "DEPARTED
      (sound), with the row naming the library". It asked which "three levels above" are meant:
      the real text lists high, medium and low directly above the new sentence, so no change.
