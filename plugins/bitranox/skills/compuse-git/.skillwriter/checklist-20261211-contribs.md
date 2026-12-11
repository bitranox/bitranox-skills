# Checklist: compuse-git - contribution batch 2026-12-11

- [x] Change: Interactive-flags row gains the amend! reword recipe; new row for git add of a tracked
      file under an ignored directory; new references/scrub-unpushed-history.md (bundle,
      git-filter-repo, proof greps, linked-worktree trap) linked from the leak review.
- [x] Entries: E018, E043, E053
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - git 2.53: amend! applied by non-interactive rebase --autosquash with GIT_EDITOR=true (the entry
    said -i is required; false on 2.44+).
  - git 2.53: git add of a tracked file under an ignored dir exits 1 and stages all named files; git
    add -u -- <path> exits 0.
  - git-filter-repo via uvx: run on a scratch repo; a linked worktree then shows the old text
    staged.
- [x] GREEN probe (haiku, text-only): Applied: amend! message file plus GIT_EDITOR=true rebase
      --autosquash, git add -u for the tracked file, bundle then filter-repo then grep counts.
      Quote: "In an `&& git commit` chain the commit is skipped although the index is ready."
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check compuse-git`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
