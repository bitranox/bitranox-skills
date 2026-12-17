# Review: coding-rust-performance-review (plan 43, the spawn_blocking row)

Change: one sentence in the "Blocking calls in async code" row: a running `spawn_blocking` closure
cannot be cancelled, with a pointer to coding-rust-resilience. The other rows differ in padding only.

- Decisions: d-20261217-0925db87
- [x] Step 0b: ledger read; no rejected entry is touched and the description is unchanged.
- [x] RED test: `test_performance_review_skill_family_text.py` (new): 2 failed, 8 passed; 10 pass
      with the new text.
- [x] RED probe (a 20 GB hash moved to `spawn_blocking` under a 5 s timeout, opus and haiku): both
      know that the hash runs on, give quote NONE, and say the text sends them nowhere for it.
- [x] GREEN probe (same question, opus and haiku): both quote the row and go to
      `bitranox:coding-rust-resilience` before choosing how to stop the work.
- [x] The fact is measured: tokio 1.54.2 on rustc 1.95.0, the closure ran to its end after the
      timeout and after `abort()`.
- [x] On-invoke size: about 3.3k tokens before, 3.6k after; most of it is table padding. Body 9,090
      to 9,906 characters.
- [x] ASCII only; no private names.
