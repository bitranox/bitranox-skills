# skill-writer checklist - coding-performance-review (20261204, arm separation)

Change: step 4 replaces "a difference smaller than the spread within one arm is noise" with a
non-overlap rule that leaves the faster arm's single slowest run out from five runs per arm.

- [x] Step 0b: `show --kind rejected,removed --full` read for all three skills; no entry
      covers the separation rule, so nothing is superseded.
- [x] Measured: every ordering of 2n exchangeable runs enumerated (python3): false "real" under
      pure noise for strict max<min 0.4% at 5 runs, leave-the-faster-arm's-slowest-run-out 2.4%
      at 5, 0.2% at 7, 20% at 3, quartiles 10.3% at 5. The user first chose quartiles, then,
      shown the 10.3%, chose the leave-one-out rule; below 5 runs the strict rule stays.
- [x] Template tests: 4 new tests in tests/test_profile_with_cache_template.py, RED on the old
      rule (3 failed), GREEN after; mutation_arm battery 4/4 KILLED (strict back, always leave
      one out, leave two out, also trim the slow arm).
- [x] RED (haiku, opus; old step 4 text; one stall in 5, two stalls in 5, one stall in 3): haiku
      NOISE/NOISE/NOISE, opus UNDECIDED x3 ("spread" undefined).
- [x] GREEN (haiku, opus; new text): REAL/NOISE/NOISE from both, quoting the leave-one-out
      clause. Gap raised by opus: whether exactly one run is left out at six or more (closed:
      "one run, however many there are").
- [x] Width check over the added lines: no line over 100 columns; no private host or path.

Decisions: d-20261204-0aad03f4, d-20261204-c44e1711
