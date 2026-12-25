# skill-writer checklist - docs-write-readme (2026-12-25, licences)

Change: must-hold rule 10 and references/licences.md: licences of the parts we ship and of the
modules the program uses. The text about GitDiagram and DeepWiki moves to
references/explore-the-code.md.

## PLAN
- [x] Skill loaded, ledger read; no rejected or removed entry is contradicted.
- [x] Type: technique. Test: eight questions about a package with a third-party icon sprite, adapted
  code, a GPL module, a module without a licence and a compiled program, and about a plain package.

## RED (text without the change, opus and haiku, 2 cells)
- [x] No licence rule is quoted by either tier. haiku writes a License section that says only MIT
  and leaves the third-party parts to the report; opus reasons its way to most answers with quote
  NONE.

## GREEN (opus and haiku, 2 cells per round)
- [x] Executed: the listing command on a real lock file and on a scratch project, with the branches
  for a git dependency, no licence, a version PyPI does not have, and no lock file; uv's error for
  an unknown extra; the listing's Python code on 3.10; the license-files example with hatchling; Nuitka's --report option in its help.
- [x] The conditions in the licence table were compared with the licence texts.
- [x] Round 1 (8 questions): both name the parts, ask the user about both modules, refuse
      "unmodified" without a checksum and leave the pyproject field alone.
- [x] Rounds 2 to 4 (13 questions): both also hold on a vanished upstream page, an unanswered
      question, a licence text missing from the wheel, and each kind of line the listing prints.
- [x] Round 3 failed on haiku: told to leave unknown facts out, it left the adapted code out of the
      License section altogether. The page now says to name every part, also when a fact about it is
      missing. Round 4, on the final text: both tiers name both parts, without "unmodified".
- [x] Round 4 reports one quote as not in the text: haiku put backslashes before its quote marks.
- [x] Routing (SKILL.md alone, 9 tasks, two rounds, 4 cells): every task goes to the right page.
- [x] The moved text (4 questions, 2 cells): GitDiagram only, no new badge, an existing badge stays,
  no CI, nothing for a private repo.

## REFACTOR
- [x] GREEN against RED in both directions: opus' results survive (asks about GPL and unknown
  licences, notices travel with the program, checksum for "unmodified", a recorded decision checked
  against the compiled program). Its advice to stop publishing the program until the answer is no
  longer spelled out in the question; the text says that the part may not be shipped.
- [x] Gaps closed: modules of a compiled program in the README; what the README says while a
  question is open; a fact nobody can find; code taken over; a decision that does not mention the
  compiled program; the text table of the license field; build settings as report-only.
- [x] Corrected: a table beside license-files is against the standard, and hatchling accepts it, so
  the text does not call it an error.
- [x] Declined, for the owner to decide: whether an open question holds back a release, and what
      happens to programs already published.
- [x] Declined, a consequence of section 4: haiku leaves the sentence about the compiled program out
      while the notices page does not exist. Missing notices are reported with a proposed fix.
- [x] Declined, judgement: how to open a finished program without a build report, how to collect the
      texts of native libraries, whether an archived copy counts as the upstream file.
- [x] Declined, covered elsewhere: the default branch in links (SKILL.md, "Absolute GitHub links
      everywhere"); the notices page is named in references/licences.md, section 2.
- [x] Declined, no conflict: "under their own licences" for a module without one; that module may
  not be in the program at all.
- [x] Declined, older than this change: a DeepWiki badge in a private repo, how long to wait for the
      first indexing.
- [x] Loss check of the move: every old line is in SKILL.md or a page, except the reworded ones.

## Quality
- [x] Text test and the script's tests pass; width, fences and code spans of the added lines are
  clean.
- [x] The body is 19,770 characters with rules 1 to 10 at the top.
- [x] Present tense, no version history, no real address.

Decisions: d-20261225-aa21512f, d-20261225-495898f3, d-20261225-1c567a82, d-20261225-110e539a, d-20261225-b1956266, d-20261225-a44ef325, d-20261225-2afa2e6c, d-20261225-642a9a69, d-20261225-7cee031a
