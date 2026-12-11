# skill-writer checklist - coding-python-performance-review (2026-12-11, contribs)

- [x] Change: find_uncompiled_regex.py builds a witness run longer than the repeat's minimum
      count (`max(16, 2 * low + 2)` units), so `{40,}` no longer fails every start on length and
      reads as quadratic; an unbounded repeat with minimum above 256 is `shape not modelled`.
      SKILL.md and the module docstring say so; three new tests.
- [x] Entries: E013. False premise in the entry: the leading `\b` was not the cause; the 16-unit
      witness shorter than `{40,}` was (`{15,}`, `{16,}`, `{17,}` were also false-flagged, `{4,}`
      was not).
- [x] Decisions: none - a finder fix inside the documented method; no ledger rule touched.
- [x] Verified: the reported pattern grows linearly (about 8x time per 8x input); the new tests
      pass (168 in the file) and two of them fail on the unfixed finder (red copy in scratch),
      the control passes on both; skill tests and hooks/tests/test_quadratic_regex_starts.py
      passed. `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): `{40,}` not listed -> "judged and not flagged on that
      witness", not skipped; `{300,}` -> "unjudged ... must not treat that entry as clean".
      Read the new text as intended.
