# checklist - a budget pause is not a decline; --no-renames in the staging check

The when-to-run decline rules now say a pause for budget or time is not a decline, that auto mode
can refuse a `--by user` record resting on it, and to run the nap and offer the decline in the
reply. Step 6 compares staged paths with `git diff --cached --name-only --no-renames`, pointing at
the core's verification contract.

Entries: E030, E169.

- [x] Decisions: none - the rejected entry (reconcile-verify-step) concerns a different step and is
      not touched.

## Verified

- [x] `--no-renames` behaviour measured in a scratch repo: after `git mv facts/x.md .archive/x.md`
      plain `--name-only` printed only the new path, `--no-renames` printed both.
- [x] `skill_decisions.py show` before, `check` after: 0 findings. Width and ASCII clean.
      on-invoke 8.2k -> 8.4k.

## GREEN probe (haiku, text-only)

- [x] Answered: no user decline for "near my usage limit", run the nap, offer the decline; use
      `--no-renames`, nothing is unstaged.
- [x] Fixed (in dream-core): "the deleted one reads as unstaged" could be read as git's index state;
      now "is missing from the list".
- [x] Declined: "auto mode" and "the nap's own list" undefined in the excerpt (both defined in the
      full skill).
