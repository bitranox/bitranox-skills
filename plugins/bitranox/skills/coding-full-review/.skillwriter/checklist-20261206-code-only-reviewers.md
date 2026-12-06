# checklist - edit: data architecture and performance only when code outside tests changed

User decision 2026-12-06: "lets do that also now :  The idea of running data-architecture and
performance only on code changes stays queued; that's a separate decision".

Decisions: d-20261206-16be2c44

## RED (text at 12.1.0)

- [x] Probe: a report-only full review of a range of three Markdown files plus edited assertion
      text in one Python test; list dispatched and skipped reviewers with the governing row,
      opus and haiku. Both dispatched data architecture (4) and performance (7), quoting the
      row "always".
- [x] Measured cost of that case: the smoke run over 17a7d92d returned 0/0/0 from both at
      267,489 and 276,626 subagent tokens.

## GREEN

- [x] Same probe on the new text, opus and haiku: both skip 4 and 7, quoting "when the change
      adds or edits code outside its tests; a change of only prose, Markdown or tests skips it",
      and still dispatch failure modes, test design, refactoring and consistency.
- [x] test_full_review_skill_text.py pins rows 4 and 7; both cases fail on the 12.1.0 text.

## REFACTOR

- [x] The two rows share their text, so the ledger anchor is the sentence below the table that
      says why refactoring and consistency still run on such a range.
- [x] Declined, pre-existing: which dispatch rules apply in report-only mode (opus at medium,
      one findings file) and whether a stage 2 row means anything there; the GREEN probes
      applied them as written without guessing wrong, and neither is touched by this change.
