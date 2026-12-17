# devops-bmk: a release cascade releases on the local gate, not on GitHub CI (2026-12-15)

Change: `references/release-and-push.md`, release-cascade bullet. "release the dependent only after
CI is green on that commit" becomes: re-run the gate, release once that local gate (the page's
first point: `make test`, its Windows stage included when configured, and `test-all` when needed)
is green on that commit, and "Do not start or wait for a GitHub CI run for this." The earlier
"CI fails with uv's reason" now says a GitHub CI run fails that way only if one runs.

Decisions: d-20261215-07ffc3d1

- [x] Step 0b: `skill_decisions.py show devops-bmk --kind rejected,removed --full` read; no entry
      touches CI waits or the release cascade.
- [x] Overlap: open PR #7 (`contribs-20261211`) changes this page in other hunks only (lines
      52-82, 140, 173-181, 239 on master); no hunk touches this bullet. SKILL.md and the page's
      first point already say ship runs with no GitHub run in between.
- [x] Skill type: reference. Test: an application scenario (dependent push failed on index lag,
      the version now resolves, the repo's CI runs nightly and by hand only; what must be green
      before `make release`, and is a GitHub run started or waited for).
- [x] RED (pre-change page excerpt, headless, no tools, hooks off), opus and haiku: both start a
      GitHub CI run (`gh workflow run CI`, or `make ship ARGS=--ci`) and wait for it, quoting
      "release the dependent only after CI is green on that commit".
- [x] GREEN on the final text, opus and haiku: both re-run the local gate, release once it is
      green, start no GitHub run, and quote the new sentence.
- [x] Added lines: ASCII only, none over 100 columns, no split code span.
- [x] Tiers: opus and haiku, RED and GREEN, 4 cells.
- [x] No session narrative, no machine names added.
