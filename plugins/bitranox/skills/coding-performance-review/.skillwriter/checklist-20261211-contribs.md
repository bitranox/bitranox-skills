# skill-writer checklist - coding-performance-review (2026-12-11, contribs)

- [x] Change: step 13 (peak memory) adds per-input-shape bounds: two sizes of one shape bound
      one shape; list the shapes with the most items per byte and bound each, proven RED.
- [x] Entries: E227.
- [x] Decisions: none - consistent with d-20261115-852ad89d (reset high-water mark) and the
      interleaving rules; no ledger rule touched.
- [x] Verified: measured here with tracemalloc, `str.split` peak 4.3 bytes per input byte on
      one-character words against 1.0 on 1,000-character words of the same size; the entry's own
      parser figures name a private project and were not copied. Skill tests 23 passed;
      `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): long-word-only memory test -> "not proven ... 'Two sizes of
      ONE shape bound one shape only'", add many tiny items, one huge item, nesting, each RED on
      the old code. Applied the rule.
