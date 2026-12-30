# process-ship-finishing-development-branch: no `git worktree prune`

Executed on git 2.53.0:
- `git worktree remove <path>` on a directory already deleted: rc 0, and the entry is gone.
- `git worktree prune` while a live worktree's directory was moved away: after moving it back, git
  inside it failed with `fatal: not a git repository`, rc 128.

Gaps declined:
- What to do with entries marked prunable: the rule "Never clean up worktrees you didn't create"
  covers it, and both tiers left them alone and reported them.
- Lost Step 2 values, a removal git refuses, ownership by path: outside this change; the text
  sends the reader back to Step 2 and names no force option.
- `git fetch --prune` beside `git worktree prune`: two commands with different names, not
  confused.

- [x] Step 0b: `skill_decisions.py show` ran in a worktree at the origin default branch before the
      first edit; no rejected or removed decision concerns this change, and `check` reports no
      finding.
- [x] RED: 3 questions on `opus` and `haiku` against the text at HEAD (2 cells). The old text told
      both tiers to run `git worktree prune`; `opus` noticed that this contradicts the rule on
      foreign worktrees.
- [x] GREEN: the same questions on both tiers with the new text (2 cells): both tiers remove by
      exact path, run no prune, and leave foreign entries alone.
- [x] Every dispatch asked for a `Skill gaps` section; each gap is closed or declined above.
- [x] Width, split code span, non-ASCII and version-history checks over the added lines: no
      finding.
- [x] The rules are the approved ones (user decision 2026-12-30); a closed gap only makes one of
      them executable.
- [x] Decisions: d-20261230-f1bd6987
