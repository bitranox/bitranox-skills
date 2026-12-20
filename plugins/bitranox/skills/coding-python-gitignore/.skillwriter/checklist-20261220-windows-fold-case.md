# skill-writer checklist - coding-python-gitignore (2026-12-20, case folded on Windows)

igittigitt now passes wcmatch `CASE` on every OS and turns `fold_case` on by default on Windows as
on macOS. The section "Upper and lower case" says so: the default is `True` on macOS and Windows,
`fold_case=False` makes case count on every OS, and the folding details hold on every OS. The twin
in `libs/igittigitt/skills/python-gitignore/` carries the same text (`repo-gate.py --mirrors`:
in sync).

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read in a worktree at origin/master (`show --kind rejected,removed --full` and `show`).
      Rejected d-20261126-f395b15b respected: no release notes in the text. The edit reverses
      d-20261217-155ab192 and d-20261217-3e8f326d; both `reopen_if` conditions are met (Windows
      compares case exactly under `fold_case=False` and folds as macOS does under `True`).
- [x] Skill type: reference. Test: retrieval questions answered by quote or NONE, plus `Skill gaps`.
- [x] Scope: one section. Frontmatter unchanged.

## Ground truth
- [x] On vm-pydev-win (git for Windows, Python 3.15), with the change's tests on the old source,
      15 tests of `tests/test_git_compat.py` fail, among them the default parser against
      `git init`'s own setting for `[A]x`, `[AB]x`, `x[!A]`, `\Ax` and an umlaut rule. With the
      change: 95 passed, the git comparison rounds included (case compared and case ignored).
- [x] On Linux, a test translating a rule with `FORCEWIN` and `FORCEUNIX` asserts `kelvin` matches
      neither `KELVIN` nor the Kelvin sign; with `CASE` taken out of the flags it fails (mutation
      KILLED).

## RED
- [x] opus and haiku (headless, tools off) given the old section, six questions: both answered that
      `fold_case=False` still ignores case on Windows, that the Windows default is `False`, and
      NOT STATED for `x[A]y` against `xay` and `Ä.log` against `ä.log` on Windows. The Linux control
      was answered right with a quote.

## GREEN
- [x] Both tiers given the new section: all six answered right, each with a quote. Both reported
      the `fold_case=False` answer as inferred: the sentence saying what it does was gone.
- [x] Gap closed: "`fold_case=False` makes case count on every OS, Windows included: `*.log` then
      does not match `A.LOG`." Re-probe on both tiers: answered with that quote; a range question
      (`x[A-C]y` against `xby`) answered right with a quote.
- [x] Gaps declined: how lower-case brackets, mixed ranges and negated sets behave, and why `x[A]y`
      matches nothing. They predate this edit, hold on every OS alike, and are git's wildmatch
      details; the section names the surprising cases and the form that matches both cases. Whether
      `IncludeParser` folds the same way: the section already says both parsers take `fold_case`.
- [x] GREEN against RED: no answer the old text gave right is lost (the Linux control and the
      macOS and Linux defaults are unchanged).

## Quality
- [x] No line added over 100 columns; no release-history wording; no addresses or paths.
- Decisions: d-20261220-c1e56772, d-20261220-9b2feebc
