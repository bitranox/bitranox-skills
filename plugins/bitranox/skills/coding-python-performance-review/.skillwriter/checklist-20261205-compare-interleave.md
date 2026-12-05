# skill-writer checklist - coding-python-performance-review (20261205, compare interleave)

Change: compare_performance.py times N interleaved, rotated runs per arm and judges them by the
generic step 4 separation rule (exit 0 faster, 1 noise or slower, 2 no valid comparison); the
parent commit runs in a temporary detached worktree and an import guard refuses an arm that
would import its package from outside its own tree. The SKILL.md bullet and table row say so;
the stash, restore and recovery paragraphs are gone with the code they described.

- [x] Step 0b: `show --kind rejected,removed --full` read; no rejected or removed entry covers
      the comparator, so nothing is superseded.
- [x] Script tests: tests/test_compare_performance.py rewritten (real git repo, real pytest,
      real script); 22 tests RED on the old script, GREEN after; 359 green in the skill dir.
- [x] Mutation battery (mutation_arm --battery): 4/4 KILLED - no rotation, no leave-one-out,
      no import guard, two-sided verdict.
- [x] RED (haiku, opus; old bullet; a --json run exiting 1 with verdict noise): both said exit 1
      is undefined in the skill and asked for hand-repeated alternating runs.
- [x] GREEN (haiku, opus; new bullet): both read exit 1 + noise as "not shown to be faster" and
      dropped the speedup claim, quoting the exit 1 clause; both also flagged the missing `--`
      invocation from the bullet's last sentence.
- [x] Width check over the added lines: no line over 100 columns; no private host or path.

Decisions: d-20261205-140691ab
