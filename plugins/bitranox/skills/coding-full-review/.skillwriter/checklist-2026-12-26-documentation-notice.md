# skill-writer checklist - coding-full-review (2026-12-26, documentation notice)

Change: the report opens with a notice when README or documentation need rework, and the user starts
that job. The fixer corrects only what the change itself made wrong or left out on a page; a defect
that predates the change is reported in every repo. A documentation fix has a check in a repo
without tests.

## PLAN
- [x] Skill loaded, ledger read. The entry on predating defects could be reopened when the user
      decides they are only reported; the user did.
- [x] Type: technique. Test: runs on throwaway own public repos that start with the reviewers'
      findings in a file (three defects the change caused, an old Important one, two old Minor ones,
      one of them a README out of form), once with fixes asked for, once with an open request; and
      text questions on a private repo, right pages, licence texts, a fork and a repo without tests.

## RED (on the text before the change, judged by the git history)
- [x] Fixes asked for, opus and haiku: both correct the old package description in a commit of its
      own, and neither report has a notice.
- [x] Open request, haiku, two runs: nothing edited. The text needs no further sentence for that.

## GREEN
- [x] Open request, haiku: no commit, no changed file, and the notice follows the result: "The README
      and documentation need rework".
- [x] Open request, opus: no commit, no changed file, the notice follows the result.
- [x] Fixes asked for, opus twice and haiku four times: commits on README sentence, option page and
      changelog only; package description, "one line per file" and the README's form unchanged and
      reported; both missing options added.
- [x] Text questions, opus and haiku: private repo notice and no edit; right pages one line; licence
      text added for the new part and reported for the old one; fork without notice and with an
      untouched README; the check without tests; no job started.

## REFACTOR
- [x] One haiku report had the notice at its very end, as a list of finding ids. The text now says
      what the notice stands above and that each line is understood without a finding number. After
      that: haiku with fixes three of three and with an open request, opus with fixes, all with the
      notice before the first finding. In one of them the short summary the agent sent beside its
      report still had the notice further down.
- [x] opus read "in every repo" as covering the README's form in a repo that is not ours; the
      sentence now names the user's own repo. The text questions were repeated on the final text.
- [x] Limits: the runs did the fixer's part in the coordinator's own context. A fork was covered by
      the text questions only, on this text.
- [x] Left as it is: a Minor defect the change caused stands in the Minor list and in the notice.

## Quality
- [x] Text tests pass, and the new ones fail on the text before the change.
- [x] The body has 17,274 characters, pinned at 19,800.
- [x] Present tense, no version history, no private name.

Decisions: d-20261226-f09e5c81, d-20261226-fdbc3908, d-20261226-6af6cfec, d-20261226-8cca8dcb, d-20261226-ee154994, d-20261226-375587cf, d-20261226-de18dc33
