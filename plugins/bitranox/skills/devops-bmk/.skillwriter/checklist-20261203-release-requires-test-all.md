# Review checklist - make release requires a recorded test-all pass (2026-12-03)

Change: the text follows a bmk code change. `make release` now refuses content no `make test-all`
run passed on (the pass is keyed by HEAD's tree hash in `<git common dir>/bmk/test-all-passes`),
and `make ship` runs `make test-all` after the push and before the tag when no pass is recorded.
Edited: the target table rows for `release` and `ship`, the section 3 `ship` bullet, a new section
3 bullet on the refusal, the rejected-push recovery (its list of release's pre-push checks, and
`make test-all` on the new tip), the closing bullet on what `release` checks, and two
troubleshooting rows (a new one for the refusal, and the rejected-push row). Frontmatter
unchanged.

## PLAN
- [x] Skill type: reference. Test: a quote-back of the pre-edit release section by a text-only
      probe (RED), then the same five questions on the edited section (GREEN), then a round on
      the gaps GREEN named.
- [x] Ledger read (the marketplace twin's `.skillwriter/decisions.jsonl`, `skill_decisions.py
      show --kind rule,rejected,removed`): no entry about what `release` requires before tagging;
      `d-20261202-a305f199` (ship is push then release with no GitHub run between) is anchored on
      the ship sentence this change rewrites, so a new entry supersedes it.

## RED
- [x] Quote-back on the pre-edit text (opus, `bitranox:baseline-probe`, 5 questions: test-only
      release, untracked file then deleted, empty push commit, ship between push and tag, worktree
      pass): every answer was "release runs no gate and tags HEAD", the excerpt never names
      `test-all`, and the probe said so ("all five questions about it can only be answered as
      release ignores it").

## GREEN
- [x] Code: `_release.release()` calls `untested_content()` right after `ensure_clean`;
      `_matrix.main()` records only when `clean_tree()` before equals `clean_tree()` after;
      `ship_cmd.run_ship()` calls `run_test_all()` before `run_release(())` when untested.
      Mutation arms (ship call removed, release return removed, record_pass removed) all KILLED.
- [x] Quote-back round 1 on the edited text, same tier, same 5 questions: all five correct with
      direct quotes (refuses after test-only; untracked file stops the record; empty commit keeps
      the tree; ship runs test-all and stops before the tag; a worktree pass counts). Gaps named:
      an untracked file counting as dirty was implied, not stated; the rejected-push list of
      release's checks omitted the recorded pass; no recovery after ship fails at test-all; "a run
      that changed the tree" undefined; the record's place not given. All five fixed.
- [x] Quote-back round 2 on the fixed text, same tier, 5 questions (untracked file then committed,
      ship failing at test-all, release's pre-push checks, the record's place, `uv.lock` rewritten
      during a pass): all five correct with direct quotes. It asked for the exit code of a pass
      that is not recorded: read in `_matrix.main` (records only after `exit_code == 0` and returns
      it unchanged), so the text now says it still exits 0 and `ship` goes on to a refused release.

## REFACTOR
- [x] Declined from round 1: the order of release's pre-push checks (no reader action depends on
      it); what `release` does when the tag already exists (unchanged by this change, outside its
      scope); a statement that tree keying makes a revert to tested content count as tested (it
      follows from "keyed by tree" and is the intended behaviour).
- [x] Wording checked against the code: the record compares HEAD's TREE before and after the run,
      so "HEAD moved" was replaced by "a commit with other content".
- [x] Width check over the added prose lines: none over 100 columns outside table rows; ASCII
      only; no private host, path or history wording added.
- [x] Declined from round 2: a remedy for a `uv.lock` rewritten on every run (committing the
      rewritten lock ends it); the order of `--ci` and `test-all` inside ship (both before the
      tag, no reader action depends on it); concurrent writers of the record (the module
      docstring: a lost write costs a re-run, never a wrong pass); "version shape" and the
      skill-version refusal (defined elsewhere in the skill, outside the excerpt).
- [x] Decisions: d-20261203-ac030537, d-20261203-8632ac1c
- [x] The first is a `rule` for the release refusal (user decision 2026-12-03); the second a
      `rule` for ship running test-all, which supersedes `d-20261202-a305f199`.
