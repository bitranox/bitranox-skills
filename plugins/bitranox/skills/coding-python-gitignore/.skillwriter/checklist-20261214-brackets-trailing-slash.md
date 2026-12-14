# skill-writer checklist - coding-python-gitignore (2026-12-14, brackets and trailing slash)

igittigitt now matches git on bracket expressions that list a `/` or hold a reversed range, on a
rule line ending in `\/` or `//`, and on Windows reads an escaped backslash as git for Windows
does. The skill states the two rule-line facts readers meet (`\/`, Windows `\\`) and names the
bracket cases where pathspec differs from git. The twin in
`libs/igittigitt/skills/python-gitignore/` carries the same text; it differs only in `name` and
the self-install blockquote (checked with `diff`, since `repo-gate.py --mirrors` reads the
igittigitt main checkout, which gets the change when the igittigitt branch lands).

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read in a worktree at origin/master (`show --kind rejected,removed --full` and
      `show`). Rejected d-20261126-f395b15b respected: no release-history wording, the text states
      current behaviour. No live rule's anchor is touched.
- [x] Skill type: reference. Test: retrieval questions answered by quote or NONE, plus `Skill gaps`.
- [x] Scope: the pathspec paragraph and the rule-line section. Frontmatter unchanged.

## Ground truth
- [x] git oracle (git check-ignore, Linux), 19 cases / 37 paths, pathspec 1.1.1 and
      gitignore_parser 0.1.13: `[d/]` `d/f` and `src/[!/]` `src/a` ignored by git, not by
      pathspec; pathspec raises on reading `[-c-a]` (PatternError) and `foo\/`
      (GitIgnorePatternError); git ignores nothing for `foo\/`.
- [x] git 2.56.1.windows.2 on a Windows VM: `a\\b` matches nothing, `[!\\]` matches `x`,
      `[c\\]x` matches `cx` and not `dx`; igittigitt's cross-OS test failed on the old matcher and
      passes on the new one there.
- [x] The added snippet executed: `add_rule(r"lone\/")` then `match` on `lone` (dir and file),
      `lone/x` and `lone\` all returned False.

## RED
- [x] opus and haiku (headless, tools off) given the old text: Q1 (`build\/`), Q2 (`a\\b` on
      Windows) and Q3 (`[d/]` pathspec vs git) all answered NONE in both tiers. Both also flagged
      "Windows allows no trailing space, tab or backslash" as reading like a trailing-only ban.

## GREEN
- [x] opus and haiku given the new text: Q1 nothing ignored, Q2 nothing ignored, Q3 they disagree,
      each with a direct quote of the new sentence.
- [x] Gap closed: what `\\` inside a bracket does on Windows (added "a `\\` inside a bracket adds
      no character to it (`[c\\]x` matches only `cx`)").
- [x] Gap closed: why git matches `d/f` with `[d/]` (added "`[d/]` matches the directory `d`").
- [x] Gap closed: the Windows name rule now reads "no backslash or tab anywhere in a file name,
      and no trailing space".

## REFACTOR
- [x] Re-probe on the final text, both tiers, Q1-Q5 (Q4 `[c\\]x`, Q5 is `d` itself ignored): all
      answered with quotes. A haiku quote-back on the reworded bracket clause found no
      contradiction.
- [x] Declined: "the text never says what git does with `build\/`" - covered at the head of the
      section, "read a rule line exactly as git reads it", and in the clause itself ("since git
      takes one trailing `/` off").
- [x] Declined: whether a plain file `d` matches `[d/]` - general gitignore semantics (a pattern
      without a trailing `/` matches files too), outside this change.
- [x] Declined: a single `\` before an ordinary character on Windows - the general escape rule
      already covers it.
- [x] Added lines checked for width (<= 100) and fence closure; the paragraph after each insertion
      read for re-bound references ("It keeps" still names pathspec).
- [x] Tiers: opus and haiku, 3 rounds (RED, GREEN, re-probe) plus one haiku quote-back.
- Decisions: d-20261214-985467a3, d-20261214-733f682f
