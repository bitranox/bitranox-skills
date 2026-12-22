# checklist - conflict_resolve warns when `both` brings back a deleted line

One queued contribution. On a diff3 hunk where one side deleted a base line and the other kept it,
`both` put the line back with exit 0 and no word. The jig now warns, in any file type, naming the
rule that keeps the deletion, and gains that rule's missing half: `theirs-minus-ours-deletions`.
It warns and does not refuse, because keeping both can be meant. A line a side only moved, a blank
line and a line both sides rewrote give no warning; a hunk with no base section cannot show it.

Decisions: none - additive rule and warning; why it is a warning is in the module docstring

## RED

- [x] Skill decisions read first (`show compuse-toolbox --kind rejected,removed`): nothing on conflict_resolve.
- [x] Measured on the old script: base "old paragraph", ours empty, theirs with an added line,
      `--hunk 1=both` printed "resolved 1 hunk(s)", exit 0, no warning, the paragraph was back.
- [x] The new tests fail on the old script: 22 failed, 91 passed.

## GREEN

- [x] The tests of both conflict_resolve files and the module's doctests pass.
- [x] mutation_arm battery: 12 of 12 broken variants caught, baseline green before and after.

## REFACTOR

- [x] Both minus rules run one function that takes the kept and the deleting side by name; the
      refusal sentences of the existing rule are unchanged.
- [x] ASCII and width checks on the added text.
