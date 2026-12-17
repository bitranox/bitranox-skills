# Review: coding-rust-input-sanitization (plan 43, coding-rust rules into the companions)

Change: a section "Secrets at the boundary" (constant-time comparison with the XOR fold or
`subtle`, `--password-file` before `--password`), one checklist line, two description triggers, and
the pointer to `coding-rust` replaced by `coding-rust-use-modern-libraries`.

- Decisions: d-20261217-83614664, d-20261217-e40bb8e7
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
- [x] RED test: `test_rust_skill_family_text.py` fails on the base text (5 failed, 12 passed);
      with the new text it and `test_input_sanitization_skill_family_text.py` pass (29 passed).
- [x] RED probe (base text of `coding-rust-input-sanitization`; a token compared with `==` in an
      HTTP handler and a CLI taking `--api-key <KEY>`; opus and haiku): both named the
      non-constant-time comparison and the key in the process list from their own knowledge, each
      with quote NONE.
- [x] GREEN probe (new text, opus and haiku): both decided both findings from the text, quoting
      "Compare a secret in constant time" and "is the primary CLI interface for a secret".
- [x] The XOR fold compiled and ran on rustc 1.95.0: false for a last-byte difference, true for
      equal values, false for a shorter value.
- [x] On-invoke size: about 3.4k tokens before, 3.7k after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).

Gaps the probes reported, each declined:

- `==` on `&str` is not named as a short-circuiting comparison. Both models applied the rule to it
  from the rule's own first sentence.
- The fold still reveals the secret's length, and the text does not say when that matters. Both
  models said so themselves; a fixed-length token leaks nothing by it.
- `subtle` is named without a call, and the snippet takes byte slices, not `&str`. Both models
  wrote the `as_bytes()` form.
- An empty expected secret, the trailing line ending of a password file and two flags given at
  once are not covered. New rules, not part of a move.
