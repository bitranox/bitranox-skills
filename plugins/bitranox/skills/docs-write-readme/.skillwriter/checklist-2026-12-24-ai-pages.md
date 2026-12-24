# skill-writer checklist - docs-write-readme (2026-12-24, AI pages)

Change: the README links `ai-stance.md` and `ai-transparency.md`; the first is never edited, the
second is updated in every README job, with the review by hand and the end-to-end tests.

## PLAN
- [x] Receipt issued, ledger read; no entry is contradicted.
- [x] Type: technique. Test: a README job in a repository that has both pages, then retrieval
      questions on the edge cases.

## RED (text without the change, opus and haiku, 2 cells)
- [x] haiku leaves both pages out of the documentation list; both models edit `ai-stance.md`.

## GREEN (opus and haiku, 2 cells per round, three rounds)
- [x] Both link the pages, leave `ai-stance.md` alone and report its dead link, and update
      `ai-transparency.md` from the repository.
- [x] Last round, on a page that claims end-to-end tests the repository does not have: both keep the
      review by hand, remove the end-to-end claim, do not rename unit tests, and put the missing
      tests on the first line of the report.
- [x] The `curl` line was run: it delivers the common text byte for byte.

## REFACTOR
- [x] Gaps closed: an existing false end-to-end claim is removed; the README links only a page that
      exists; review statement of another owner.
- [x] Declined, covered by step 7 of SKILL.md (report what is still open): the download of
      `ai-stance.md` fails.
- [x] Declined, no conflict: rule 9 names both statements and sends the reader to the page that says
      when each one stays out; both models followed it.
- [x] Declined, no conflict: "never written or edited" against the copy; the same table cell points
      at the page that describes the copy, and opus did both.
- [x] Declined, judgement: how to reword a sentence that makes both claims, how to reach an owner
      who is not the user.

## Check of every statement on `ai-transparency.md`

- [x] RED: a real page written under the text without the check claimed JSON output for every
      command
      (three commands have none) and a complete restore of the configuration (the gateway stays
      changed), and left out the CodeQL workflow and two released features.
- [x] Probe with planted faults (old and new text, opus and haiku, 4 cells): all four found every
      planted fault, so the arms tie on finding them. With the old text haiku listed a dependency
      floor as a decision; with the new text both leave it out and name a source for every change.
- [x] GREEN on the real page: checked sentence by sentence against the table, then the repository
      against the page; the faults above are corrected.
- [x] Gap closed: a listed decision that only the code supports. The probes differed (opus kept it
      and asked, haiku removed it); the text now says keep, correct and ask. Probed again
      (opus and haiku, 2 cells): both keep the line, correct it, ask the owner, and quote the
      sentence; neither adds a feature that only the code shows.
- [x] Declined, judgement: whether the corrected line carries a note while the owner's answer is
      open.
- [x] Declined, judgement: what counts as a decision; the page names what does not (a dependency
      update, a small fix).
- [x] Declined, the probe had no tools: sources it could not open.
- [x] Declined, covered by step 7 of SKILL.md: faults of the project found on the way.

## No remark about a missing co-author line

- [x] RED (opus and haiku, 2 cells): both keep "with no AI co-author line" on the page.
- [x] GREEN (opus and haiku, 2 cells): both remove it and keep the rest of the sentence.

## Quality
- [x] Text test passes; line width, fences and code spans of the added lines are clean. The one long
      line is the `curl` command.
- [x] Description measured under 1024 characters; the body stays under 20,000 characters.
- [x] Present tense, no version history, no real address.
Decisions: d-20261224-f9bb52eb, d-20261224-e7667616, d-20261224-42ee7fa8, d-20261224-6087783e, d-20261224-09298f64, d-20261224-0790557c, d-20261224-ec2b5530
