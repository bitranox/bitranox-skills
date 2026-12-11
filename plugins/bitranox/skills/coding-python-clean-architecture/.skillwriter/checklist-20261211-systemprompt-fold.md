# Review: house rules for code inside a module (systemprompt fold)

Change: new section "Code inside a module" (signatures, command-query separation, names, types,
imports and `__all__`, errors, subprocess, Google-style docstrings with doctests, property and
golden tests, no faked operating system), a description clause that routes function-level work
here, and the Import Enforcement detail moved to `import-enforcement.md` to stay under the
on-invoke split line.

- Decisions: d-20261211-29b7b834, d-20261211-b71e4667, d-20261211-d74fce9f, d-20261211-9acf1f52, d-20261211-5e74ce80, d-20261211-ae7db798
- [x] Step 0b: rejected d-20261207-c4b3a2c8 (typing_extensions backports) untouched; rule
      d-20261210-f588dfdb's anchor unchanged; d-20261202-9a2641ec's anchor now sits in
      `import-enforcement.md` and `check` finds it.
- [x] RED test: `test_python_code_house_rules_text.py` fails on 12.7.1 (14 failed); the family
      test's import-enforcement page check fails on 12.7.1 (the page does not exist).
- [x] RED probe (12.7.1 text, opus and haiku): for a `(path, verbose)` helper that returns and
      writes, both found no rule on side effects or flags and quoted only the config rule.
- [x] GREEN probe (edited text, opus and haiku): both quoted the command-query sentence and the
      keyword-only and `FBT` flag sentence.
- [x] Gaps: "is a logging-only verbose a behaviour switch" and "how to split the CQS break"
      declined as judgement the rule should not script.
- [x] On-invoke size: ~9.6k before, ~10.6k after the section, ~9.7k after the move. Every new
      anchor starts under body character 7,100.
