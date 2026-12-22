# The final whole-branch review

Reference page of `bitranox:process-agents-subagent-driven-development`, read from
its SKILL.md ("Final Whole-Branch Review").
SKILL.md holds the procedure; this page holds the detail it points at.

The final reviewer is the same in both modes and is NOT the broad code reviewer of
`bitranox:process-review-requesting-code-review`: do not use its code-reviewer.md template. It is
an 11-lens reviewer (the lenses of "Lens Review" in SKILL.md) that first loads the skills of
"Skills Every Writer Loads" with the Skill tool; say so in the dispatch.

Before the dispatch, the whole branch passes the repo's FULL gate, a stage on another OS included.
Task runs that skipped that stage say nothing about OS-specific code. Measured: every task was
green with the Windows stage skipped, and the first full gate failed on a Windows-only defect.

Dispatch it to a fresh `opus` agent (or one per system, as below; effort `medium`, like every
review) after the last task is recorded in the progress ledger,
with the review package and these inputs, each by path:

- the SOURCE DESIGN the plan implements: the document its header or Global Constraints names as
  its source. Read it in full. If the plan names none, say so in the dispatch.
- the plan at HEAD, with every amendment made during the run. The amended plan is the plan: judge
  the branch against it, not against the plan as it stood at the start.
- `.bitranox/sdd/progress.md` (or this plan's `progress-<plan>.md`), `.bitranox/sdd/decisions.md`
  when present, and `EXECUTION-USER-REVIEW.md` when present: the decisions and amendments, and
  the Minor findings recorded during the tasks for this review to triage.
- `USER-DECISIONS.jsonl` at the main checkout's root, when present: the user's recorded answers,
  verbatim. If there is none, say so in the dispatch.

When the branch touches several external systems (a database and a printer, a network service and
a file format), split this review by system: one reviewer per side, each with the same inputs and
told to probe the edges the plan never named on its side, such as a different service answering on
the expected port, non-ASCII or out-of-codepage credentials and text, CPU or time spent before a
size cap fires, and every exception type the system's library can raise. Every task's tests replay
the plan's own model of each system, so a defect at an edge the plan never named passes all of
them. Every reviewer reports DEFECTS; give the PLAN CHANGES part of instruction 2, the Minor
triage of instruction 3 and the decision check of instruction 4 to one of them only. Merge their
DEFECTS into one list before the confirmation step below.

When the plan changes a user interface, the final review also includes a real-browser pass of the
finished page: a screenshot of each state (opened, success, confirmation, refusal, warning,
keyboard focus), each read back and judged. Code review and test-harness UI tests cannot see
layout, focus rings or colours. Measured: a final review said ready to merge, and a separate
screenshot pass then found four visual defects (no focus ring, a layout jump on a field error, a
boxed form on a white page, reversed header colours), which cost a library release.

Its instructions, in the dispatch:

1. Hunt defects across the whole branch, design first: where does the delivered behaviour differ
   from what the design requires, and where do two tasks' pieces fail together? Check the code
   against every one of the 11 lenses of "Lens Review" that applies (judging lens 5 as "anything
   the plan required that is a defect in the code"); a lens that does not apply is named as
   skipped with a one-line reason. Every finding
   names the code lines and a CONCRETE failing input or event sequence (values, keystrokes, sizes);
   a suspicion without one is not a finding. When the branch adds or changes a writer of shared
   state (a store, a file tree, a database), run a concurrency check with two REAL processes
   writing that state at once against one real instance, for each pairing: the changed writer
   against itself and against every other writer of the same state, existing ones included.
   Run them against a throwaway instance you start yourself (a database whose files sit in your
   `mktemp -d` directory, a container) and remove afterwards, never a shared, deployed or
   production one; if you cannot start one, report the check as not made, with the reason.
   Compare what the state holds afterwards with what the same writes leave when run one after the
   other, from the same starting state, in either order; a state neither order gives is a DEFECT.
   A task's own tests run a single process and cannot see a race between one writer's plan and
   another's writes, and such a race leaves every command at rc 0.
2. Report in two parts. DEFECTS: each with severity (Critical, Important, Minor) on the severity
   rubric pasted into the dispatch, the failing input, the lines, the lens, and whether the
   plan's own text caused it. PLAN CHANGES: every way the
   branch extends or departs from the plan as it stood at MERGE_BASE - what changed, where it is
   recorded (plan amendment, decisions file, review log, nowhere), and whether the design supports
   it. A departure recorded nowhere is also a DEFECT.
3. Triage the deferred Minor list: fix before merge, or keep as recorded debt, one line each.
   Re-judge each item labeled plan-mandated at the rubric's severity, not the one it was filed at
   (the rubric pasted below the instructions).
4. Check every decision the PLAN took (an accepted exception, a narrowed scope, a numbered
   decision entry in the plan or the decisions file) against the user's recorded answers in
   `USER-DECISIONS.jsonl`. A plan decision that narrows a user decision, or adds an exception the
   user's answer does not carry, is a DEFECT however faithfully the code follows the plan; in
   place of a failing input it quotes the plan's line and the user's answer. A plan decision on a
   point no recorded answer covers is no DEFECT here. Then check the SHIPPED behaviour against
   every recorded answer, the plan aside: quote each answer verbatim beside what the branch does
   for it, defaults and pre-filled values included; a behaviour that departs from an answer is a
   DEFECT even where the plan prescribes it. With no such file, report this check as not made.
   A reading of the code against the plan approves code that follows such a
   decision. Measured: a plan accepted one error path that named less than the user's answer
   required, six reviews of single tasks approved the code, and only a final review that read
   the user's answers found it.
5. Stay read-only on the checkout: change no file, index entry, HEAD or branch; write every file
   you make, the probe tree and `.out` logs of instruction 1's concurrency check included, into
   a directory you created with `mktemp -d` outside the worktree; run `git status --porcelain`
   when you start and again at the end, and report any line the second run shows that the first
   did not; make a RED-proof mutation only with compuse-toolbox's `mutation_arm`, which restores
   the file, so the second status run still shows no new line. Kill no process you have not
   identified first (`ps -o args= -p <pid>`, or `/proc/<pid>/cmdline`): a cleanup loop that kills
   an unread PID can kill the reviewer's own shell.

Paste into the dispatch, below the instructions, the "Severity rubric" section of
[reviewer-prompts.md](reviewer-prompts.md): the reviewer runs in the project's worktree, where
that page does not exist, so a link to it does not reach the reviewer.

Then, before fixing anything, confirm each Critical and Important defect yourself: run its failing
input, or read the code path it names far enough to see it fail (a decision defect from instruction
4: read its two quotes in the files they come from). A defect that claims what the code CAN do
or what a config value DOES (a capability, a repair kind, a setting's effect) is confirmed only by
finding the consumer on the run path: compuse-toolbox's `scripts/enforced.py` for a config value,
or a caller of the handler outside the tests. Reading the allow-set or validator the reviewer
cites confirms nothing: it can list a kind no running code ever acts on. Write
`CONFIRMED: <finding>` or `REJECTED: <finding>, because <why>` for each into the decisions file.
Dispatch ONE fix subagent
with the confirmed list (see the last bullet of [reviewer-prompts.md](reviewer-prompts.md)), under
the same regression-test rule: each test it adds must fail with that defect put back. It loads the
skills of "Skills Every Writer Loads" before it writes code. Check its work against each finding.
One review and one fix round, no further loop: the final reviewer is not dispatched a second time,
and with nothing confirmed no fixer runs. A defect the fix would resolve by changing what the plan
text requires goes through the plan-mandated rule in [reviewer-prompts.md](reviewer-prompts.md). The
PLAN CHANGES list goes, unchanged, into the final message to the user, after the result.
