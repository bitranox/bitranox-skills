# skill-writer checklist - coding-python-gitignore (2026-12-15, rule lines that match no path)

The rule-line section lists three more kinds of line that match no path in git and in igittigitt:
a `[` that is never closed, a named class git does not know, an empty path segment. The pathspec
paragraph says that pathspec does not know named classes. The twin in
`libs/igittigitt/skills/python-gitignore/` carries the same text; it differs only in `name` and the
self-install blockquote (checked with `diff`).

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read in a worktree at origin/master (`show --kind rejected,removed --full` and `show`).
      Rejected d-20261126-f395b15b respected: the text states current behaviour, no release notes.
      No live rule's anchor is touched.
- [x] Skill type: reference. Test: retrieval questions answered by quote or NONE, plus `Skill gaps`.
- [x] Scope: the pathspec paragraph and the rule-line section. Frontmatter unchanged.

## Ground truth
- [x] git 2.53 (`check-ignore --no-index`, Linux), igittigitt 2.7.7 from PyPI and pathspec 1.1.1 run
      on every claim: `a[b`, `[[:word:]]`, `[[:foo:]]`, `[a[:word:]]`, `src//build` and `//a` match
      nothing in git and igittigitt; `a\[b`, `[[:alnum:]_]`, `[[:digit:]]x`, `[[:alpha:]]x` and each
      of the 12 listed classes match in both. pathspec matches none of the
      valid named-class patterns on those names.

## RED
- [x] opus and haiku (headless, tools off) given the old text: `a[b`, `[[:word:]]`, `src//build` and
      pathspec on `[[:alpha:]]x` all answered NONE in both tiers; `a\[b` only by inference from the
      general escape rule. Control question (`[c\\]x` on Windows) answered with a quote.

## GREEN
- [x] opus and haiku given the new text: all five answered correctly with a direct quote; the
      control answer is unchanged.
- [x] Gap closed: "character classes" could be read as any `[...]`; the text says named classes and
      gives two.
- [x] Gap closed: whether an unknown class spoils a bracket that also lists characters (added
      `[a[:word:]]`, "anywhere in the pattern").
- [x] Gap closed: no example of a class that works (added `[[:digit:]]x` matches `1x`).
- [x] Gap closed: no replacement for the dead lines (added `[[:alnum:]_]` and "Write one `/`").

## REFACTOR
- [x] Re-probe, both tiers, ten questions: every question on the changed text answered with a quote.
      After it, "write `[[:alnum:]_]`" gained "for `[[:word:]]`", the one gap that re-probe named on
      the changed text.
- [x] Declined: how to find lines that match nothing in an existing file - no such command exists in
      git or igittigitt; a feature, not a text gap.
- [x] Declined: what pathspec does with the three dead lines, and whether it supports a plain bracket
      (`[co]`) - the paragraph lists differences from git, not pathspec's feature set.
- [x] Declined: `[c\\]x` outside Windows - the general escape rule at the head of the section ("`\\`
      is one literal backslash") covers it.
- [x] Added lines checked for width (<= 100) and fences; the list after the insertion got its own
      lead-in ("Loading rules:") so it does not read as more lines that match nothing.
- [x] Tiers: opus and haiku, 3 rounds (RED, GREEN, re-probe).
- Decisions: d-20261215-df83bb18, d-20261215-53724575
