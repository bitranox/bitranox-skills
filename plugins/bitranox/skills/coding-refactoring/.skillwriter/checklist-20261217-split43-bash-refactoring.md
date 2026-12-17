# Review: coding-refactoring (plan 43, coding-bash-refactoring)

Change: the description and the route table name `coding-bash-refactoring`; a paragraph maps a
language without a companion by role, in place of a table cell.

- Decisions: d-20261217-6e3469ce
- [x] Step 0b: two rejected entries (an always-on simplifier, hard size gates); neither covers
      this text, and the companion states no size number of its own.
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
- [x] The role paragraph was not probed on its own: the scenario and the routing task are Bash.
- [x] On-invoke size: about 4.1k tokens before, 4.3k after; 1970 words against the budget of 2000.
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
