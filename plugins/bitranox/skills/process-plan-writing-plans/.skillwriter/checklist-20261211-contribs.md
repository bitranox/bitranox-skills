# checklist - edit: proving-the-plan reference page (more run traps, drafter fan-outs, branches)

New page `references/proving-the-plan.md` with: a child process given its own environment drops
`PYTHONPATH` (editable install or an older release in `site-packages`); prove on every axis the
release gate covers (floor Python, every typed platform, `pathlib` paths); a gate stage the
scratch clone cannot reach is NOT RUN; edit-anchor fragments fenced `text`; generated blocks
stripped with `rstrip("\n")` only; drafter fan-outs (binding decomposition file, sequential
drafters share one clone, parallel drafters one clone and venv each, pristine per-commit final
proof, behaviour claims checked against code, drafts copied out of the scratchpad); minimal fix
rounds on a plan with the diff verified by the author; per-group branches checked by cherry-pick
alone; files with a twin in another repo scheduled for both copies. SKILL.md gains two pointers
(File Structure, Self-Review item 9) and the delegated runner gets the page.

Entries: E028, E031, E075, E124, E195, E196, E198, E199, E209, E216, E218, E228 (E028 and E199
merged into one trap, E195 and E196 into one, E031 and E198 into one section).

- [x] Decisions: none - new reference-page rules, no recorded decision reversed or rejected

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit; no
      entry touches these rules.
- [x] Text probe (haiku, baseline-probe) on the pre-edit File Structure and item 9 text with nine
      scenarios: every scenario answered NONE for a governing line (child env, clone location,
      drafter clone count, branch strategy, twins, drafter claims, fix-round stop rule).

## GREEN

- [x] Same nine scenarios on the edited excerpt plus the page, haiku: each answer quotes the new
      line, e.g. "check the child's environment first; forward `PYTHONPATH` in the scratch clone
      only", "report the stage as NOT RUN", "strip only trailing NEWLINES", "Parallel drafters
      each get their OWN scratch clone and venv", "cherry-pick each group's commits ALONE onto
      the base", "schedules the edit for BOTH copies in one release", "read the branch that
      decides it", "verify that diff yourself".
- [x] Claims executed: a unified diff ending on a whitespace-only context line, written with
      `rstrip()`, makes `git apply --check` exit 128 (corrupt patch), with `rstrip("\n")` exit 0;
      bmk's Windows gate source refuses a project "not below windows.local_share_root"; bmk's
      matrix helper documents that `make test` gates one venv (the newest Python) and
      `make test-all` each declared minor, with `--pythonplatform` per declared OS.

## REFACTOR

- [x] Declined gap: the cross-repo commit order for a mirrored skill (owned by the marketplace
      repo's CLAUDE.md).
- [x] Declined gap: which platforms a given gate types (read from the repo's gate, per project).
- [x] Added lines: none over 100 columns, ASCII only; `skill_decisions.py check` 0 findings;
      `test_plan_design_skills_text.py` and `test_plan_executor_modes_text.py` pass (36).
- [x] On-invoke size 11.1k before, 11.3k after: the skill was already past the 10,000 split
      threshold; the bulk of this change went to the reference page, and the split itself is left
      for its own change.
