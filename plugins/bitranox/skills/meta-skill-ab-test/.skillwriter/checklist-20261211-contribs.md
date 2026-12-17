# skill-writer checklist - meta-skill-ab-test (queued contributions, batch of 28, 2026-12-11)

- [x] Change (code, with tests): relative run dir, `init --repo`, `--skills-repo` and
  `--credentials` resolved to absolute paths (E097, E102, E129); `run` refuses a `skills_ref`
  its skills repo lacks, before any arm, naming `--skills-repo` (E098); a dry arm whose gate
  failed or whose suite did not run to its end is journaled `dry-failed`, `run` answers 1 and the
  next dry run reruns it (E099); `run` copies an arm's `.bitranox/` (ignored files included,
  regular files only) into `arms/<label>/bitranox/` (E100); `score` reads pytest's closing
  summary line into `tests_failed(<failed> of <total>)`, an error counted as failed (E134);
  `result.json` `frozen.hashes` records each skill file's sha256 (E096, E140 premise);
  the stream summary's `duration_ms` is renamed `last_result_duration_ms` beside a new
  `result_events` count (E138).
- [x] Change (text): SKILL.md metric, `--dry-run`, deadline (E137), `skills_ref`, departure
  (E139) and statements paragraphs; the `score` informational-field paragraph moved verbatim to
  `references/score-fields.md` to keep the on-invoke size under 10k; new pages
  `references/run-setup.md` (E117, E121, E122, E130, E133, E135, E134 seal refusals),
  `references/acceptance-suite.md` (E125, E128) and `references/judging-more.md` (E141, E142,
  E143, E144, E147, E149, E154, E156).
- [x] Deferred: E140's judge-dir builder (a new tool needing its own design).
- [x] Decisions: none - every change adds a mechanism or a note inside rules the ledger already
  holds; no live `rule` anchor was removed and no rejected or removed entry is re-proposed.
- [x] Step 0b: `skill_decisions.py show meta-skill-ab-test` read before the first edit.
- [x] Tests: a sibling test per code change (`tests/test_abtest.py`, `tests/test_abtrace.py`,
  `tests/test_abstream.py`); each proven RED with `compuse-toolbox/scripts/mutation_arm.py`
  reverting the hunk in place (7 arms, all killed, sources restored). Whole skill test dir plus
  the hook text tests that scan this skill (`test_ab_test_judging_text.py`,
  `test_plan_executor_no_human_mark_text.py`, `test_claude_paths.py`): 561 passed, 1 skipped,
  with CI's dependency set.
- [x] Examples executed: both `suite_cmd` examples run in a scratch dir (tarball unpack, and
  `make-test-rc=2` printed before the suite's own failing count, rc 1); `ANALYZE` adding
  `sqlite_stat1` confirmed; fetching an `abx/<run>/<label>` branch from a bundle under
  `landing/<label>` confirmed (rc 0).
- [x] Loss check: every line of the shipped SKILL.md is present in SKILL.md or a reference page,
  except lines this change rewrote.
- [x] Size: `claude --plugin-dir plugins/bitranox plugin details bitranox` reports
  meta-skill-ab-test on-invoke ~9.6k (was ~10.3k after the additions, before the move).
  Frontmatter not touched.
- [x] `skill_decisions.py check meta-skill-ab-test` reports 0 findings.
- [x] ASCII only; added lines at most 100 columns; no history phrases, private hosts or paths.
- [x] GREEN probe (bitranox:baseline-probe, haiku, edited sections plus 7 scenarios): it
  answered all 7 from the text with quotes (dry-failed rerun and the in-sandbox probe, commit
  the 140 KB plan instead of inlining it past 128 KiB, 30000 s exceeds the ~7.5 h ceiling,
  `wall_s` is the elapsed time, check same-way departures first, BMK_SKIP_WINDOWS, a run-
  confirmed hunt overrides FIXED). Gaps it named and the fixes: no rule for an arm longer than
  the login (added: put cutting its task list to the user before `seal`); which BMK step is
  before `seal` (reworded: `env_keep` before `seal`, the export before each `run`).
