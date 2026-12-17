# Review: coding-bash-clean-architecture (example validators)

Change: the port, host and threshold checks in SKILL.md and canonical-example.md follow the number
and range rules of `coding-bash-input-sanitization`.

- Decisions: none - the rules are recorded in the ledger of `coding-bash-input-sanitization`; this
  brings three examples into line with them.
- [x] Step 0b: `show` lists no rejected or removed entry that covers the validators.
- [x] RED test: `test_bash_example_validators.py` runs the shipped functions; on the base text 5
      failed and 9 passed (port 2^64+80 accepted, `080` refused, threshold kept as `0250`, a
      wrapped threshold accepted, a non-ASCII host accepted under `en_US.UTF-8`).
- [x] GREEN: the same 14 pass with the new text.
- [x] Probe: none. The defect is in code a reader copies, so the code is run, not asked about.
- [x] ASCII only; no private names.
