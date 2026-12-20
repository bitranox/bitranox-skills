# skill-writer checklist - coding-python-gitignore (2026-12-20, Windows base-directory case)

igittigitt now matches the folder a rule belongs to in either case on Windows, whatever
`fold_case` says, as git for Windows does. The bullet in "Upper and lower case" that said
`fold_case=False` compares the base directory's case on Windows too is replaced by two bullets: one
for Windows (only the pattern compares case) and one for every other OS (the folder compares case
too). The twin in `libs/igittigitt/skills/python-gitignore/` carries the same text.

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read (`show --kind rejected,removed --full` and `show`). The rule d-20261220-1b974aa3
      states the old behaviour; its `reopen_if` ("The base-directory comparison is made case-blind
      on Windows whatever fold_case says") is met by this release, and the new entry supersedes it.
      Rejected d-20261126-f395b15b respected: no release-history wording.
- [x] Skill type: reference. Test: retrieval questions answered with a quote or NONE, plus
      `Skill gaps`, on opus and haiku (headless, tools off, project settings only).

## Ground truth
- [x] On vm-pydev-win, the git comparison tests for a work tree and a nested `.gitignore` spelled
      in another case (`rEPO/a.log`, `rEPO/SUB/x.log`, `rEPO/SUB/y.log`, `rEPO/sub/y.log`) with
      `fold_case=False` agree with `git check-ignore` on the fixed source (4 passed) and fail on the
      old source (2 failed, both on igittigitt's answer while git ignored the path).
- [x] On Linux the same test's posix arm still expects no match for the folder spelled in another
      case (`git check-ignore` exits 128 there).

## RED (old text, both tiers)
- [x] haiku and opus answered False for `c:\repo\a.log` against `*.log` from `C:\Repo` and for
      `C:\REPO\SUB\x.log` and `C:\REPO\sub\y.log`, quoting "`fold_case=False` compares the base
      directory's case too". Both said no part of a rule ignores case with `fold_case=False`.
- [x] Gaps reported: whether rule files found by `parse_rule_files` get the same comparison, the
      drive letter, whether a folder written in the rule counts as pattern or base.

## GREEN (new text, both tiers)
- [x] haiku and opus: Q1 True/False, Q2 False, Q3 True/False/True, Q4 pattern compares case, the
      rule's folder does not; each answer quoted from the new bullets.
- [x] The RED gaps are closed in the text: "the folder of a `.gitignore` found below it, drive
      letter included" and "a folder written in the rule (`sub` in `sub/y.log`) compares case like
      the rest of it".
- [x] Gaps declined: how a leading `/` anchors a rule (git's own rule, not changed here); other
      Windows path forms (UNC, forward slashes, short names; not part of this change); how
      non-ASCII letters of a folder name fold on Windows (not measured against git for Windows, so
      the text stays silent); "does not match" read as `False` (both tiers read it right).

## REFACTOR
- [x] Width and fence check over the added lines: nothing over 100 columns, no fence opened.
- [x] The paragraph after the insertion ("The CLI has no such option ...") still refers to
      `fold_case`; the first bullet ("`fold_case=False` makes case count on every OS, Windows
      included: `*.log` then does not match `A.LOG`") still holds for the pattern.
- Decisions: d-20261220-ac8c3a28
