# coding-bash-clean-architecture: trailing test and action

Rule added to the house rules: a function or a script never ends on `test && action`.

Executed under `set -Eeuo pipefail`:
- As the last line of a function called in the script: the script stopped at the call with exit code
  1; with the `if` form it ran on and exited 0. `shellcheck` reported nothing.
- As the last line of a script: exit code 1 after all the work was done.
- As the end of a loop that ends a function: the function returned 1.
- In the middle of a function: the next command ran.
- A predicate ending on two tests worked as an `if` condition.

Gaps closed: the middle position, a loop or branch body at the end, predicates.

Gaps declined:
- `test || action`, a failing action and unset variables under `set -u`: other rules, not this one.
- Finding existing cases: the rule says that `shellcheck` does not report them, and no other tool
  was tried.
- The bold lead is absolute while the exception stands last: the probe that read it kept the
  predicate unchanged.

- [x] `skill_decisions.py show` run before the first edit; no rejected or removed decision is
      reversed. The new bullet stands after the `|| true` rule and leaves its text unchanged.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): the rule's key terms have
      zero hits. A behavioural RED cannot fail honestly on this machine, because its memory store
      teaches this lesson.
- [x] GREEN: one application probe on `opus` (effort medium), the edited section pasted inline, with
      a `Skill gaps` section; every answer that the text covers followed it.
- [x] The changed bullet was probed again on the same tier with four functions, two to change and
  two to keep; all four were decided correctly.
- [x] `skill_decisions.py check` reports 0 findings; the width, fence, backtick and non-ASCII checks
      over the added lines printed nothing.
- [x] No session narrative, private name, host or path was added.
- [x] Decisions: none - the rule states measured shell behaviour, and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
