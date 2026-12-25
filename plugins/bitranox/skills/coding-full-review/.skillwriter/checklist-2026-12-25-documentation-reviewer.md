# skill-writer checklist - coding-full-review (2026-12-25, docs-write-readme as reviewer 10)

Change: reviewer 10 loads docs-write-readme and follows its references/review.md; the section "The
documentation reviewer (10)" is gone. Whose repo it is gets settled before the first dispatch and
binds every fixer.

## PLAN
- [x] Skill loaded, ledger read. The entry on the documentation reviewer could be reopened when a
      review skill checks completeness and executes examples; that is the case, and the user decided
      it. The rejected entries (documentation in consistency, documentation in stage 1) stand.
- [x] Type: technique. Test: six questions to the coordinator (dispatch of reviewer 10, the stage 2
      and the stage 1 fixer in a pull request to another project, four findings only the user can
      act on, report only, the report), and two fixer runs on throwaway repos.

## RED (opus and haiku, on the text before the change)
- [x] Both paste the section into the dispatch and name no skill.
- [x] Text probe, stage 2 fixer in a pull request to another project: both tiers fix the README
      sentence and the older defect. "The text makes no exception for a project the user does not
      own" (opus).

## GREEN
- [x] Dispatch, opus and haiku: both paths, the second one followed, beginning with the scope check;
      also in report-only mode.
- [x] Fixer runs, somebody else's repo (haiku) and a fork (opus): two commits each, on the option
      page and the changelog; README and package description untouched and reported.
- [x] Licence texts, opus and haiku: the fixer adds one whose source is reachable, and reports one
      whose source is gone or that needs a change in pyproject.toml.
- [x] Topics, badge account, GPL font and ai-stance.md go into the report on both tiers.

## REFACTOR
- [x] The scope check stands before the first dispatch, because the stage 1 fixer can make a README
      false too.
- [x] RED for the fixer is a text probe only; the two fixer runs have no counterpart on the old
      text. They ran before the sentences on licence texts, which only the text probes cover.
- [x] Both tiers found no acceptance check for an added licence text: it has to equal its source.
- [x] Left as it is: finding ids in commits that end up in somebody else's project; whether the
      stage 1 fixer updates other pages its own fix makes false.

## Quality
- [x] Text tests pass, and the new ones fail on the text before the change.
- [x] The body is below 20,000 characters.
- [x] Present tense, no version history, no private name.

Decisions: d-20261225-8c6761d1, d-20261225-39f06996, d-20261225-6ded35da, d-20261225-2d5f5d6e, d-20261225-d2c010f5, d-20261225-fb4f8a94, d-20261225-b4904b91
