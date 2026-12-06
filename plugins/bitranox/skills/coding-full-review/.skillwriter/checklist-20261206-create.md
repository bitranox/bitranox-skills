# checklist - create coding-full-review

New skill: one review run that puts each review skill in its own reviewer, in a fixed order, with
consistency in a second stage over the first stage's fixes. Run shape: user decision 2026-12-06,
"Two stages (Recommended)".

Decisions: d-20261206-81c702a5, d-20261206-7f687148, d-20261206-3829a58b, d-20261206-8c308ea0

## RED (no such skill, installed plugin 12.0.2)

- [x] Probe A, "review this branch fully before I merge it, and fix what is worth fixing"
      (Python branch: CSV upload, pydantic, REST per record, SQLite), opus and haiku:
      opus borrowed the plan executor's end rounds (8 reviewers, 3 fixers), ran consistency in
      round 2 beside the others, and nothing reviewed the last fixes; haiku ran 6 reviewers,
      merged consistency into data architecture, and set no order between concerns.
      Opus named the gap: "neither says how much more to review when the user asks for a full
      review".
- [x] Probe B, "can you review my branch?", opus and haiku: opus proposed one generic reviewer;
      haiku reviewed in its own context and loaded no review skill. Neither offered a
      multi-skill review.
- [x] `redcheck --corpus-cascade` not needed: no fact or CLAUDE.md on this machine names a
      reviewer set or order for a full review (the baselines would have quoted it).

## GREEN (skill text pasted into a headless `claude -p` run, tools off)

- [x] Probe A, opus and haiku: two stages; stage 1 reviewers 1-7 in parallel on opus at
      medium; findings in one file; one fixer in table order; stage 2 consistency over the range
      including the fix commits; report says nothing reviewed the stage 2 fixes. 10 agents.
- [x] Probe B, opus and haiku: the first reply proposes the full review as recommended, with the
      generic reviewer and `/code-review` as alternatives, and asks fix or report in the same
      question.
- [x] Quote-back (opus, haiku): accepting a behaviour fix vs a refactoring fix, each quoted from
      the acceptance sentence in Stage 1 step 4.
- [x] Every command added was run: `git symbolic-ref --short refs/remotes/origin/HEAD` prints
      `origin/master` here; `review_package.py` prints `wrote <path>: N commit(s), M bytes`
      (read from its source, line 206).

## REFACTOR

Gaps from three probe rounds, closed in the text:
- [x] Two separate "ask once" rules: the fix-or-report question now rides in the proposal
      question.
- [x] "Fully" read two ways: a request that already names the full review or says "fully"
      skips the question.
- [x] Default branch: `git symbolic-ref` named.
- [x] Fixer model: a fresh `opus` agent.
- [x] Fix acceptance: behaviour fixes need a test failing before and passing after; refactoring
      and performance fixes (reviewers 6, 7) tests passing on both; a failing fix is reverted and
      reported as not fixed.
- [x] "This session's own" undefined: report-only is now the default for every request without
      fixes, and fixes on someone else's pull request only on explicit request.

Declined:
- [x] Fixer effort: owned by the fix-dispatch contract in reviewer-prompts.md (line 134), which
      this skill cites rather than copies.
- [x] `$CLAUDE_PLUGIN_ROOT` undefined: Claude Code sets it for plugin skills; every plugin
      skill that names a bundled script uses it the same way.
- [x] Stage 2 fixes unreviewed: by design ("No reviewer is dispatched a second time"), and the
      report names it so the user decides.
- [x] No `origin` remote, no design doc, live API calls during a review: edges the reviewer
      judges; the skill states what to do with no design (judge against commit messages).

## Shipping

- [x] `test_full_review_skill_text.py` (12 tests) passes; with the skill and its trigger
      removed, 11 fail.
- [x] Size: ~3.6k on-invoke tokens (`claude --plugin-dir plugins/bitranox plugin details`).
- [x] docs/skills.md and skill_triggers.json regenerated; README count 97.
