# skill-writer checklist - meta-prune-plugin-cache (queued contribution E007)

- [x] Change: when the final rmdir of a planned directory fails "Directory not empty" with only
      Claude Code's `.orphaned_at` marker left (written mid-removal), `pluginprune.py --apply`
      deletes the marker and retries the rmdir once; anything else left (a new `.in_use` lock)
      still fails the removal as `io_error`. SKILL.md says so beside REFUSED and FAILED.
- [x] Decisions: none - a bounded retry in the script; the rule clear-means-apply is untouched
- [x] Mechanism: `.orphaned_at` exists in real cache version dirs (13 bytes, a millisecond
      timestamp); `shutil.rmtree` (3.14) reports the failed rmdir to `onexc` as
      `(os.rmdir, full path, error)`, so the handler retries with the full path.
- [x] Tests: marker-only rmdir failure is retried and the directory goes; marker plus an
      `.in_use` lock re-raises the same error and keeps both; a marker that is a directory is
      never removed. mutation_arm: forcing the check to False KILLED the first test with the
      original "[Errno 39] Directory not empty"; widening it to "marker present" KILLED the lock
      test. Suite: 141 passed, 1 skipped. Nothing monkeypatched, per the suite's own rule.
- [x] RED, coverage against the pre-edit SKILL.md: `orphaned_at` 0 hits.
- [x] GREEN: one haiku text-only probe: it reported the marker case as retried and removed, the
      marker-plus-lock case as FAILED with exit 2, each with a direct quote. Gap closed: the
      reason code of that FAILED entry (`io_error`). Declined: hand cleanup after an older run
      (re-running the tool is covered by its re-plan rule).
- [x] Width check over added lines printed nothing; ruff findings unchanged against HEAD; ASCII.
