# meta-skill-writer: a dollar sign before a digit is an argument placeholder

Executed:
- A probe skill invoked with two words: `$0` and `$1` were filled, `$7`, `"${1}"` and `$(1)`
  stayed.
- The history finder in this skill uses `"${1}"` and `"${2}"`; no `$` before a digit is left in
  the file outside the paragraph that explains the rule.

Gaps declined:
- How arguments are split into words, and numbers of two digits: the skills doc owns that.
- `$(2)` for a second awk field: both tiers extended the pattern correctly.

- [x] Step 0b: `skill_decisions.py show` ran in a worktree at the origin default branch before the
      first edit; no rejected or removed decision concerns this change, and `check` reports no
      finding.
- [x] RED: 3 questions on `opus` and `haiku` against the text at HEAD (2 cells). `haiku` found
      nothing; `opus` answered from general knowledge and quoted NONE for all three.
- [x] GREEN: the same questions on both tiers with the new text (2 cells): both tiers name the
      problem, write `"${1}"` and `$(2)`, and refuse the backslash in code.
- [x] Every dispatch asked for a `Skill gaps` section; each gap is closed or declined above.
- [x] Width, split code span, non-ASCII and version-history checks over the added lines: no
      finding.
- [x] The rules are the approved ones (user decision 2026-12-30); a closed gap only makes one of
      them executable.
- [x] Decisions: d-20261230-aafe0dba
