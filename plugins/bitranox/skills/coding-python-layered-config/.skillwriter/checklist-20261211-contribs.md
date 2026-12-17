# Review checklist - queued contributions, batch b02 (2026-12-11)

Change: entry E010. A new bullet in the value-coercion list: a version-like value changes type by
its digits (`3.14` float, `3.10` text), a TOML `3.10` is the float `3.1`, a process environment
variable cannot force text, and a version key gets a field-level `mode="before"` validator that
refuses floats while the shared `coerce_numbers_to_str` base stays for every other field.
Frontmatter unchanged.

- [x] Decisions: none - documents measured coercion behaviour; no rule removed or reversed
- [x] Ledger read (`skill_decisions.py show coding-python-layered-config`); `check` reports 0.
- [x] Measured with lib_layered_config 9.0.4: environment `3.14` -> float, `3.10` and `1.50` ->
      str, `'"3.14"'` -> str with the quotes; `.env` quoted `"3.10"` -> str, unquoted `3.14` ->
      float; `coerce_numbers_to_str` turns the float into `"3.14"`.
- [x] Measured with pydantic: a `mode="before"` field validator refuses `3.14` on a model whose
      base sets `coerce_numbers_to_str`, and accepts `"3.10"`.
- [x] False premise in E010: the entry said the environment turns `3.10` into `3.1`; environment
      conversion is lossless (`3.10` stays text). Only an unquoted TOML value loses the digit.
- [x] Width check over the added lines: no line over 100 columns, ASCII only.
- [x] GREEN round 1, haiku text-only probe, 4 scenarios: right types for `3.14`/`3.10`, the TOML
      `3.1` loss, the quoted-environment trap; reported a contradiction between "coerce is
      lossless" and "refuse a float". Reworded to a field-level validator.
- [x] GREEN round 2 (haiku): suggested `'"3.14"'` as the fix, against the text. Reworded to say
      the environment has no spelling for the key.
- [x] GREEN round 3 (haiku), final text: "No" for an unquoted `3.14`, quoting "so an unquoted
      `MY_APP___BUILD__PYTHON=3.14` is refused too"; "No" for `'"3.14"'`, quoting "its quotes are
      part of the value". Its remaining "contradiction" (the shared base class versus the one
      refusing field) is declined: the text names the exception and its reason.
- [x] Twin `skills/python-layered-config` updated in an uncommitted lib_layered_config worktree;
      `repo-gate.py --mirror-of` reports in sync.
