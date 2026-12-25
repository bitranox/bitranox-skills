# skill-writer checklist - docs-write-readme (2026-12-25, two licence decisions)

Change: an MPL or LGPL module that only uv installs is reported without a question, and an open
licence question does not hold back a release the user approved.

## PLAN
- [x] Skill loaded, ledger read. The entry on what the user decides could be reopened when the user
      names licences that need no question; that is the case, and the new entry supersedes it.
- [x] Type: technique. Test: eight questions about seven installed modules (BSD, MPL, LGPL, GPL, EPL,
      no licence, a choice), an exe with an MPL module and one without a licence, releases with and
      without the user's approval, an icon without a licence in a wheel, and a published release.

## RED (text without the change, opus and haiku)
- [x] Both ask about the installed MPL and LGPL modules.
- [x] Both keep the exe out of an approved release and hold the release with the icon, and both
      quote "so we may not ship it".

## GREEN (opus and haiku, 2 cells per round)
- [x] Round 1: no question for the installed MPL and LGPL modules, one for the same MPL module inside
      the exe; GPL, EPL and no licence are still asked about; the approved releases go out complete
      with the question open; without an approval nothing is released.
- [x] Round 2, on the text with EPL named and "also when the part has no licence" added: the same.
      After it only line breaks changed.

## REFACTOR
- [x] Gaps closed: haiku could not tell whether EPL is copyleft; a choice whose better side needs no
      question; an unlicensed part in an approved release.
- [x] "We may not ship it" became the legal fact alone: no licence means no permission to pass the
      part on.
- [x] Declined, for the owner to decide: what happens to programs already published, and whether
      missing notices hold back a release.
- [x] Shortened in SKILL.md to make room: one row of the page table and one of "Common mistakes".

## Quality
- [x] Text test and the script's tests pass; width, fences and code spans of the added lines are
      clean.
- [x] The body is 19,726 characters, below the pinned 19,800.
- [x] Present tense, no version history, no private name.

Decisions: d-20261225-98d3a037, d-20261225-4dac00f1
