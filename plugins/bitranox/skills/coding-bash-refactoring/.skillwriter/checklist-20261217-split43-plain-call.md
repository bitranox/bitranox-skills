# Review: coding-bash-refactoring (plan 43, the plain call)

Change: the bullet on `set -e` inside a function called from a condition names the simpler fix beside
`cmd || return`: call the function as a plain command, so errexit stays on.

- Decisions: d-20261217-6e8ad8dd
- [x] Step 0b: ledger read; the skill has no rejected or removed entry, and the live entry
      d-20261217-c2cdf663 keeps its anchor. The description is unchanged.
- [x] RED test: `test_refactoring_skill_family_text.py`: 1 failed, 31 passed; 32 pass with the new
      text.
- [x] Every form run on bash 5.3.9 with a `false` in the middle of `f`: plain `f` stops there with
      rc 1, and an `ERR` trap under `set -E` prints its message; `f || ...` and `if ! f` run on and
      the script ends with rc 0; a plain `f` inside a function that is itself tested runs on too.
- [x] RED probe (twelve lines moved into a function called with `||`, opus and haiku): both choose
      `|| return` on every line first. Both offer the plain call as a later option with quote NONE.
- [x] GREEN probe (same question, opus and haiku): both choose the plain call first, quote "The
      simpler fix is the call" or the sentence it opens, and name the limit "That holds only while no
      caller further up is tested either."
- [x] On-invoke size: about 2.1k tokens before, 2.2k after. Body 5,784 to 6,033 characters.
- [x] ASCII only; no private names.

Gaps declined: no code for the `ERR` trap, and no line saying that a function returns the status of
its last command. Both arms wrote the trap and stated the status correctly without them.
Also declined, from opus: that an `ERR` trap and a `set -e` written inside `f` do not help while the
call is tested, and an outright rule for when to keep the tested call. It read the order right: the
plain call by default, the checks where the caller has to test.
