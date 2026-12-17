# skill-writer checklist - meta-audit-local-skills-and-hooks (queued contribution E159)

- [x] Change: `audit_local.py check` no longer audits `~/.claude/skills/.trash/` (Claude Code's
      trash of removed skills) as a personal skill and lists it under `skipped` with the reason
      "harness state"; the duplicate-of-shipped pass skips it too. SKILL.md ownership table gains
      the `.trash/` row and the first row excludes it.
- [x] Decisions: none - extends the existing synced-dir exclusion to a second harness-owned dir
- [x] Reproduced first: on a real home the unchanged script printed
      `[tests-missing] .trash ships a .py but carries no test`; after the change 0 findings and a
      `skipped` entry naming `.trash`.
- [x] Tests: `test_check_skips_claude_codes_skill_trash_and_says_why`,
      `test_control_the_trash_dir_unmarked_is_audited`,
      `test_a_trashed_copy_of_a_shipped_script_is_not_a_duplicate_finding`; mutation_arm with the
      trash dir name replaced KILLED both the check and duplicate tests. Suite: 82 passed.
- [x] RED, coverage against the pre-edit SKILL.md: `.trash` 0 hits.
- [x] GREEN: one haiku text-only probe with the table: it left a `.trash` script unaudited and
      undeleted, quoting the new row, and audited a personal skill as "yours - audit and fix".
      Gaps declined: tests for personal skills and what an audit contains live in Step 2 of the
      skill, outside the excerpt.
- [x] Width check over added lines printed nothing; ruff findings unchanged against HEAD; ASCII.
