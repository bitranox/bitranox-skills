# Review: coding-bash-refactoring (plan 43, coding-bash-refactoring)

Change: new skill: what Bash changes silently when code moves into a function, a file or a
subshell, how to measure the house size targets in Bash, and the proof steps.

- Decisions: d-20261217-f901d80d, d-20261217-6e6f8df3, d-20261217-c2cdf663, d-20261217-cb4cd0e0, d-20261217-0047443e, d-20261217-c166fc2b, d-20261217-8331cda1, d-20261217-2861aee3
- [x] Step 0b: no ledger yet (new skill).
- [x] RED test: `test_refactoring_skill_family_text.py` fails on the base text (5 failed, 26
      passed); with the new text it and `test_bash_script_house_rules_text.py` pass (46 passed).
- [x] RED probe (base router text; a loop under `set -e` extracted into `sum_sizes`, which `main`
      calls in an `if` and which writes `main`'s `total`; opus and haiku): both named the disabled
      `set -e` and the write through dynamic scope from their own knowledge. Opus gave quote NONE for
      both mechanisms, haiku quoted only the router's definition of behaviour.
- [x] GREEN probe (new router and companion, opus and haiku): both named both defects and decided
      them from the companion's two rules. The plan's criterion asks for the two bold sentences as
      quotes, and that is not met to the letter: haiku quoted "`set -e` is off inside a function
      called from a condition" and, for the scope rule, its second sentence; opus quoted the
      following sentences of both rules ("errexit is ignored for the whole body of `f`", "Declare
      every variable an extracted function assigns `local`").
- [x] Routing probe ("Split this 120-line Bash function into three helpers without changing what
      the script does."): opus and haiku both load `coding-refactoring` and
      `coding-bash-refactoring`, and neither loads the other two.
- [x] Measured on bash 5.3.9, shellcheck 0.11.0, shfmt 3.12.0 and lizard 1.26.1: every behaviour the
      text states as measured, with controls (the same `false` outside a condition stops the
      function; `local x` and `x=$(cmd)` on two lines stop it). `inherit_errexit` is refused by bash
      4.3.48 and accepted by 4.4.23.
- [x] On-invoke size: none before, about 2.1k tokens after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).

Gaps the probes reported, each declined:

- `$(cmd)` nested in `$(( ))`: with a missing file both versions of the scenario stop the function on
  an arithmetic syntax error and the script runs on (measured), so the versions differ only where
  `stat` prints a value and fails. A property of the scenario, not of an extraction.
- `if f; then ...; fi` without `else` returns 0 when `f` fails. Opus found it unaided.
- A nameref whose target shares a name with a local of the called function. Syntax detail that
  belongs to `coding-bash-reference`.
- Calling the function as a plain command also keeps `set -e`; the text names only `cmd || return`.
- Making a variable `local` that leaked before is itself observable. The router's
  one-kind-of-change-per-commit rule decides it, and opus split it that way.
