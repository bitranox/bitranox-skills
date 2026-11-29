# checklist - coding-rust-refactoring: deleted helper's tests in the test-id comparison

The "same tests before and after" check and its checklist line now allow a deleted helper's own
tests to be missing, matching the router's test-edit rule (coding-refactoring,
checklist-20261129-test-edits.md).

Decisions: none - follows the router rule recorded in the coding-refactoring ledger

## Probe and checks

- [x] The router's GREEN probes (opus and haiku) reported the Python companion's matching
      "collect-only identical" line contradicting the deleted helper's tests going with it; this
      companion's `cargo test -- --list` line said the same and gets the same fix.
- [x] Added lines within 100 columns; no typographic tells.
