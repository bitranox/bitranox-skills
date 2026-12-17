# Review: coding-input-sanitization (plan 43, coding-rust rules into the companions)

Change: one rule for every language (a secret is compared in constant time and taken from a file
or stdin) and one checklist line.

- Decisions: d-20261217-be41ab0b
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
- [x] RED test: `test_rust_skill_family_text.py` fails on the base text (5 failed, 12 passed);
      with the new text it and `test_input_sanitization_skill_family_text.py` pass (29 passed).
- [x] Probe: the rule was probed in its Rust form; see the checklist of the same name in
      `coding-rust-input-sanitization` (RED quote NONE, GREEN quoted, opus and haiku). The neutral
      sentence itself was not probed on its own.
- [x] On-invoke size: about 5.7k tokens before, 6k after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).
