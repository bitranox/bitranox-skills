# checklist - coding-python-refactoring: deleted helper's tests, pickled functions

The "same tests before and after" check and its checklist line now allow a deleted helper's own
tests to be missing, matching the router's test-edit rule (coding-refactoring,
checklist-20261129-test-edits.md). The pickle bullet and its checklist line also name functions:
a pickled function is stored by module and name.

Decisions: none - follows the router rule recorded in the coding-refactoring ledger

## Probe and checks

- [x] The router's GREEN probes (opus and haiku, router plus this companion) reported this
      companion's "collect-only identical" line contradicting the deleted helper's tests going
      with it, and opus reported that the pickle rule named classes only. The final probe on both
      tiers raised neither again.
- [x] Pickled function checked: `pickletools.dis(pickle.dumps(json.dumps))` shows the module
      `json` and the name `dumps` loaded by STACK_GLOBAL.
- [x] Added lines within 100 columns; no typographic tells.
