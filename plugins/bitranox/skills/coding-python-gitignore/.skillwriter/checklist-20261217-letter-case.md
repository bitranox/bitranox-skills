# skill-writer checklist - coding-python-gitignore (2026-12-17, upper and lower case)

A new section "Upper and lower case": which operating systems count case by default, that igittigitt
reads no git configuration, `fold_case` on both parsers, its limits on Windows and in the CLI, and
the details of folding. The "Key methods" list points to it. The twin in
`libs/igittigitt/skills/python-gitignore/` carries the same text; it differs only in `name` and the
self-install blockquote (checked with `diff`).

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read in a worktree at origin/master (`show --kind rejected,removed --full` and `show`).
      Rejected d-20261126-f395b15b respected: the text states current behaviour, no release notes.
      No live rule's anchor is touched.
- [x] Skill type: reference. Test: retrieval questions answered by quote or NONE, plus `Skill gaps`.
- [x] Scope: one section and one list line. Frontmatter unchanged.

## Ground truth
- [x] igittigitt (master, the code 2.8.0 ships) and git 2.53 (`check-ignore`, `core.ignorecase` true
      and false, Linux) agree on `x[A]y`, `x[A-C]y`, `x[[:upper:]]y`, `[Ll]og` and `Ä.log`, 2 to 3
      names each.
- [x] `fold_case` is keyword-only on `IgnoreParser` and `IncludeParser` (read from the signatures);
      its default is true only on macOS; the CLI builds both parsers without it.
- [x] `git config --type=bool core.ignorecase` prints nothing (exit 1) when unset, `true` when set.
- [x] wcmatch with Windows rules matches `*.log` to `A.LOG`, `[A]x` to `ax` and `Ä.log` to `ä.log`,
      so the folding details are stated for macOS and Linux only. Not run on Windows or macOS.

## RED
- [x] opus and haiku (headless, tools off) given the old text: the macOS, Windows, CLI and
      include-mode questions all answered NONE in both tiers; the pattern for both cases NONE on
      haiku and by inference on opus. The control (trailing spaces) answered with a quote.

## GREEN
- [x] opus and haiku given the new text: all questions answered correctly with a quote; the control
      answer is unchanged.
- [x] Gaps closed: the default value, how to read the repository's setting, a full example line, the
      CLI's behaviour, capitals in brackets, a pointer from "Key methods".

## REFACTOR
- [x] Re-probe, both tiers, with four more questions: haiku read "keyword-only" and the default as
      `IncludeParser`'s alone, and both tiers found the Windows default contradictory. The bullet
      names both parsers, and the Windows bullet follows it.
- [x] Final probe on the shipped text, both tiers, eleven questions: all right, each with a quote.
- [x] Declined: a CLI workaround for a case-sensitive volume - the section names the library option
      and says the CLI has none.
- [x] Declined: what `fold_case=True` does on Windows, and other operating systems - not measured
      there, so the text makes no claim.
- [x] Declined: the description's "100% git-compatible" - the section states the one condition, the
      repository's `core.ignorecase`.
- [x] Declined: why `[Ll]` works while `[A]` does not - the section says to list both cases.
- [x] Added lines checked for width (<= 100) and fences; the paragraph after the insertion starts its
      own section and refers to nothing above it.
- [x] On-invoke size about 7.3k tokens, under the limit.
- [x] Tiers: opus and haiku, 4 rounds (RED, GREEN, re-probe, final probe).
- Decisions: d-20261217-155ab192, d-20261217-3e8f326d
