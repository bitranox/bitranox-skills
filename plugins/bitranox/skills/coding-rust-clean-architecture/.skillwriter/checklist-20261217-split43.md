# Review: coding-rust-clean-architecture (plan 43, coding-rust rules into the companions)

Change: references only. Every pointer to the retired `coding-rust` names the skill that now holds
the rule; no rule of this skill changes.

- Decisions: none - repoints references from the retired coding-rust to the skills that now hold its rules
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
- [x] Reference check: no SKILL.md but `coding-rust` itself names `coding-rust` as a whole word
      (10 such references in five Rust companions on the base text).
- [x] Every `bitranox:` reference resolves: `test_clean_architecture_skill_family_text.py` passes.
- [x] On-invoke size: about 8.4k tokens before and after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).
