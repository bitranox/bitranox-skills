# Review: coding-performance-review (plan 43, the role line)

Change: the route table's "anything else" row and a paragraph below it say what takes the place of
the companions' tools in a language without a companion.

- Decisions: d-20261217-338ee0c3
- [x] Step 0b: ledger read; no rejected entry is touched and the description is unchanged.
- [x] RED test: `test_performance_review_skill_family_text.py` (new): 2 failed, 8 passed; 10 pass
      with the new text.
- [x] RED probe (a slow Go service, opus and haiku): both load this skill alone and give quote NONE
      for what replaces the profiling pipeline, the finders and criterion.
- [x] GREEN probe (same question, opus and haiku): both map all three from the text, quoting "Its own
      profiler finds the hot path on the real workload (step 1)", "Its benchmark runner, or the whole
      program timed where it has none" and "Its linter's performance rules point at candidates".
- [x] On-invoke size: about 5.6k tokens before, 5.8k after. Body 15,382 to 15,933 characters.
- [x] ASCII only; no private names.

Gap declined: no tool is named per language. The paragraph gives the roles, and a list of tools for
every language would go stale.
