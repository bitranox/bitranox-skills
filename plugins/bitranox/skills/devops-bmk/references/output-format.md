# devops-bmk: output format in detail

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

The dependency check `deps` (`bmk deps`, `make dependencies`) runs in-process rather than as a tool
and prints nothing in JSON mode, so its `[deps] (exit code: 1)` block holds only
`(no output captured)`; `BMK_OUTPUT_FORMAT=text` shows its report. `deps_update` puts its failure
lines into its captured output, so its `[deps_update] (exit code: 1)` block names the failure in
JSON mode too: a failed re-sync shows the `[venv]` report with uv's reason, a `[tool.uv]` cooldown
uv refuses shows uv's refusal, and a failed lock upgrade is named by its step only
(`<project>: uv lock --upgrade failed after the floor update`), without uv's reason - run
`uv lock --upgrade` by hand in the project directory to see it (the floors bmk raised stay in
`pyproject.toml`, so it resolves the same manifest). `bmk deps update` / `make dependencies-update`
show that `[deps_update]` block directly; in `make test` and `make push` the first stage is
`update_deps`, which runs the `deps_update` pipeline, so the block is `[update_deps] (exit code: 1)`
with the nested `[deps_update] (exit code: 1)` block inside it.

**A passing JSON-mode log looks truncated; prove the pass, do not re-run it.** It shows the
dependency install and then almost nothing: no ruff summary, no pyright count, no pytest `passed`
line. The verdict is one line, `{"result":"pass","stages":N,"scripts":M}`, written only in JSON mode
and only on success; it counts stages and scripts, not tests, so to quote a test count read the
pytest stage's own output (`--human`). Read it as the verdict only when it is the LAST line of the
log: with `2>&1` into one file, stdout is block-buffered while stderr is not, so the two streams'
lines can land out
of order. The independent control is the coverage report: bmk deletes `coverage.xml` (the
`[tool.scripts.test] coverage-report-file` setting, which defaults to it) before pytest runs and
writes it again only after the tests AND the `fail_under` floor passed, so an mtime inside the run's
window (`ls -la --time-style=full-iso coverage.xml` against `date`) proves both. (Not for a project
tested only on Windows: its `make test` leaves `coverage.xml` alone, so an old file says nothing;
prove that run with `--human`, whose log has `Windows tests PASSED on <host>`.) Re-run only if
either check fails, and then in the FOREGROUND, whose exit status is the gate's own (a backgrounded
compound's completion notice is not). A failed run prints a `[<stage>] (exit code: N)` block per
failing stage (next paragraph): read those blocks before re-running anything. A failing `pytest`
stage (`[coverage] Tests failed`) ends the run before the floor is checked, so a red run says
nothing about coverage: while a planned failing test sits on the branch, report coverage as
UNMEASURED, never as fine.

**The verdict line cannot show whether the Windows stage ran.** `windows_tests` counts as a passed
stage when `[tool.ci].os` lists no Windows runner and when `BMK_SKIP_WINDOWS=1` skips it (that skip
writes `bmk: Windows tests skipped (BMK_SKIP_WINDOWS=1)` on stderr), so a skipped run and a run
that tested on Windows end with the same `{"result":"pass","stages":N,"scripts":M}`, and JSON mode
prints no `Windows tests PASSED on <host>` line. To prove the Windows half ran, run the gate in
text mode and require that line, or run `make test-windows` alone, whose verdict covers only the
Windows run. A project whose `[tool.ci].os` lists only Windows runners is the exception: bmk refuses
the skip there, so its passing verdict includes the Windows run, unless a pipeline overlay removed or
replaced `windows_tests`: the suite then ran on this machine.

**A stage missing from a failed run is not a stage that passed.** Order groups run one after
another and the first group with a failure ends the run, so no stage of a LATER group ran at all.
Inside the failing group every stage ran, and each failing one prints its own
`[<stage>] (exit code: N)` block while a passing one prints nothing (in the default JSON mode; text
mode streams every stage's output, but writes the same markers). So list every marker
(`grep -n '(exit code: '` on the saved log) rather than reading the tail, then place each silent
stage by its order: the same order as a marker means it ran and passed, a later order means it
never ran and tells you nothing. In `make test` every read-only check (`bandit`, `lint_imports`,
`pip_audit`, `pyright`, `pytest`, `ruff_format_check`, `ruff_lint`, `psscriptanalyzer`,
`envcheck`, and `shellcheck`, which also runs shfmt and bashate) shares order 40, so a failure
in `update_deps`, `uv_lock` or a ruff apply stage leaves all of them unrun. In `make push` the `test` stage runs that
whole pipeline inside itself, so the grep lists the outer `[test]` marker beside the inner ones
(`[pytest]`, say); place each stage by the order numbers of its own pipeline, and read a failing
`test` as nothing committed or pushed. After each fix, re-run the whole gate and expect the next
group down to fail: on a repo no gate has passed for a while, failures are stacked.

**An outdated Makefile is handled by output mode, and an unanswered terminal hangs.** Before every
command except `install`, bmk compares the Makefile's `# BMK MAKEFILE <ver>` with itself. When the
versions differ, only `BMK_OUTPUT_FORMAT` decides (`--human` and `make test-human` do not count:
the check runs before the subcommand's options are read). A Makefile NEWER than the running bmk,
left by a skipped upgrade, is rewritten back to the older version the same way; there the remedy
is to let the next `make` upgrade bmk, not the `bmk install` the stderr line suggests:

- JSON mode (the default) replaces the Makefile without asking.
- Text mode with any stdin that is not a terminal (a pipe, `</dev/null`, a CI step, `yes y |`)
  keeps the OLD Makefile, prints `run 'bmk install' to update it` on stderr, and runs the command.
- Text mode with a terminal on stdin asks `Makefile is outdated (<old> -> <new>). Update? [y/N]`
  (the arrow prints as a Unicode character) and waits for an answer, with no timeout. A
  pseudo-terminal nobody answers (a detached tmux pane, pexpect, `ssh -tt`) is a terminal, so the
  gate blocks forever before its first stage. All that time it holds bmk's shared lock on the tool
  env (`references/venv.md`), so every other repo's `make` skips its bmk upgrade with the
  `another bmk is using the shared tool environment` line until this one is answered or killed.

A hung gate looks like a slow one. When a gate shows no new output long past the suite's usual
runtime (and other repos keep skipping the bmk upgrade), read the pane's last line for the question
and look for a bmk process whose working directory is that repo and whose age is far beyond the
suite's runtime; answer or kill it rather than waiting longer. **Run unattended gates in JSON mode,
or in text mode with stdin that is not a terminal** (`BMK_OUTPUT_FORMAT=text make test </dev/null`),
and refresh an old Makefile with `bmk install`, which never asks.
