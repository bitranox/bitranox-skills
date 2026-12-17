# checklist - truncated-body scan, backlog check before a CLAUDE.md fix

New step 3c runs `meta-dream-tree/bodyshrink.py` per tree and restores a body cut by more than half
when the cut lost content; the report gains that line. Before proposing a CLAUDE.md fix the deep
scan found, the owning repo's OPEN-WORK.md and unpushed commits are grepped for it.

Entries: E108, E111.

- [x] Decisions: none - the ledger holds no rule on body sizes or on the CLAUDE.md fix step.

## Verified

- [x] bodyshrink.py has tests (tests/test_bodyshrink.py, 10 pass); run read-only on a real store:
      3.9 s over 2974 changed bodies, 4 reported.
- [x] `skill_decisions.py show` before, `check` after: 0 findings. Width and ASCII clean.
      on-invoke 5.3k -> 5.6k.

## GREEN probe (haiku, text-only)

- [x] Answered: grep OPEN-WORK.md and `git log @{u}..` before proposing, exit 1 is "at least one
      shrank", not a failure, report per tree.
- [x] Fixed: "restore the stored text from that commit" was ambiguous between the commit and its
      parent, and the restore command had no syntax; the step now prints the version with
      `git show <largest_commit>:...` and names `factedit.py apply --slug --level --body-file`.
      "Report the count of each" now says restored versus left as trims, per tree.
- [x] Declined: a matching rule for "already recorded" (a judgement the reader makes from the line).
