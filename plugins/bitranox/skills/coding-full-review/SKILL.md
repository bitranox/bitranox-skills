---
name: coding-full-review
description: Use when the user asks for a review, code review or full review of their changes, a branch, a commit range or a pull request in any language, when one generic code review is not enough because the change touches untrusted input, external services, data models, tests, structure, speed and docs at once, or when review findings and the fixes they caused must be checked again for what the fixes broke.
---

# coding-full-review

## Overview

One review run over one change that puts every review skill of this plugin on it, each in its own
reviewer, in a fixed order. A single generic reviewer reads the change for many things at once and
loads none of these skills. A reviewer that loads one skill and reviews with nothing else finds
what that skill teaches.

**Core principle: the concern that every fix round degrades is reviewed last, over the fixes.**
Fixes are where new inconsistencies come from: a stale docstring, a sibling path left unchanged,
a literal standing in for a configured value. Measured in one A/B (one plan, one run per arm):
every Important consistency defect left in the reviewed arm came from a fix made after the last
review. So consistency runs in its own second stage and reads the first stage's fix commits too.

## When to use

- The user asks for a review of their branch, their changes or a pull request.
  `bitranox:process-review-requesting-code-review` proposes this skill for such a request.
- A finished feature or branch is about to be merged and touches several concerns.
- A review found defects, they were fixed, and nobody has read the fixes.

Not for: a review between the tasks of a plan run (the plan executor,
`bitranox:process-agents-subagent-driven-development`, owns those reviews); a bug-only pass (the
built-in `/code-review`); a 0-10 rating of a whole project
(`bitranox:process-review-enhance-code-quality`).

## The reviewers, in order

| # | Stage | Reviewer loads                       | Runs                                                                                                     |
|---|-------|--------------------------------------|----------------------------------------------------------------------------------------------------------|
| 1 | 1     | `bitranox:coding-input-sanitization` | when the change reads untrusted input or writes into a sink (SQL, HTML, a shell, a path)                 |
| 2 | 1     | `bitranox:coding-failure-modes`      | always, its "When you review the change" steps                                                           |
| 3 | 1     | `bitranox:coding-resilience`         | when the change depends on a network, a service, a database, a mount or the disk                         |
| 4 | 1     | `bitranox:coding-data-architecture`  | when the change adds or edits code outside its tests; a change of only prose, Markdown or tests skips it |
| 5 | 1     | `bitranox:process-test-design`       | when the change adds or edits tests                                                                      |
| 6 | 1     | `bitranox:coding-refactoring`        | always; each finding names the change and says it keeps behaviour                                        |
| 7 | 1     | `bitranox:coding-performance-review` | when the change adds or edits code outside its tests; a change of only prose, Markdown or tests skips it |
| 8 | 2     | `bitranox:coding-consistency`        | always, its "When you review the change" steps, over the whole range including the stage 1 fix commits   |

A conditional reviewer that does not run is named in the report with its reason, in one line
("no untrusted input: the change reads only its own config file"). Each of these skills routes to
its Python or Rust companion where the change's language has one; the reviewer loads that one too.
Data architecture and performance judge code that ships, so a range of only prose, Markdown or
tests gives them nothing to read; refactoring and consistency still run on it, since a move, a
duplicated paragraph or a stale sentence is theirs.

**Why this order.** The number is the priority when two stage 1 findings touch the same lines,
and the order the fixer applies them in.
- Safety first (1-3): these change behaviour, and every later concern must judge the corrected
  behaviour, not the one about to be replaced.
- Data architecture (4) before refactoring (6): it reshapes types and signatures, and
  restructuring works on top of the final types.
- Tests (5) before structure: a test that asserts nothing protects no refactoring.
- Refactoring (6) before performance (7): speed is judged on the final structure, and a
  performance fix that brings back duplication is caught in stage 2.
- Consistency (8) last, alone: see the core principle.

## Report only, or report and fix

Report only is the default: nothing is fixed unless the user asked for fixes, and on a pull
request someone else wrote, only on the user's explicit request. With nothing fixed, the order
has nothing to protect: dispatch all applicable reviewers, consistency included, at once, and
report. When the user asked for fixes, run the two stages below. When the request leaves it
open, ask in the same question that proposes this review (see
`bitranox:process-review-requesting-code-review`), never in a second one.

## Before the first dispatch

1. Fix the range: from the merge-base of the default branch and HEAD up to HEAD, or the base,
   branch or pull request the user named. Fetch first; the default branch is what
   `git symbolic-ref --short refs/remotes/origin/HEAD` names.
2. Build the review package:
   `python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/review_package.py" BASE HEAD`.
   It writes one file and prints its path; reviewers read that file, never a pasted diff.
3. Collect what the change was meant to do, by path: its design, plan or issue, and the repo's
   `USER-DECISIONS.jsonl` when it has one. With none, say so in every dispatch; reviewers then
   judge against the commit messages.
4. Read
   `$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/references/reviewer-prompts.md`.
   Its "Severity rubric" section is the scale every reviewer here rates on, the failure-modes
   reviewer included (instead of its own High, Medium and Low), and its fix-dispatch rules are the
   contract every fixer here carries.

## Stage 1

1. Dispatch the applicable reviewers 1-7 together, each to a fresh `opus` agent at effort
   `medium`, read-only on the checkout. Each dispatch says:
   - load the named skill (and its language companion) and review the whole range with it, and
     nothing else; name `$CLAUDE_PLUGIN_ROOT/skills/<skill>/SKILL.md` too, for a reviewer that
     cannot load a skill by name. The other concerns are the other reviewers' job.
   - the paths of the package, the design or plan, and the decisions file.
   - every finding gives: file and line, what is wrong, a concrete input or sequence that shows
     it, what happens then, a rating on the Severity rubric, and whether a run confirmed it or
     only reading did.
   - run code only in a `mktemp -d` directory outside the checkout; write the findings to a file
     there and report its path.
2. Write every reviewer's findings into ONE file before fixing anything (outside git, or
   git-ignored): a compaction keeps only a summary of findings that live in the conversation.
3. Confirm each finding against the code yourself; its rating is a claim until then. Merge a
   finding two reviewers both report. Where two findings touch the same lines, the lower number
   in the table above wins, and the other is judged again after the fix.
4. Dispatch ONE fixer, a fresh `opus` agent, for every confirmed Critical and Important finding,
   in table order, under
   the fix-dispatch contract from `reviewer-prompts.md`. It commits once per finding group, and
   each commit message names the finding ids it answers, so stage 2 can pair fix and finding.
   Accept a behaviour fix only when its covering test fails on the commit before the fix and
   passes on it, and a refactoring or performance fix (reviewers 6 and 7) only when the covering
   tests pass on both; a fix reported without that run is a claim. A fix that fails the check is
   reverted, and its finding goes into the report as not fixed.

## Stage 2

1. Rebuild the review package from the same base up to the new HEAD.
2. Dispatch the consistency reviewer (8) as in stage 1, and tell it also to read each stage 1 fix
   commit against the finding it answers (the findings file by path): did the fix drop an
   outcome, leave a sibling path unchanged, add a literal for a configured value, or leave prose
   that now says something false?
3. Confirm, merge, then ONE fixer for the confirmed Critical and Important findings, as in
   stage 1.

## The report

- Every finding fixed, with its commit, and every fix reverted because it failed the check.
- Every Minor finding, and every finding that did not confirm, with what you found; neither is
  fixed.
- Every reviewer that did not run, with its reason.
- That nothing reviewed the stage 2 fixer's commits, when there were any, so the user can decide
  whether they need another look.

No reviewer is dispatched a second time. A run costs up to eight reviewers and two fixers; the
cost has not been measured, so quote no figure.

## Rationalizations (these do not fly)

| Excuse                                                  | Reality                                                                                   |
|---------------------------------------------------------|-------------------------------------------------------------------------------------------|
| "One reviewer with all the lenses is cheaper"           | It loads none of these skills, and a skill named in a brief is not a skill reviewed with. |
| "Consistency can run with the others, it saves a round" | Then nothing reads the fixes, which is where its defects come from.                       |
| "No input handling here, but run sanitization anyway"   | A reviewer with nothing to review invents findings. Skip it and say why in one line.      |
| "The fixer can apply the findings in any order"         | Findings on the same lines collide; the table order decides which one shapes the code.    |
| "The reviewers rated it Important, so fix it"           | A rating is a claim. Confirm it against the code first.                                   |

## See also

- `bitranox:process-review-requesting-code-review` - a single generic reviewer, and where a user's
  review request is answered with this skill as the proposal.
- `bitranox:process-review-receiving-code-review` - handling the findings, including pushing back.
- `bitranox:process-agents-subagent-driven-development` - the review package, the severity rubric
  and the fix-dispatch contract this skill reuses.
