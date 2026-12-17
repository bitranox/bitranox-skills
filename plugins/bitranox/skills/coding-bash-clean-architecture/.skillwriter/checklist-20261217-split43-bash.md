# Review: coding-bash-clean-architecture (plan 43, coding-bash-input-sanitization)

Change: one pointer line in the house rules: untrusted input in a script is covered by
`coding-bash-input-sanitization`. The NUL-safe and guarded-delete rules stay here.

- Decisions: d-20261217-5743e954
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
- [x] RED test: `test_input_sanitization_skill_family_text.py` fails on the base text (5 failed,
      11 passed); with the new text it and `test_bash_script_house_rules_text.py` pass (31 passed).
- [x] Probe: none of its own for a pointer line. The companion's probes are in the checklist of the
      same name in `coding-bash-input-sanitization`.
- [x] On-invoke size: about 8.3k tokens before, 8.3k after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).
