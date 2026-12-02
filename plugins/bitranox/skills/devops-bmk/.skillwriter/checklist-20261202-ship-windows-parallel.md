# Review checklist - ship without a CI gate, the Windows test gate, xdist groups (2026-12-02)

Change: section 3 states that `make ship` is `make push` then `make release` with no GitHub run in
between (the Release workflow waited for only when it starts on the release tag; `ARGS=--ci`
dispatches CI before tagging), drops the advice to check CI before releasing, and gains a
"Windows tests" subsection: the `windows_tests` stage of `make test` and `make push`,
`make test-windows [FRESH=1]`, `BMK_SKIP_WINDOWS`, the `[windows]` keys and where they live, exit
codes and how to tell 1 from 2 through `make`, and that concurrent runs never wait. The xdist
paragraph says a suite with no `xdist_group` mark stays parallel under pytest 9.2.0 with
pytest-xdist 3.8.0. The targets table gains `make test-windows` and a reworded `make ship` row.
Frontmatter unchanged.

## PLAN
- [x] Skill type: reference. Test: retrieval probes with quote-back (RED on the pre-edit text,
      GREEN on the edited text), general-purpose and baseline-probe agents on opus and haiku.
- [x] Ledger read (`skill_decisions.py show devops-bmk`, also `--kind rejected,removed --full`):
      no rejected or removed entry covers ship, the Windows gate or the xdist fallback.
- Decisions: d-20261202-a305f199, d-20261202-e9231c8b, d-20261202-81bf91ea

## RED
- [x] Probe on the pre-edit section 3 plus the xdist paragraph, six questions (Windows setup,
      skipping it once, Windows alone and FRESH, ship on a dispatch-only release, what runs on
      Windows and where coverage is measured, xdist with no mark): opus and haiku answered NOT
      STATED or the old blanket-serial rule on all six.

## GREEN
- [x] Claims checked against bmk's code: `ship_cmd.run_ship` (push, optional `--ci` dispatch
      gated on the workflow_dispatch run at the pushed sha, release, wait only when
      `workflow_runs_on_release`); the `test_windows` pipeline is the Windows action alone
      (`registry.py`); `windows/gate.py` exit codes 0/1/2; `windows/agent.ps1` `Enter-VenvSlot`.
- [x] GREEN probe 1: Q1-Q3, Q5, Q6 passed on both tiers; Q4 NOT STATED. The ship bullet was
      added; GREEN probe 2 on the final text: Q1-Q6 passed on both tiers, governing sentences
      quoted.
- [x] Gaps the probes named after GREEN 2 were fixed (exit 1 against 2 through make, the skip
      covering push, what each key holds), plus the parallel-runs bullet. Probe 3 on that
      section (Q7-Q10, opus and haiku): Q8, Q9 passed on both. Q10 passed, but haiku read
      "(or `make push`)" as plain `make push` skipping the stage: reworded to spell out
      `BMK_SKIP_WINDOWS=1 make push`. Q7 passed, but opus noted that a 2 with no Windows line
      could be a Linux stage: the text now says a failing Linux stage stops the run first and
      quotes the stage's three closing lines, checked against `windows/gate.py` (PASSED,
      FAILED with pytest exit, "Windows gate could not run").

## REFACTOR
- [x] Width and fence check over the added lines: no added prose line over 100 columns, no code
      span split across lines (tables are wide by design). One exception: the xdist paragraph
      quotes bmk's serial-fallback line verbatim in one 112-column code span, because splitting
      it broke the span.
- [x] Skill gaps reported, each decided:
  - The literal "could not run" line text: fixed after probe 3, the three closing lines quoted.
  - How venv names are derived, the drive letter under concurrency (probe 3): declined, the
    reader acts on "runs never wait"; the per-checkout path and the per-logon drive are bmk's.
  - Password file format, encoding, `~` (probe 3): declined, bmk reads it; not a reader action.
  - Whether the skip also covers the missing-config refusal (probe 3): declined, the skip returns before
    the missing-config refusal (`windows/gate.py` `__call__`: skip at line 362, refusal at 365).
  - A partial `[windows]` config: declined, the gate's refusal names the missing key itself.
  - What the Windows host needs (sshd, uv): declined, set up once per fleet, not per project.
  - The CLI form of `FRESH=1`: declined, the targets table and `make` form are what readers use.
  - Whether `--ci` needs a dispatch trigger on CI: declined, both CI templates carry one.
- [x] Tiers: opus and haiku.
- [x] Mirror: bmk `skills/devops-bmk/SKILL.md`; `repo-gate.py --mirrors` run before commit.
