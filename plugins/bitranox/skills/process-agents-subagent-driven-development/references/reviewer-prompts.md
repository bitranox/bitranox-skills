# Constructing reviewer prompts and fix dispatches

Reference page of `bitranox:process-agents-subagent-driven-development`, read from
its SKILL.md ("Constructing Reviewer Prompts").
SKILL.md holds the procedure; this page holds the detail it points at.

- Do not add open-ended directives like "check all uses" or "run race tests
  if useful" without a concrete, task-specific reason
- Do not ask a reviewer to re-run tests the implementer already ran on the
  same code  -  the implementer's report carries the test evidence
- Do not pre-judge findings for the reviewer  -  never instruct a reviewer to
  ignore or not flag a specific issue. If you believe a finding would be a
  false positive, let the reviewer raise it and adjudicate it when you
  confirm its findings. If the prompt you are writing contains "do not flag," "don't treat X
  as a defect," "at most Minor," or "the plan chose"  -  stop: you are
  pre-judging, usually to spare yourself a fix round.
- The global-constraints block you hand the reviewer is its attention
  lens. Copy the binding requirements verbatim from the plan's Global
  Constraints section or the spec: exact values, exact formats, and the
  stated relationships between components ("same layout as X", "matches
  Y"). The skills a reviewer loads carry the process rules  -  the
  constraints block is for what THIS project's spec demands.
- Hand the reviewer its diff as a file: run this skill's
  `python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/review_package.py" BASE HEAD` (from the repo under review) and pass the reviewer the file path
  it prints (or, without bash: `git log --oneline`, `git diff --stat`,
  and `git diff -U10` for the range, redirected to one uniquely named
  file). The output never enters your own context, and the reviewer sees
  the commit list, stat summary, and full diff with context in one Read
  call. Every review of a run reads the whole branch, so its BASE is
  MERGE_BASE (see the bullet on the final review's package below)  - 
  never `HEAD~1`, which silently truncates a multi-commit range.
- Tests written FROM the plan encode its assumptions, so they cannot catch
  a defect IN the plan: when the plan is wrong, the implementation and its
  tests agree with each other and are wrong together, and the gate stays
  green. Treat the plan as a hypothesis under review. Give the reviewer
  the shipped code, not only the brief and the plan: the review package
  (the diff with its HEAD context), plus an instruction to Read the
  changed files at HEAD where a hunk is not enough. Say in the dispatch
  that a finding contradicting the plan is still a finding: it reports it
  labeled plan-mandated, at the severity the rubric gives it (the
  "Severity rubric" section below, which rates it by its reach like any
  other defect).
- A dispatch prompt describes one task, not the session's history. Do not
  paste accumulated prior-task summaries ("state after Tasks 1-3") into
  later dispatches  -  a real session's dispatch hit 42k chars of which 99%
  was pasted history. A fresh subagent needs its task, the interfaces it
  touches, the global constraints, and any earlier finding restated as
  a short rule (see "Stale brief" in [file-handoffs.md](file-handoffs.md)). Nothing else.
  A rule you stated only in an earlier dispatch does not exist for the next
  subagent, which inherits no earlier prompt. Put every standing rule (who
  may spend money or reach a network, what is read-only, what must never be
  committed) into the plan's Global Constraints, which every brief opens
  with, never into one dispatch; when an agent breaks a rule, first check
  that it was in THAT agent's dispatch.
- A fix subagent gets the confirmed Critical and Important findings of an
  end review. Record Minor findings that come up during the tasks (an
  implementer's concern, a note of your own) in the progress ledger as you
  go, and point the final whole-branch review at that list so it can triage
  which must be fixed before merge. A roll-up nobody reads is a silent
  discard.
- Minors never get a fix round of their own, so do not put a
  minor-only round to the user as the recommended option either - a project
  rule like "accept no technical debt" is met by the ledger and the final
  review's triage, not by fixing now. Every fix round is new code that no
  later review of the run reads, so a round for minors adds unreviewed code.
  Two kinds of finding never
  go to the ledger, whatever severity they carry. One that conflicts with
  a user decision, a Minor or a note in a log, goes to your human partner
  at once as a decision (in a run marked "no human" or "full automatic",
  "When No Human Can Answer" decides it). One labeled plan-mandated in security (an input path
  outside an origin or auth check), layering (an inner layer naming an
  adapter library's type) or test coverage (no real-dependency test of a
  new write path) is routed by the plan-mandated rule below before the
  final review, whatever severity the reviewer filed it at.
- A finding labeled plan-mandated  -  or any finding that conflicts with
  what the plan's text requires  -  is decided by what its FIX changes.
  If the fix only makes the plan's code obey a rule the plan itself states
  elsewhere, or only adds tests, dispatch the fix yourself and log the
  decision in the git-ignored `EXECUTION-USER-REVIEW.md` at the repo root,
  with a reopen-if line naming what would make it the human's question
  after all. Any other fix, one that changes what the plan TEXT requires
  the task to do, is the human's decision: present the finding and the
  plan text, ask which governs, and do not dispatch that fix without
  asking (in a run marked "no human" or "full automatic", "When No
  Human Can Answer" decides it instead). Never dismiss a finding because the plan mandates it.
- Before dispatching any fix, check the remedy it prescribes against what your human partner
  asked for in this feature: the request or backlog line the work came from, and
  `USER-DECISIONS.jsonl` at the main checkout's root. A remedy that removes, suppresses or changes
  an output the user required is the user's decision, decided as for a fix that changes the plan
  text, even when the finding itself is real.
- A finding carried instead of fixed with words like "kept as designed", "an owner or design
  call" or "named for a later checkpoint" is an open question for your human partner, unless a
  line in the decisions file or `USER-DECISIONS.jsonl` records their answer. Before each
  milestone closes and before the final message, list every such item (in the plan, the
  decisions file, the ledger) and put each to your partner as its own question; a carried design
  call never closes a milestone unasked. Measured: a review finding written into the plan as
  "kept as designed, an owner or design call" rode through a whole milestone, and the owner,
  asked when it came up again, chose the opposite.
- A further instance of a defect CLASS your human partner already ordered
  fixed in this pass is in scope, even when the order named only two
  instances: fix it in the same round or ask the one question. Recording it
  as found and left is the wave-off the Pathfinder rule forbids.
- No end reviewer is dispatched again after its fix round, so the check of the fixer's work is
  yours (only the run's last fix round is read once more, by the fix-diff review of SKILL.md). A
  confirmed Critical or Important finding your check finds still unfixed gets ONE retry dispatch
  with what you found; one still open after it is named in the final message as blocking the
  merge and added to `OPEN-WORK.md` (SKILL.md, "A Fix That Does Not Hold"). Read the round's
  diff from its REAL parent (the commit the fixer started from) and look at the code the round
  ADDED (a refactor, a new helper, a new test that must go RED), not only at whether the listed
  findings are fixed: a fix round's defects sit in its own new code.
  Two named risks belong in every check of a fix round. A fix that closes a race or conflict by
  DROPPING an outcome (a new base record, a result, a write): was the dropped value the store's
  truth? Dropping it leaves state on a stale base; the right shape applies the authoritative value
  first, then re-applies the user's later edits. A fix that ADDS a public method, setter or
  browser-side limit is new API: does it check its input's kind before mutating, and does a limit
  set at the field's own maximum turn a visible error into silent truncation (set it one past)?
  Measured in one run: a dropped new base reverted saved values, a new setter accepted a bool for
  a number field and wedged the form, and `maxlength` at the maximum truncated pastes silently.
  A concern the fixer labels "pre-existing, out of scope" is checked against MERGE_BASE before
  you record it (`git blame` or `git log -L` on the line): code this branch added is never
  pre-existing, and a concern that breaks a stated contract (a parser that must never raise) is
  a defect for this fix round, not a Minor. Measured: a fixer called a crash in code its own
  branch had written "pre-existing", and it needed an extra fix dispatch after the run was done.
- When the plan requires each commit of a task to stand alone (it may be cut
  upstream by itself), verify per commit: cherry-pick ONLY that commit onto
  the task's parent in a throwaway worktree and run the repo's lint and suite
  there; a conflict or a failure means it does not stand alone. A report that
  commit 1 alone passes says nothing about commit 2, which ran only on top of
  commit 1. Put the check in the brief and in the final review's dispatch.
- When a dispatch asks an agent to work on a scratch copy of the repo or of a run or work
  directory (to replay, simulate or review on a copy), name the copy method in the brief:
  `git clone --no-local` of the repo plus only the journals or score files the check reads, one
  copy (two at most), each deleted by its exact path when done. Forbid `cp -a` and `cp -r` of the
  whole directory: a run directory can hold gigabytes of streams, and the session scratchpad
  often sits on a size-limited `/tmp` that every session on the host shares, so a few whole
  copies fill it and fail other sessions' writes.
  A drafter's scratch clone also holds the plan-proving tooling it adapted (block generator,
  replay and build-from-plan scripts, battery specs): before you delete it when its milestone
  closes, copy those files to a kept tools directory and name that directory in the next
  milestone's drafter brief, or the next drafter starts from an older milestone's copy and
  adapts it again.
- A regression test that comes with a fix is only a restatement until it
  FAILS against the defect. Require the fix report to show it failing with
  the exact defect the fix removes put back: compuse-toolbox's
  `mutation_arm --revert FILE <pre-fix commit>` runs it against the
  pre-fix text, or `--mutate` reintroduces the defect, or a copy in a
  fresh `mktemp -d` dir (see "Proving a Test Can Fail by Mutating Code" in
  implementer-prompt.md). A test that passes there does not discriminate.
- The final whole-branch review's package spans the whole branch: run
  `python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/review_package.py" MERGE_BASE HEAD` (from the repo under review; MERGE_BASE = the commit the
  branch started from, e.g. `git merge-base main HEAD`) and include the
  printed path in the final review dispatch, so the final reviewer reads
  one file instead of re-deriving the branch diff with git commands. What
  else it reads and what it reports is [final-review.md](final-review.md).
- Every fix dispatch carries the implementer contract: the fix subagent
  re-runs the tests covering its change and reports the results, and commits under the same
  attribution policy line the implementer got (see [file-handoffs.md](file-handoffs.md)). Copy
  implementer-prompt.md's "Load These Skills First" section, its gate.py paragraph, the
  scratch-output paragraph after it, and its "Committing" section into the dispatch: a fixer
  writes code like an implementer, and one committing beside
  other writers needs the same no-amend rule and the same way to wait for a gate. Name the
  covering test files in the dispatch and put them in the gate.py command as its suite  -  a
  one-line fix does not need the whole suite. Have each fix commit message name the review and
  the finding ids it answers, so your check and the fix-diff review can pair each fix with its
  finding. Before you check the fixer's work, confirm the fix report contains the covering
  tests, the command run, and the output.
- If an end review returns findings, dispatch ONE fix
  subagent with the complete findings list  -  not one fixer per finding.
  Per-finding fixers each rebuild context and re-run suites; a real
  session's final-review fix wave cost more than all its tasks combined.

## Severity rubric

The severity scale every rating in a run follows: the plan-mandated rule above, the pre-flight
plan scan, the final review's DEFECTS and its triage of plan-mandated findings (final-review.md),
and the dedicated skill reviews. The reviewer runs in the project's worktree, where this page does
not exist, so paste the section from the next paragraph down into each dispatch that rates.

Categorize issues by actual severity. Important means the change cannot be trusted until it is
fixed: incorrect or fragile behavior, a missed requirement, or maintainability damage you would
block a merge over - verbatim duplication of a logic block, swallowed errors, tests that assert
nothing. "Coverage could be broader" and polish suggestions are Minor. Critical is an Important
defect that loses or corrupts data, opens a security hole, or breaks the change's main entry point
for every caller; it is handled exactly like Important and only tells the reader of the report
what to look at first, so not everything is Critical.

Judge reach as well as kind; reach lowers any kind listed as Important above. A defect only an
exotic path reaches - a signal or race landing in a window of micro- to milliseconds, input no
documented use produces, a platform path alias - is Minor unless it loses data or opens a security
hole; name that path in the finding. So is a test
that asserts less than it could while the behaviour is correct, and doc wording that misleads no
caller. Important is wrong behaviour a caller using the change's documented entry points can get.

If the plan explicitly mandates something this rubric calls a defect (a test that
asserts nothing, verbatim duplication of a logic block), that IS a finding - report it labeled
plan-mandated, at the severity the paragraphs above give it: its reach decides, as for any defect,
so one only an exotic path reaches is Minor (for a test, the reach of the behaviour it leaves
unchecked). The plan's authorship does not grade its own work, and tests
written from the plan share its assumptions, so their passing is no evidence the plan is right.
Report it; the controller decides who settles it (a fix that changes what the plan text requires
goes to the human).
