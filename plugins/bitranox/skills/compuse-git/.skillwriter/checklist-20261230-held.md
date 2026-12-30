# compuse-git: merge-tree exit 1, rerere and conflict styles, rebased copy of a merged branch

Executed on git 2.53.0:
- `merge-tree --write-tree` with a ref that does not resolve: rc 1, empty stdout,
  `not something we can merge` on stderr. A real conflict: rc 1, tree sha on line 1.
- rerere: a resolution recorded under the default style did not replay under `diff3` and the
  reverse, for a conflict whose two sides share a line at the edge. Same style replays. A conflict
  with no shared line replays under every style, hence "may not".
- After such a stop, `merge --abort` and a merge under the recorded style replayed the resolution.
- A block both sides hold: `merge-tree` rc 0, `merge` rc 0, block present twice. `merge -s ours`
  left `git diff HEAD^1 HEAD` empty.

Gaps closed: what to run after the merge has stopped, and saving the file before re-rendering it.

Gaps declined:
- Finding the style a past resolution was recorded under: git does not store it. After a stop
  under `diff3` the `preimage` in `.git/rr-cache` holds both sides and no base section or style
  name.
- `git add` after a replay and `rerere.autoUpdate`: standard git, covered by its manual.
- A way to view diff3 without touching the file: copying it aside is enough.
- Taking only the new commit out of a rebased copy: a normal merge with the duplicate check covers
  it.

- [x] Step 0b: `skill_decisions.py show` ran in a worktree at the origin default branch before the
      first edit; no rejected or removed decision concerns this change, and `check` reports no
      finding.
- [x] RED: 5 questions on `opus` and `haiku` against the text at HEAD (2 cells). `haiku` read
      every exit 1 as a conflict. Neither tier found a sentence for the rerere stop or the
      duplicated block; for the re-render loss `haiku` inferred it from the row on
      `git checkout -- <file>`. `opus` quoted NONE for three.
- [x] GREEN: the same questions on both tiers with the new text (2 cells): all answered from the
      new text, no quote mismatch.
- [x] Every dispatch asked for a `Skill gaps` section; each gap is closed or declined above.
- [x] Width, split code span, non-ASCII and version-history checks over the added lines: no
      finding.
- [x] The rules are the approved ones (user decision 2026-12-30); a closed gap only makes one of
      them executable.
- [x] After the closed gaps, 2 questions on both tiers: both name abort, the recorded style and
      the copy.
- [x] Decisions: d-20261230-ebf3e323, d-20261230-68a2197e, d-20261230-f15e798f
