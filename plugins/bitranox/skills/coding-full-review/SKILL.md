---
name: coding-full-review
description: Use when the user asks for a review, code review or full review of their changes, a branch, a commit range or a pull request in any language, when one generic code review is not enough because the change touches untrusted input, external services, data models, layering, tests, structure, speed and docs at once, or when review findings and the fixes they caused must be checked again for what the fixes broke.
---

# coding-full-review

## Overview

One review run over one change that puts every review skill of this plugin on it, each in its own
reviewer, in a fixed order. The last one checks the documentation of the repo for what is wrong or
missing. A single generic reviewer reads the change for many things at once and loads none of these
skills. A reviewer that loads one skill and reviews with nothing else finds what that skill teaches.

**Core principle: the concern that every fix round degrades is reviewed last, over the fixes.**
Fixes are where new inconsistencies come from: a stale docstring, a sibling path left unchanged,
a literal standing in for a configured value. Measured in one A/B (one plan, one run per arm):
every Important consistency defect left in the reviewed arm came from a fix made after the last
review. So consistency, and documentation, which goes stale from fixes the same way, run in a
second stage of their own and read the first stage's fix commits too.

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

| #  | Stage | Reviewer loads                       | Runs                                                                                                     |
|----|-------|--------------------------------------|----------------------------------------------------------------------------------------------------------|
| 1  | 1     | `bitranox:coding-input-sanitization` | when the change reads untrusted input or writes into a sink (SQL, HTML, a shell, a path)                 |
| 2  | 1     | `bitranox:coding-failure-modes`      | always, its "When you review the change" steps                                                           |
| 3  | 1     | `bitranox:coding-resilience`         | when the change depends on a network, a service, a database, a mount or the disk                         |
| 4  | 1     | `bitranox:coding-data-architecture`  | when the change adds or edits code outside its tests; a change of only prose, Markdown or tests skips it |
| 5  | 1     | `bitranox:process-test-design`       | when the change adds or edits tests                                                                      |
| 6  | 1     | `bitranox:coding-clean-architecture` | when the change adds or edits code outside its tests; a change of only prose, Markdown or tests skips it |
| 7  | 1     | `bitranox:coding-refactoring`        | always; each finding names the change and says it keeps behaviour                                        |
| 8  | 1     | `bitranox:coding-performance-review` | when the change adds or edits code outside its tests; a change of only prose, Markdown or tests skips it |
| 9  | 2     | `bitranox:coding-consistency`        | always, its "When you review the change" steps, over the whole range including the stage 1 fix commits   |
| 10 | 2     | `bitranox:docs-write-readme`         | always, its references/review.md, over every documentation page of the repo and the stage 1 fix commits  |

A conditional reviewer that does not run is named in the report with its reason, in one line
("no untrusted input: the change reads only its own config file"). Reviewer 10 follows the page
`references/review.md` of its skill, "When you review the change", and nothing else of it unless
that page sends it there: the skill itself is for writing. In a repo that is not the user's own it
checks only the parts that page names. Each review skill in rows 1-9 routes to
a companion per language where it has one (Python or Rust, and Bash for sanitization, architecture
and refactoring); the reviewer loads the companion of EVERY language in the change. Files in a
language without one (JavaScript, CSS, SQL) it reviews with the skill itself; it never skips them.
Data architecture and performance judge code that ships, and so does architecture, so a range of
only prose, Markdown or tests gives them nothing to read; refactoring, consistency and
documentation still run on it, since a move, a duplicated paragraph or a stale sentence is theirs.

**Why this order.** The number is the priority when two stage 1 findings touch the same lines,
and the order the fixer applies them in.
- Safety first (1-3): these change behaviour, and every later concern must judge the corrected
  behaviour, not the one about to be replaced.
- Data architecture (4) before refactoring (7): it reshapes types and signatures, and
  restructuring works on top of the final types.
- Tests (5) before structure: a test that asserts nothing protects no refactoring.
- Architecture (6) before refactoring (7): it moves code between layers and ports, and
  refactoring then restructures each piece inside the layer it ends up in.
- Refactoring (7) before performance (8): speed is judged on the final structure, and a
  performance fix that brings back duplication is caught in stage 2.
- Consistency (9) and documentation (10) last, together: see the core principle. Where their
  findings touch the same lines, consistency wins.

## Report only, or report and fix

Report only is the default: nothing is fixed unless the user asked for fixes, and on a pull
request someone else wrote, only on the user's explicit request. With nothing fixed, the order
has nothing to protect: dispatch all applicable reviewers, consistency and documentation
included, at once, each dispatched as its stage below says, and report. When the user asked for
fixes, run the two stages below. When the request leaves it open, ask in the same question that
proposes this review (see `bitranox:process-review-requesting-code-review`), never in a second one.

## Before the first dispatch

1. Fix the range: from the merge-base of the default branch and HEAD up to HEAD, or the base,
   branch or pull request the user named. Fetch first; the default branch is what
   `git symbolic-ref --short refs/remotes/origin/HEAD` names.
2. Build the review package:
   `python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/review_package.py" BASE HEAD`.
   It writes one file and prints its path; reviewers read that file, never a pasted diff.
   List the range's files by language beside it (`git diff --name-only BASE HEAD`). Put generated
   files in a group of their own, told by the generator's marker in the file's head
   (`@generated`, `DO NOT EDIT`), never by their directory: a hand-written file in there would
   drop out unseen. A generated file is reviewed through its generator or template.
3. Collect what the change was meant to do, by path: its design, plan or issue, and the repo's
   `USER-DECISIONS.jsonl` when it has one. With none, say so in every dispatch; reviewers then
   judge against the commit messages.
4. Read
   `$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/references/reviewer-prompts.md`.
   Its "Severity rubric" section is the scale every reviewer here rates on, the failure-modes
   reviewer included (instead of its own High, Medium and Low), and its fix-dispatch rules are the
   contract every fixer here carries. Those rules are bullets under no heading of their own: the
   one that starts "Every fix dispatch carries the implementer contract" names what a fixer's
   dispatch copies from `process-agents-subagent-driven-development/implementer-prompt.md`, its
   "Load These Skills First" and "Committing" sections and, under "Your Job", the gate.py
   paragraph and the scratch-output paragraph after it.
5. Before you fix anything, settle whose repo it is: section 1 of
   `$CLAUDE_PLUGIN_ROOT/skills/docs-write-readme/references/review.md`, the scope check. Every
   fixer's dispatch names the result. **In a repo that is not ours no fixer edits the README,**
   whichever reviewer found the defect and also when its own fix makes the README false: that
   sentence goes into the report, for the user to raise with the maintainers.

## Stage 1

1. Dispatch the applicable reviewers 1-8 together, each to a fresh `opus` agent at effort
   `medium`, read-only on the checkout. Each dispatch says:
   - load the named skill (and its companion for each language in the change) and review the whole
     range with it, and nothing else; name `$CLAUDE_PLUGIN_ROOT/skills/<skill>/SKILL.md` too, for a
     reviewer that cannot load a skill by name. The other concerns are the other reviewers' job.
   - the paths of the package, the design or plan, and the decisions file, plus the file list by
     language; the reviewer returns which files of each language it read, and you send it back
     for any it left out.
   - every finding gives: file and line, what is wrong, a concrete input or sequence that shows
     it, what happens then, a rating on the Severity rubric, and whether a run confirmed it or
     only reading did.
   - run code only in a `mktemp -d` directory outside the checkout; write the findings to a file
     there and report its path.
2. Write every reviewer's findings into ONE file before fixing anything (outside git, or
   git-ignored): a compaction keeps only a summary of findings that live in the conversation.
   Start each finding there with an id (`R3-2`: reviewer 3, finding 2). Before you dispatch the
   fixer, and again before the report, list the ids from the file with `grep`, never from memory,
   and check that each one is in a fix group, merged into another id, or marked for the report.
   A reviewer the platform stops (a safety classifier's stop, such as a `[cyber]` safeguard
   flag) is NOT RUN, with the stop as its reason: do not redo its review in this session, which
   the same safeguard covers, and do not dispatch it again with reworded content. Code that opens
   access on a device or builds shell commands from config values can trip it for ANY lens, the
   data architecture reviewer included, so keep the other reviewers' results and go on.
3. Confirm each finding against the code yourself; its rating is a claim until then. Merge a
   finding two reviewers both report. Where two findings touch the same lines, the lower number
   in the table above wins, and the other is judged again after the fix.
4. Dispatch ONE fixer, a fresh `opus` agent, for every confirmed Critical and Important finding,
   in table order, under
   the fix-dispatch contract from `reviewer-prompts.md`. It commits once per finding group, and
   each commit message names the finding ids it answers, so stage 2 can pair fix and finding.
   Accept a behaviour fix only when its covering test fails on the commit before the fix and
   passes on it, and an architecture, refactoring or performance fix (reviewers 6-8) only when the
   covering tests pass on both; a fix reported without that run is a claim. A fix that fails the
   check is reverted, and its finding goes into the report as not fixed.

## Stage 2

1. Rebuild the review package from the same base up to the new HEAD.
2. Dispatch the consistency reviewer (9) and the documentation reviewer (10) together, and tell
   both also to read each stage 1 fix commit against the finding it answers (the findings file
   by path): did the fix drop an outcome, leave a sibling path unchanged, add a literal for a
   configured value, or leave prose that now says something false or nothing at all? Both are
   dispatched as in stage 1. Reviewer 10's dispatch names two paths,
   `$CLAUDE_PLUGIN_ROOT/skills/docs-write-readme/SKILL.md` and
   `$CLAUDE_PLUGIN_ROOT/skills/docs-write-readme/references/review.md`, and says that the second
   one is what it follows, beginning with the scope check. It settles the scope itself; where it
   differs from yours, find out why before the fixer starts. It may read over the network.
3. Confirm, merge, then ONE fixer for the confirmed Critical and Important findings, as in stage
   1. For a documentation finding it loads `bitranox:docs-write-readme` as well, for how a page is
   written and not for a README job: it corrects the sentence, row or entry **the change itself
   made wrong or left out**, on every page, the README only in the user's own repo.
   - **A documentation defect that predates the change is only reported, in every repo and
     whatever its rating,** and in the user's own repo so is a README or page out of form. The user
     decides about that rework; the notice in the report names it.
   - It never edits `ai-stance.md` and changes nothing on GitHub: topics, the repository's
     description, a badge that needs the user's account, a catalogue row and a licence question go
     into the report.
   - A licence text missing beside a part the change adds is no question: the fixer takes it from
     the part's source at the shipped version. Without that source, where the licence fields or
     build settings of `pyproject.toml` would have to change, and beside a part that was shipped
     before the change, it goes into the report.
   - Accept a documentation fix only when the finding's example, run again, now gives what the page
     says, or the page now matches the code line the finding cited, and a licence text only when it
     equals the one at its source; one that does not is reverted like any other. In a repo without
     tests this is the whole check: the gate.py paragraph of the contract has nothing to run there.

## The report

- **The documentation notice, near the top,** in the user's own repo. It stands right after the result
  of the review, above the scope, the fixed findings and every other list; at the end of the report
  it is overlooked. It reads "The README and documentation need rework:" (or the one of the two that
  does), then one short line for each thing that is wrong, however minor, in words that need no
  finding number to be understood, then "I recommend a job with `docs-write-readme`; it starts when
  you say so." It names what reviewer 10 found out of form and each documentation defect that stays
  unfixed. Nothing wrong: one line that both were checked and need no rework. Never start that job
  yourself, also when the user asked for fixes. In a repo that is not ours there is no notice.
- Every finding fixed, with its commit, and every fix reverted because it failed the check.
- Every Minor finding, and every finding that did not confirm, with what you found; neither is
  fixed.
- Every reviewer that did not run, with its reason: no matching content, or stopped by the
  platform (named as such).
- The documentation reviewer's scope (own public, own private, not ours) and the answers it rests
  on, its counts (pages listed and read, examples run, examples not run), its "For the user" list
  and its open questions. An open licence question or a missing licence notice does not hold back a
  release the user approved.
- In a repo that is not ours: what the change makes false in its README, for the user to raise with
  the maintainers.
- That nothing reviewed the stage 2 fixer's commits, when there were any, so the user can decide
  whether they need another look.

No reviewer is dispatched a second time. A run costs up to ten reviewers and two fixers; the
cost has not been measured, so quote no figure.

## Rationalizations (these do not fly)

| Excuse                                                  | Reality                                                                                    |
|---------------------------------------------------------|--------------------------------------------------------------------------------------------|
| "One reviewer with all the lenses is cheaper"           | It loads none of these skills, and a skill named in a brief is not a skill reviewed with.  |
| "Consistency can run with the others, it saves a round" | Then nothing reads the fixes, which is where its defects come from.                        |
| "No input handling here, but run sanitization anyway"   | A reviewer with nothing to review invents findings. Skip it and say why in one line.       |
| "The fixer can apply the findings in any order"         | Findings on the same lines collide; the table order decides which one shapes the code.     |
| "The reviewers rated it Important, so fix it"           | A rating is a claim. Confirm it against the code first.                                    |
| "The diff touches no page, so the docs are fine"        | A page the change should have changed is silent. Only a list taken from the repo finds it. |
| "The page is silent, not false, so it is Minor"         | Rate by what its reader then does; one led into the new refusal is misled.                 |
| "The example reads right"                               | A wrong option name can be accepted and fall back to a default. Run it.                    |
| "The page was wrong before, I fix it along"             | Only reported, in every repo and at every rating. The notice names it; the user decides.   |
| "They asked for fixes, so I rework the README too"      | Fixes answer the change's own findings. The rework is a job the user starts.               |
| "The README items are all Minor, no notice needed"      | The notice has no threshold: one thing wrong is enough for it.                             |
| "The pull request makes their README wrong, so fix it"  | Not our README. Report the sentence; the user raises it with the maintainers.              |

## See also

- `bitranox:process-review-requesting-code-review` - a single generic reviewer, and where a user's
  review request is answered with this skill as the proposal.
- `bitranox:process-review-receiving-code-review` - handling the findings, including pushing back.
- `bitranox:process-agents-subagent-driven-development` - the review package, the severity rubric
  and the fix-dispatch contract this skill reuses.
