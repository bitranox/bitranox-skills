# Review: coding-rust-refactoring (plan 43, coding-rust rules into the companions)

Change: the whole-workspace build rule for a change to a shared or `pub` type, one description
trigger, and the pointer to `coding-rust` replaced by `coding-rust-use-modern-libraries`.

- Decisions: d-20261217-db4298c7
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
- [x] RED test: `test_rust_skill_family_text.py` fails on the base text (5 failed, 12 passed);
      with the new text it and `test_input_sanitization_skill_family_text.py` pass (29 passed).
- [x] Measured on cargo 1.95.0, a field added to a `pub` struct in a two-crate workspace: `cargo
      build -p` of the changed crate exits 0, `cargo test --workspace --all-targets` exits 101
      (E0063 in the dependent crate).
- [x] Probe: none of its own. The moved rule is text the retired skill already shipped.
- [x] On-invoke size: about 2.5k tokens before, 2.6k after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).
