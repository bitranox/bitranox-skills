# Review checklist - queued contributions, batch b02 (2026-12-11)

Change: entries E014, E020, E024, E025, E026, E033, E036, E037, E045, E046, E077, E157, E160,
E183, E184, E203, E204, E219, E234 applied to the reference pages, plus one SKILL.md sentence.

- SKILL.md section 6: `make release` runs the pipeline `rel`, not `release` (E033). The "This skill
  is about *using* bmk" sentence was cut so the body stays under the 20,000-character router cap
  (d-20261204-2cf77302): 19,998 characters before and after.
- release-and-push.md: `rel` overlay stage after the tag and its re-run behaviour (E033); a commit
  in a release worktree moves the main checkout's branch, and the repair (E014); untracked files
  block a nuitka release (E046); Trusted Publisher refusal, version not burned, rerun (E183);
  `uv sync --frozen --extra dev` in a fresh worktree (E203); `__init__conf__.py` sync rewrites
  only `version` (E204, also rewrapped an over-long line).
- windows-and-executables.md: one Python only (E020); checkout below `local_share_root`, linked
  worktree `.git` file on Windows (E036, E157); transport loss message (E184); proving one test
  ran with `ARGS=--human` (E077); `--include-distribution-metadata` (E045); literal imports for
  Nuitka (E160, E234).
- output-format.md: the verdict line is the same with the Windows stage skipped (E025, E219).
- pytest-and-markers.md: session fixtures run once per xdist worker (E026).
- gate-enforcement.md: cross-module env runner and the filter remedy; standalone envcheck (E024).
- troubleshooting.md: `make build` cleans `dist/`, sdist honours only the root `.gitignore`
  (E037), the `local_share_root` refusal.

- [x] Decisions: none - additions describe measured bmk behaviour; no rule removed or reversed
- [x] Ledger read (`skill_decisions.py show devops-bmk`); `check devops-bmk` reports 0 findings.
- [x] Verified against bmk 3.40.0 source (origin/master): `rel` pipeline orders in the registry,
      `[release] Tag {tag} already exists locally` (`helpers/_release.py:339`), the gate messages
      in `windows/gate.py` (`is not below windows.local_share_root`, `no verdict from the agent`)
      and `ssh_runner._transport_detail` (`ssh exited N without a verdict from the agent`),
      `BMK_SKIP_WINDOWS` skip line, pytest verbosity per mode, `_sync_initconf` version-only regex,
      `[tool.clean]` patterns include `dist`, nuitka release refusing untracked files.
- [x] Measured: hatchling sdist ignores nested `.gitignore` and `.git/info/exclude`; envcheck run
      standalone with the quoted command (rc 1, one `unknown` finding on a cross-module runner).
- [x] Template release workflow read: titles `PyPI API token present`, `No PyPI Trusted Publisher`.
- [x] Not measured: a Nuitka build with `--include-distribution-metadata` (E045, from the entry's
      evidence), `git worktree add --relative-paths` read by git on the Windows host.
- [x] Width and fence check over the added lines: no line over 100 columns, ASCII only.
- [x] GREEN, haiku text-only probe, 4 scenarios: put the post-release copy in
      `[tool.bmk.pipelines.rel]` at order 20 and made it repeatable ("A second `make release` of
      the same version finds the tag ... runs the stage again"); refused to report "tested on
      Windows" from the JSON verdict and ran text mode or `make test-windows`; repaired the main
      checkout with the `git diff --cached --quiet <old>` steps; treated the token refusal as not
      burned and ran `gh run rerun <run-id> --failed`.
- [x] Probe gaps: "how to find `<old>`" closed (`git reflog show <branch>` added). "Which PyPI
      endpoints" declined: the previous bullet of release-and-push.md names both. "What if the
      overlay stage itself fails" declined: the stage is the project's own script.
- [x] Twin `skills/devops-bmk` in the bmk repo updated in an uncommitted worktree;
      `repo-gate.py --mirror-of` reports in sync, and a planted extra line made it report drift.
