# skill-writer checklist - meta-consolidate-claude-md (queued contribution E110)

- [x] Change: Step 1 states that two byte-identical CLAUDE.md files can be one file and requires
      `realpath` and `ls -l` before treating them as duplicates; Step 4's per-file guard also
      checks every symlink's directory. `claudemd_variance.py` now reports each symlinked
      CLAUDE.md with its target (`data.symlinked_files`, a stderr line in text mode) instead of
      folding it into the target silently.
- [x] Decisions: none - a measurement the script hid is now reported; no rule reversed
- [x] Measured before the change: a tree with `a/CLAUDE.md`, `b/CLAUDE.md -> ../a/CLAUDE.md` and a
      copy in `c/` reported members a and c only; b appeared nowhere in the output.
- [x] Tests: `test_a_symlinked_claude_md_is_named_with_its_target_not_hidden` and a control with
      no links; mutation_arm disabling the link record KILLED the first. Suite: 110 passed.
- [x] RED, coverage against the pre-edit SKILL.md: `realpath` and `symlinked_files` 0 hits.
- [x] GREEN: one haiku text-only probe: it compared realpath before acting on a sha256 match and
      refused to trim a member whose symlink sits outside the covering ancestor, quoting both new
      sentences. Gaps declined: choosing the covering ancestor and the remedy for an outside
      member are Step 4's existing text, outside the excerpt.
- [x] Width check over added lines printed nothing; ruff findings unchanged against HEAD; ASCII.
