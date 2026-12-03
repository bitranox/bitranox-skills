# Review checklist - make push raises outdated floors instead of refusing them (2026-12-03)

Change: the text follows a bmk code change. The push pipeline's first stage (`update_deps`, order
10) now runs the `deps_update` pipeline instead of the bare `deps` check, so it raises outdated
floors, upgrades `uv.lock` and re-syncs the venv, as `make test` does. Edited: the venv paragraph
in "The project venv `.venv`" (`make test` and `make push` are the exception), the section 3
bullet on `push` (rewritten), the release-cascade bullet (block names), the JSON-mode paragraph on
the `deps` check (no longer said to run under `make push`), and the troubleshooting row (the old
`[deps] (exit code: 1)` row replaced by the remaining `[deps_update]` failure). Frontmatter
unchanged.

## PLAN
- [x] Skill type: reference. Test: a text coverage check of the pre-edit file (RED) and a
      quote-back of the edited passages by a text-only probe, two rounds (GREEN).
- [x] Ledger read (`grep -i push .skillwriter/decisions.jsonl`): no entry about push's deps check;
      the one push entry (gate rewrites after the commit it gates) is not touched by this change.

## RED
- [x] `git show ffdf14c:skills/devops-bmk/SKILL.md`: one line "`push` starts with a `deps` check"
      saying push FAILS on a floor behind the latest release, and one troubleshooting row
      "`make push` fails at `[deps] (exit code: 1)`" telling the reader to run `bmk deps --update`
      first. Both are false once the code change lands.
- [x] Code: `git show ffdf14c:src/bmk/adapters/stagerunner/registry.py` line 208 reads
      `Stage("update_deps", 10, PipelineAction("deps"))`; the new test
      `test_the_first_stage_raises_an_outdated_floor_instead_of_refusing_it[push]` failed on it and
      passed for `[test]`.

## GREEN
- [x] Code after the change: `Stage("update_deps", 10, PipelineAction("deps_update"))`; the test
      passes for both pipelines; bmk's full `make test` (Windows stage included) passed on the fix.
- [x] Cooldown behaviour read in `helpers/_dependencies.py` (`_hold_to_supported_python`
      docstring, lines 925-945): a release still inside the `[tool.uv]` cooldown is UP-TO-DATE,
      not due; exempt (own) packages take their newest release. The text states exactly that.
- [x] `git add -A` in the push's commit read in `git_ops.commit` (line 111).
- [x] Quote-back round 1, opus text-only probe, 5 questions: gaps found - "a release minutes old"
      ignored the cooldown, the release-cascade sentence named the inner block only, the
      troubleshooting row's "PyPI lists it" was ambiguous (the JSON API already lists it). All
      three reworded.
- [x] Quote-back round 2 on the reworded text, same tier, 5 questions: every answer a direct quote
      and correct (cooldown not raised to, push not stopped; admitted release raised and
      committed; outer `[update_deps]` / inner `[deps_update]`; keep the raised floor and re-run
      once the simple index lists it; the stage runs alone because build reads pyproject.toml).
      It flagged a pointer "see the next point" for exact pins that already pointed at the wrong
      bullet before this change, and that bullet 1 hid the own-package exemption: both fixed.

## REFACTOR
- [x] Declined from round 2: a command to query the two PyPI endpoints and a retry cadence (the
      cascade bullet names both URLs; polling is the caller's choice); a remedy for a failed
      re-sync (the JSON-mode paragraph routes it to the `[venv]` report, which has its own
      table); "Not your edit" beside "keep the raised floor" (it means the failure is not caused
      by the reader's code change).
- [x] Width check over the added lines: none over 100 columns outside table rows; no split code
      spans; ASCII only; no private host, path or history wording added.
- [x] Decisions: none - the text follows a code change in bmk's push pipeline; no new rule.
