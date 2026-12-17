# Review: coding-bash-clean-architecture (plan 43, coding-bash-refactoring)

Change: the size line in the house rules also points at `coding-bash-refactoring`.

- Decisions: d-20261217-f47aab50
- [x] Step 0b: one rejected entry (choices of the retired Bash prompts); it does not cover
      this text.
- [x] RED test: `test_refactoring_skill_family_text.py` fails on the base text (5 failed, 26
      passed); with the new text it and `test_bash_script_house_rules_text.py` pass (46 passed).
- [x] Probe: none of its own for a pointer line. The companion's probes are in the checklist of the
      same name in `coding-bash-refactoring`.
- [x] On-invoke size: about 8.3k tokens before, 8.4k after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).
