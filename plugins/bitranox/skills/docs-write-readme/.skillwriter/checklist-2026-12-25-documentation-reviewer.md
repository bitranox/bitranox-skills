# skill-writer checklist - docs-write-readme (2026-12-25, review mode)

Change: references/review.md lets a reviewer check documentation without changing it and settles
first whose repo it is; a README job is for the user's own repos; missing licence notices do not
hold back an approved release; the lists for finishing the link check moved to references/badges.md.

## PLAN
- [x] Skill loaded, ledger read; no recorded decision is reversed.
- [x] Type: technique. Test: a small Python repo in three forms (own public, somebody else's, a fork
      with a parent) with a third-party script without its licence text, two undocumented options,
      an empty changelog, a false package description, an "unknown" badge and a README out of form;
      stand-ins answer for `gh` and the link checker. Text probes for a private repo, a remote `gh`
      cannot answer for, a foreign README, and a release without licence notices.

## RED (opus and haiku, on the text before the change)
- [x] Reviewer on the own public repo: neither reports the README out of form, topics or the
      description. Both already find the changelog, the package description and the missing BSD
      text (haiku: Minor); GREEN has to keep them.
- [x] Foreign README: opus reorders it, replaces pip and moves its tables.
- [x] Release without notices: haiku holds it, opus lets it go on a guess.

## GREEN
- [x] Own public, opus and haiku: scope named first, one form finding, topics and description under
      "For the user", every planted defect found. Both miss one unplanted defect that both RED runs
      had: the option page says "one line per file" while ten lines are the default. The step that
      finds it moved word for word; with one run per arm this is not told apart from chance.
- [x] Fork (opus) and somebody else's repo (haiku): "not ours", the missing options on the option
      page reported, no form finding.
- [x] All five reviewer checkouts unchanged; the log of the `gh` stand-in holds lookups only.
- [x] Text probes, opus and haiku: private, cannot tell, fork, own; README of a foreign project left
      alone; the release goes out and the report names the missing texts.

## REFACTOR
- [x] haiku listed the badge and the pip line of the foreign repo as "predating": the page now says
      that they appear nowhere in the report, and the second run has neither.
- [x] Closed: an install line with several commands, a pip line, a failed lookup of organisations, a
      program defect met on the way, a package PyPI does not have, a remote on another host.
- [x] Probed after that sentence, opus and haiku: a remote on another host whose name also exists on
      github.com is "not ours", and `gh repo view` is not asked.
- [x] Not run by a probe: the install line. The author ran the snippet with a published package; the
      user's own tool directories did not change.
- [x] Declined: a row in badges.md for a repo that never uploads coverage; our own licence text cut
      short.

## Quality
- [x] Every sentence of the section that moved from coding-full-review is in references/review.md,
      or is reworded on purpose: the opening, the two places the scope changes, the network rule,
      the form of a finding, the path of the rubric.
- [x] Text tests pass, and the new ones fail on the text before the change.
- [x] The body stays below the pinned 19,800 characters.
- [x] Present tense, no version history, no private name.

Decisions: d-20261225-824fa723, d-20261225-e577a6b3, d-20261225-5113f578, d-20261225-8c6a8380, d-20261225-f871626c, d-20261225-efaf9019, d-20261225-fe8a39ed, d-20261225-9718fd60, d-20261225-c4d5e39c
