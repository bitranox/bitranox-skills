# Review: coding-rust-data-architecture (plan 43, coding-rust rules into the companions)

Change: the synthetic `std::io::Error` rule, the both-or-neither `Option` example and
`cargo fmt`/clippy before every commit are stated here instead of by pointer to `coding-rust`; two
description triggers; the See also pointer names the skills that now hold the rest.

- Decisions: d-20261217-c14bf4ed, d-20261217-b96fa5d0, d-20261217-0b5483dc, d-20261217-ba45a170
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
- [x] RED test: `test_rust_skill_family_text.py` fails on the base text (5 failed, 12 passed);
      with the new text it and `test_input_sanitization_skill_family_text.py` pass (29 passed).
- [x] Consistent with the skill's own "No blanket `#[from] io::Error`": the moved rule says real
      IO stays in a variant of its own with `#[source]`, named by the operation.
- [x] Probe: none of its own. The moved rules are text the retired skill already shipped; the text
      test pins each one here.
- [x] On-invoke size: about 11.4k tokens before, 11.6k after. It was over 10,000 before this
      change; the split of this skill is its own backlog item. The moved error rule sits at body
      character 17,548, inside the first 20,000.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).
