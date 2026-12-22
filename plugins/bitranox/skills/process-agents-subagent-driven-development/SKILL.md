---
name: process-agents-subagent-driven-development
description: Use when executing a written implementation plan, in this session or a separate one, with subagents or attended without them, with review checkpoints between batches, or when choosing the model tier for ANY dispatched subagent - this is the canonical model-tier reference (haiku / opus / fable; the session model is fixed) that other skills cite. Keywords - subagent-driven development, dispatch per task, parallel agents, task brief, model tier, execute plan, independent tasks, cheap mode, quality mode, lens review.
---

# Subagent-Driven Development

> Adapted from the superpowers plugin (MIT).

Execute plan by dispatching a fresh implementer subagent per task, in one of two modes (see
"Choose a Mode"): cheap, the default, or quality, which adds four dedicated skill reviews of the
whole branch. Both start with a lens review of the plan and end with an 11-lens whole-branch
review and, after it, one failure-modes review of the whole branch, each with one fix round, and
close with one consistency review of the last fix round's diff. No reviewer runs between tasks in
either mode.

**Why subagents:** You delegate tasks to specialized agents with isolated context. By precisely crafting their instructions and context, you ensure they stay focused and succeed at their task. They should never inherit your session's context or history  -  you construct exactly what they need. This also preserves your own context for coordination work.

**Core principle:** Lens review of the plan + fresh subagent per task + 11-lens final review
(+ dedicated skill reviews in quality mode) + failure-modes review + fix-diff review = high quality,
fast iteration

**Pathfinder:** instruct each implementer to leave files better than found and accept no technical debt;
an out-of-scope fix a subagent spots goes in its own worktree (`bitranox:git-worktrees`), surfaced not
bolted on. See `bitranox:meta-self-improve` ("Pathfinder discipline").

**Narration:** between tool calls, narrate at most one short line  -  the
ledger and the tool results carry the record.

**Continuous execution:** Do not pause to check in with your human partner between tasks. Execute all tasks from the plan without stopping. The only reasons to stop are: BLOCKED status you cannot resolve, ambiguity that genuinely prevents progress, a decision that is your human partner's once every task that does not depend on it is done (see "Park and Carry On" below), or all tasks complete. "Should I continue?" prompts and progress summaries waste their time  -  they asked you to execute the plan, so execute it. The one exception is Attended Mode below, which your human partner has to ask for.

## When to Use

```dot
digraph when_to_use {
    "Have implementation plan?" [shape=diamond];
    "Partner asked for checkpoints or no subagents?" [shape=diamond];
    "Tasks mostly independent?" [shape=diamond];
    "subagent-driven-development" [shape=box];
    "Attended Mode" [shape=box];
    "Manual execution or brainstorm first" [shape=box];

    "Have implementation plan?" -> "Partner asked for checkpoints or no subagents?" [label="yes"];
    "Have implementation plan?" -> "Manual execution or brainstorm first" [label="no"];
    "Partner asked for checkpoints or no subagents?" -> "Attended Mode" [label="yes"];
    "Partner asked for checkpoints or no subagents?" -> "Tasks mostly independent?" [label="no"];
    "Tasks mostly independent?" -> "subagent-driven-development" [label="yes"];
    "Tasks mostly independent?" -> "Manual execution or brainstorm first" [label="no - tightly coupled"];
}
```

**vs. Attended Mode:**
- Fresh subagent per task (no context pollution)
- Independent reviews of the whole branch at the end: the 11-lens review and the failure-modes
  review in both modes, the dedicated skill reviews in quality mode
- Faster iteration (no human-in-loop between tasks)

## Choose a Mode

A plan runs in one of two modes. Both start with the Lens Review of the plan, implement task by
task with no reviewer between tasks (see "The Process"), load the skills of "Skills Every Writer
Loads", and end with the same final whole-branch review (one fix round), the failure-modes
review and the fix-diff review. They differ in what runs between the first two end reviews.

| Mode            | Between the final review's fix round and the failure-modes review | Used when                     |
|-----------------|-------------------------------------------------------------------|-------------------------------|
| cheap (default) | nothing                                                           | nothing else is named         |
| quality         | four dedicated skill reviews of the whole branch, one fix round   | the user or the plan names it |

The mode is the one your human partner names for this run; when they name none, it is the one the
plan's header names (a line `Mode: cheap` or `Mode: quality`). Nothing named means cheap. Attended
Mode is not a third mode of this choice: it replaces the subagent flow when your partner asks for
it, as its section says, and runs the dedicated skill reviews when quality mode was named
(by your partner or the plan's header).
Parallel Execution is an option of either mode, used only when your partner or the plan asks for
it, and ends with the end reviews of its mode.


## Attended Mode

You execute the plan's tasks yourself, in batches, and wait for your human partner's feedback
between batches. Use it only when they asked for it: they want to see the work at checkpoints, or
they do not want subagents writing this code. A bare "execute the plan" means the subagent flow,
and a new session opened to run a plan follows the same test. In this mode "Continuous execution",
"The Process" and the subagent rules under "Red Flags" do not apply: you do not dispatch
implementers or fixers, you make the fix attempt on a failing task yourself, and your partner's
feedback takes the place of the task and final reviews.

1. **Review the plan.** Read it and review it critically; "Pre-Flight Plan Review" lists the
   conflicts to look for. Raise any concern with your partner before starting. Once none is open,
   create the todos and arm the model gate:

       bash "$CLAUDE_PLUGIN_ROOT/hooks/run-python.sh" "$CLAUDE_PLUGIN_ROOT/hooks/skill_receipt.py" start plan-execution

   While it is armed, a subagent you dispatch is DENIED unless it pins `model`. Any review helper or
   verification agent you do dispatch is a review dispatch: `model: "opus"`, `effort: "medium"`
   (see "Review dispatches"). Do not start on main/master without explicit consent.
2. **Execute a batch.** 3 tasks, unless your partner named a size. For each task: mark it in
   progress, follow each step exactly, run the verifications the plan specifies, mark it completed.
3. **Report and wait.** After every batch, the last one included, show what was implemented and the
   verification output, then say "Ready for feedback." Do not go on until they answer.
4. **Continue.** Apply the feedback, execute the next batch, repeat. Go back to step 1 when your
   partner updates the plan or the approach needs rethinking.
5. **Finish.** Confirm every task is completed and the full test suite is green with pristine
   output (no errors or warnings). When quality mode was named (by your partner, or by the plan's
   header), dispatch the four
   reviewers of "Dedicated Skill Reviews" below over the whole branch first. Then dispatch the one
   reviewer of "Failure-Modes Review" below over the whole branch: your partner's feedback does
   not take its place, nor the dedicated reviews' place, because a reading batch by batch sees no
   more of a variant that spans tasks than one task's diff holds. Check each rating against the code as those sections say,
   show your partner the findings you confirmed and the ones you did not, say "Ready for
   feedback." and wait as in step 3, and make the fixes they ask for yourself, in place of the fix
   subagents those sections name. Then disarm the gate:

       bash "$CLAUDE_PLUGIN_ROOT/hooks/run-python.sh" "$CLAUDE_PLUGIN_ROOT/hooks/skill_receipt.py" end plan-execution

   Summarize what changed across the batches. As your partner prefers, hand off to
   bitranox:process-ship-finishing-development-branch or open a PR.

**Stop at once and ask, rather than guess or force through,** when you hit a blocker mid-batch (a
missing dependency, say), the plan has a gap that prevents starting, you do not understand an
instruction, or a verification still fails after one reasonable fix attempt. A test the plan's step
expects to fail is not a failure.

## The Process

Both modes run this flow. Quality mode adds the one step the graph marks, after the final
review's fix round.

```dot
digraph process {
    rankdir=TB;

    subgraph cluster_per_task {
        label="Per Task";
        "Dispatch implementer subagent (./implementer-prompt.md)" [shape=box];
        "Implementer subagent asks questions?" [shape=diamond];
        "Answer questions, provide context" [shape=box];
        "Implementer subagent implements, tests, commits, self-reviews" [shape=box];
        "Check the report's gate line and gate evidence yourself (no task reviewer)" [shape=box];
        "Record task in todo list and progress ledger" [shape=box];
    }

    "Read plan, note context and global constraints, create todos" [shape=box];
    "More tasks remain?" [shape=diamond];
    "Lens review of the plan, amendments committed" [shape=box];
    "Dispatch final 11-lens reviewer subagent (Final Whole-Branch Review), then ONE fix subagent" [shape=box];
    "Quality mode?" [shape=diamond];
    "Dispatch the four dedicated skill reviewers together (Dedicated Skill Reviews), then ONE fix subagent" [shape=box];
    "Dispatch failure-modes reviewer subagent (bitranox:coding-failure-modes, reviewer side only), then ONE fix subagent" [shape=box];
    "Dispatch one consistency reviewer over the last fix round's diff (Fix-Diff Review), then ONE fix subagent" [shape=box];
    "Use bitranox:process-ship-finishing-development-branch" [shape=box style=filled fillcolor=lightgreen];

    "Read plan, note context and global constraints, create todos" -> "Lens review of the plan, amendments committed";
    "Lens review of the plan, amendments committed" -> "Dispatch implementer subagent (./implementer-prompt.md)";
    "Dispatch implementer subagent (./implementer-prompt.md)" -> "Implementer subagent asks questions?";
    "Implementer subagent asks questions?" -> "Answer questions, provide context" [label="yes"];
    "Answer questions, provide context" -> "Dispatch implementer subagent (./implementer-prompt.md)";
    "Implementer subagent asks questions?" -> "Implementer subagent implements, tests, commits, self-reviews" [label="no"];
    "Implementer subagent implements, tests, commits, self-reviews" -> "Check the report's gate line and gate evidence yourself (no task reviewer)";
    "Check the report's gate line and gate evidence yourself (no task reviewer)" -> "Record task in todo list and progress ledger";
    "Record task in todo list and progress ledger" -> "More tasks remain?";
    "More tasks remain?" -> "Dispatch implementer subagent (./implementer-prompt.md)" [label="yes"];
    "More tasks remain?" -> "Dispatch final 11-lens reviewer subagent (Final Whole-Branch Review), then ONE fix subagent" [label="no"];
    "Dispatch final 11-lens reviewer subagent (Final Whole-Branch Review), then ONE fix subagent" -> "Quality mode?";
    "Quality mode?" -> "Dispatch the four dedicated skill reviewers together (Dedicated Skill Reviews), then ONE fix subagent" [label="yes"];
    "Quality mode?" -> "Dispatch failure-modes reviewer subagent (bitranox:coding-failure-modes, reviewer side only), then ONE fix subagent" [label="no - cheap"];
    "Dispatch the four dedicated skill reviewers together (Dedicated Skill Reviews), then ONE fix subagent" -> "Dispatch failure-modes reviewer subagent (bitranox:coding-failure-modes, reviewer side only), then ONE fix subagent";
    "Dispatch failure-modes reviewer subagent (bitranox:coding-failure-modes, reviewer side only), then ONE fix subagent" -> "Dispatch one consistency reviewer over the last fix round's diff (Fix-Diff Review), then ONE fix subagent";
    "Dispatch one consistency reviewer over the last fix round's diff (Fix-Diff Review), then ONE fix subagent" -> "Use bitranox:process-ship-finishing-development-branch";
}
```

1. **Before Task 1:** the pre-flight scan, then the Lens Review.
2. **Implement every task in plan order.** Dispatch an implementer per task with its brief and
   the skills of "Skills Every Writer Loads" named in it. No task reviewer runs between tasks, in
   either mode: check each report's gate line and gate evidence yourself (the DONE paragraph of
   "Handling Implementer Status"), record the task in the progress ledger (see "Durable
   Progress"), and dispatch the next. A BLOCKED report or a plan defect is handled as "Handling
   Implementer Status" says.
3. **After the last task:** the final whole-branch review with its one fix round; in quality mode
   then the four dedicated skill reviews with their one fix round (see "Dedicated Skill
   Reviews"); then the failure-modes review; then the fix-diff review over the last fix round.
   A fix that does not hold gets one retry, as "A Fix That Does Not Hold" says. The project's own
   gate (what its CI runs) stays green on every commit; a fixer keeps it green for everything it
   touched.

No reviewer reads a task's code between tasks. A defect such a reading would catch early is
caught by the end reviews instead, in one fix round each, where a defect between tasks costs more
to fix.

## Parallel Execution (an option)

Used only when your partner or the plan asks for it; otherwise tasks run one after another.
Independent tasks then run at the same time; dependent or file-sharing tasks still run in order.

1. **Graph.** Before Task 1, write down per task what it depends on. Task B depends on task A when
   B's Interfaces name something A Produces, when their Files lists share a path, when B's steps
   read A's output, or when the plan names A as B's prerequisite. A task whose dependencies you cannot tell
   counts as dependent on its predecessor.
2. **Waves.** A wave is every task whose dependencies are all done and merged and which shares no
   file with another task of the wave. Dispatch the wave's implementers in ONE message
   (run_in_background), at most 4 at a time, each with its own brief, report file, git worktree
   (`bitranox:git-worktrees`) branched from the current integration tip, and build output
   directory.
3. **Check as they finish:** check each report's gate line and gate evidence when its implementer
   reports, as step 2 of "The Process" says. A task sent back stays inside its own worktree.
4. **Integrate in plan order.** Merge each finished task's branch into the integration branch with
   a merge commit, in plan order, and run the full gate on the merged tip. A conflict or a red gate
   is a fix dispatch against the merge, never a re-run of the implementer. The next wave branches
   from the merged tip.
5. **Plan defects.** A plan defect voids the whole wave in flight. The signals that stop
   dispatching stop the NEXT wave and let the running one finish; amend the plan, regenerate the
   briefs, then decide per running task whether to keep its result.
6. **Ledger.** Record each task's wave number and branch in the progress ledger.
7. **End reviews.** Once the last wave is merged and its gate is green, the run ends with the end
   reviews of its mode, exactly as step 3 of "The Process" says: parallel tasks change how the
   tasks run, never which end reviews run.

## Pre-Flight Plan Review

Before dispatching Task 1, scan the plan once for conflicts:

- tasks that contradict each other or the plan's Global Constraints
- anything the plan explicitly mandates that the severity rubric (the "Severity rubric" section
  of [references/reviewer-prompts.md](references/reviewer-prompts.md)) treats as a defect (a test
  that asserts nothing, verbatim duplication of a logic block)

Route each finding by what its fix would change, the same test the end
reviews apply to a plan-mandated finding. A fix that only makes a task obey a
rule the plan itself states (a Global Constraint, say) or only adds tests is
yours: log it in `EXECUTION-USER-REVIEW.md` with a reopen-if line and pass it
to that task's implementer as an earlier finding. Choosing between two tasks
that contradict each other always changes the plan text, so it is never
yours. Present the rest, the findings whose fix changes what the plan TEXT
requires, to your human partner as one batched question  -  each finding
beside the plan text that mandates it, asking which governs  -  before
execution begins, not one interrupt per discovery mid-plan. In a run marked
"no human" or "full automatic" nobody answers that question: route those
findings by "When No Human Can Answer" below instead. If the scan is clean,
proceed without comment. The
end reviews remain the net for conflicts that only emerge from
implementation.

Before dispatching Task 1, also Read
[references/pre-flight-checks.md](references/pre-flight-checks.md) and settle each point it
lists: the plan's shape (task headings and Global Constraints, which `task_brief.py` needs),
the decision log in a worktree-isolated session, tasks that add or tighten a refusal, the
test-subject rule for a stop clause, plan mode having ended, what the session itself writes
into the shared worktree, and never resuming a finished writer while another one works.

## Skills Every Writer Loads

Every implementer, fixer and the final reviewer, in both modes, loads these with the Skill tool
before it writes or reviews code. `implementer-prompt.md` carries this list for every
implementer and fixer (a fix dispatch carries the implementer contract), and a test keeps the two
lists equal. Each routes to the skill for the work's language where one exists.

- `bitranox:process-test-driven-development`
- `bitranox:coding-consistency`
- `bitranox:coding-failure-modes`
- `bitranox:coding-input-sanitization`
- `bitranox:coding-resilience`
- `bitranox:coding-refactoring`
- `bitranox:coding-data-architecture`
- `bitranox:coding-clean-architecture`
- `bitranox:coding-performance-review`

A writer whose task touches no untrusted input skips `coding-input-sanitization`, one whose code
uses no external resource at run time (network, service, database, a mount, disk space) skips
`coding-resilience` (editing files in the repository is not one), and one whose task changes no
code (documentation only) skips `process-test-driven-development` and
`coding-clean-architecture`; each skip is one line in its report naming which of these conditions
holds. The run's mode is never a skip reason (cheap mode drops reviews, not a writer's skills): a
skip citing the mode or any other reason sends the task back. A dedicated
skill reviewer of quality mode loads the one skill its review follows, not this list (see
"Dedicated Skill Reviews"). The Lens Review reviewer loads `coding-data-architecture` and
`coding-performance-review` for its lenses 10 and 11.

Before dispatch, check that every skill named here exists in the INSTALLED plugin version: a
skill the repo ships but the installed cache predates does not load with the Skill tool. For
each one missing, name the repo copy's SKILL.md path in the brief for the writer to Read
instead. Measured: with the cache two minor versions behind the repo, an implementer could not
load `bitranox:coding-refactoring` and found the repo copy only on its own initiative.

## Lens Review

Before Task 1 and after the pre-flight scan, in both modes, dispatch one fresh reviewer (`opus`,
effort `medium`, a review dispatch) that reads the plan and, when the plan names one, the source
design or spec it was written from. When a task changes code in a project other than the session's,
it also reads that project's memory index (the `CLAUDE.local.md` chain of its directory), which
never loads from your cwd; name it in the dispatch. The reviewer works through the plan with the
method of `bitranox:process-plan-brainstorming`, run fully automatic (it asks nobody anything), and
searches the internet (WebSearch) for best practice and further information on what the plan builds;
when web search is missing or fails, its report says "web unavailable" and it goes on with what it
knows. It checks the plan against every lens below that applies to the work and returns one finding
per defect, each with the plan text it rests on and a concrete failing example. A lens that does not
apply is named as skipped with a one-line reason.

1. **Coverage:** every requirement of the source design (or, when the plan names none, of the
   plan's own goal) maps to a task; list each gap.
2. **Consistency:** tasks that contradict each other or the plan's global constraints; a name,
   signature or type that a later task spells differently from the task defining it, or uses
   before any task defines it.
3. **Tightened refusals:** a task that adds or tightens a refusal (a validator, a stricter rule)
   breaks every existing test, fixture and example that relied on the old leniency: name them.
4. **Verifiability:** every pass criterion names an observable the build actually produces (a log
   line, field, file, exit code); a check that something is absent must not match what the plan
   itself leaves behind. Output an operator sees is judged by how the surrounding runner delivers
   it (a deploy runner may show nothing a passing hook prints). A premise on the shape of real
   data (which records carry a field, what a decoder emits) is run over the whole corpus the repo
   has, never judged from one sample.
5. **Plan-mandated defects:** anything the plan requires that a review would call a defect (a test
   that asserts nothing, a copied logic block).
6. **User-facing surface:** only when the work has one (a UI, command output, messages,
   documentation): legibility and contrast, nothing it covers up that the user needs, behaviour
   across sizes, resolutions and locales, how it is discovered and its safe default, consistent
   wording and units, accessibility.
7. **Failure modes:** for each input and dependency, what happens when it is missing, slow,
   malformed or restarted; each needs a defined behaviour, never a crash or a silent blank.
8. **Exposure:** what data the work reveals, to whom, and whether access to it is controlled.
9. **Operability:** configuration knobs and their defaults, logging, and the documentation or
   changelog the work needs.
10. **Data architecture:** typed boundaries, closed value sets and minimal conversions, judged with
    the data architecture skill for the work's language.
11. **Performance:** hot paths, allocation and caching, judged with the performance review skill
    for the work's language.

The reviewer writes every finding in full (lens, severity, plan text, failing example, fix) to a
`.txt` file whose path the dispatch gives, and returns only the count and that path. Hand that file
to whoever applies the amendments. "Put detail in notes.txt if it gets long" is not enough:
measured, all 12 findings came back only as message text and the notes file held other things.

Route each finding as the pre-flight scan routes one; a finding that goes to your human partner
joins the pre-flight question, so they get one batch before Task 1, not two. Apply the amendments that route to you as
one commit of their own, with a `DECISION:` line per amendment in the decisions file, then
regenerate the task briefs from the amended plan. Record in the progress ledger how many findings
the review returned and how many amendments you applied.

## When No Human Can Answer

Every rule here that sends a decision to your human partner means: ask, and end the turn on the
question. That holds however the run was started. Never conclude that nobody will answer from the
launch: a `claude -p` session, an SDK node, a script that started you or a long silence does not
say so.

**Park and Carry On: a decision that comes up mid-run does not stop the independent tasks.** Park
the task that holds the decision and every task that depends on the answer, execute every task
that does not, and only then end the turn, once, on all open questions together.
A task depends on the answer when it touches the same files, the same interface or the same
behaviour the decision is about, or when the plan orders it after a parked task (the plan names
that task as its prerequisite, or it builds on that task's output). When you are unsure whether a
task depends, park it. A parked task is not done: leave its commit in place, dispatch no fix for
the open finding, and count it with the unfinished tasks. Where a rule above says a decision goes
to your human partner "at once", that means it becomes an open question at once, never a ledger
line; the turn still ends on it only after the independent tasks. The final whole-branch review
waits until nothing is parked. Two cases keep their own rule: the pre-flight question is put
before execution begins, and Attended Mode stops and asks as its section says. A run marked as
having no human parks and carries on by this same rule and ends on `UNFINISHED:` in place of a
question, as the end of this section says.

**The message that ends the turn on a question must not read as the run finishing.** Measured: a
controller asked one after 3 of 14 tasks and the run exited as a success, because a caller that
reads only the end of a run cannot tell a question from a report. So begin that final message
with `QUESTION - RUN NOT FINISHED:`, then the tasks done (N of M), then each parked task with the
reason it is parked, then every open question, and end the message on the questions themselves.
Nothing in the message may read as completion.

**Only a run marked as having no human does not ask.** The mark is the words "no human" or "full
automatic" in the prompt, a brief or the plan, said of this run. Five variants are the mark as
well: "no humans", "full auto", "fully automatic", and the German "kein Mensch" and
"vollautomatisch". Capitals, a hyphen and a line break between two words make no difference, and
the words count inside a longer sentence ("There is no human in this session", "run the plan
full auto", "den Plan vollautomatisch ausfuehren"). Nothing else is the mark: not the way the run
was launched, not "unattended", "headless" or "autonomous" without those words, not a human who
is slow to answer, away or not watching, and not the words denied ("this is not a no-human
run", "not a full auto run"). Any other wording you are unsure about is not the mark: ask.

In a run so marked a question is never answered, so route each finding whose fix changes what the
plan TEXT requires (found in the pre-flight scan, in the Lens Review, in one of the end reviews,
or behind a BLOCKED report that the plan is wrong) by one test: does the fix change behaviour a
release already ships?

- **It does** - the code before this plan did it for callers outside the branch, and a tag or a
  published package or plugin version carries it. Dispatch no fix, and do not stop yet: park and
  carry on, by the rule above. Only this finding goes unfixed: another finding from the same
  source that needs no decision is fixed as usual. Park the task the finding is about (for a
  pre-flight or Lens Review finding, every task it names) and every task that depends on it, by
  the same dependence test;
  a task whose dependence you are unsure of is parked too. A parked task is not done: leave its
  plan-conforming commit in place and count it with the unfinished tasks. Append the finding, the
  plan text that mandates it and the question to `EXECUTION-USER-REVIEW.md` at once. Execute every
  task that does not depend on it; a further finding of this kind parks its
  tasks the same way and is logged the same way. Then stop the run UNFINISHED, once: begin the
  final message with `UNFINISHED:`, then the tasks done (N of M), then each parked task with the
  reason it is parked, then every open finding with its question. Nothing in that message may
  read as completion. A run that parked a task ends without the end reviews (the final
  whole-branch review, the dedicated skill reviews of quality mode and the failure-modes
  review): they wait until nothing is parked. A finding of this kind that comes
  from one of the end reviews has no task left to carry on with: dispatch the fixes that need
  no decision, then stop UNFINISHED with it the same way.
- **It does not** - the fix touches only what this plan adds, or behaviour no release has shipped.
  Do not ask. Dispatch the fix as a commit of its own, apart from the task's plan-conforming work,
  so one revert restores what the plan text says. Log it in `EXECUTION-USER-REVIEW.md` with that
  commit and a reopen-if line, continue with the next task, and name the deviation and its revert
  in the final message.
- **You cannot tell** whether a release ships it: treat it as shipped, so park and carry on as the
  first case says.

A run without the mark is unchanged: ask, as the rules above say.

## Model Selection

There are two working tiers: `haiku` for purely mechanical work, `opus` for everything else
(`fable`, above `opus`, is a rare exception for single judgments - see "Concrete tiers"). The test
is whether anything is JUDGED: if the output follows from the input by a fixed rule (match a
regex, copy, reformat, transcribe given code), it is mechanical; the moment the agent decides
whether something is a violation, a duplicate, relevant or correct, it is `opus`.

**Mechanical implementation tasks** (the plan text holds the complete CODE, or a single-file
mechanical fix): `haiku`. A complete spec written as prose is not complete code: `opus`.

**Everything else** - integration, judgment, debugging, review, architecture and design, the final
whole-branch review: `opus`. Every review also carries effort `medium` (see "Review dispatches").

**Always specify the model explicitly when dispatching a subagent.** An
omitted model inherits your session's model, which may be a premium tier or a
weaker one - either way it silently defeats this section. This is ENFORCED, not
just documented: **arm the model gate before dispatching Task 1** -

    bash "$CLAUDE_PLUGIN_ROOT/hooks/run-python.sh" "$CLAUDE_PLUGIN_ROOT/hooks/skill_receipt.py" start plan-execution

While that `plan-execution` receipt is fresh, the PreToolUse
`subagent-model-gate` hook DENIES any `Task`/`Agent` dispatch that omits
`model` (a `fork` stays exempt - it legitimately inherits the parent model).
When the plan is complete (after the last end review, the failure-modes review, and its fix
round), DISARM it -

    bash "$CLAUDE_PLUGIN_ROOT/hooks/run-python.sh" "$CLAUDE_PLUGIN_ROOT/hooks/skill_receipt.py" end plan-execution

Outside an armed plan execution the same hook only warns. The receipt belongs to the SESSION
and expires 8 hours after its latest `start`: a session that resumes a plan after a handover,
`/clear` or restart, or a run past 8 hours, runs `start` again before its next dispatch
(`skill_receipt.py check plan-execution` exits 0 while this session holds a fresh one).

### Review dispatches: `opus` at effort `medium`

Every dispatch whose job is to JUDGE work or a verdict already produced runs on `model: "opus"`
with `effort: "medium"`: the Lens Review, the final whole-branch review, the dedicated skill
reviews of quality mode, the failure-modes review,
code review, skeptic and adversarial lenses, verify passes, adjudicators, quote-back checks, audit
reviewers and judge panels. A fan-out of such reviewers (one per file, dimension or store) is a
review too; a scanner that judges raw material nobody has produced a result from yet (log lines,
search hits, records) is not, and takes the non-review `opus` row below. This paragraph is the
explicit ask the Agent tool's `effort` field requires, so pass the field on every such dispatch.
On a Workflow `agent()` call pass `{model: 'opus', effort: 'medium'}`; on a headless reviewer pass
`claude -p --model opus --effort medium`. Name the field even when it looks redundant: an omitted
field inherits the session or settings default, which is often higher (on one measured prompt, an
opus reviewer with no field spent about twice the output tokens it spent at `medium`). Never send
a review as a `fork`: a fork ignores both fields and runs on the parent's model and effort.

It does NOT cover implementers and fixers, scenario writers, RED/GREEN and baseline probe
subjects, the final synthesis (it keeps `xhigh` or `max`, see the table below), or `haiku`
mechanical scans (they keep `low`): a probe is the thing under test, and its tier pairs stay as
`bitranox:meta-skill-writer` prescribes. `subagent-model-gate` warns on a review-shaped dispatch
that is missing either value.

### Reasoning effort: the channels and the levels

Three channels set a subagent's reasoning effort: the Agent tool's own `effort` field, which
the tool permits ONLY when the user, CLAUDE.md or a skill step explicitly asks for a level (it is
ignored for a `fork`); an agent-type definition's `effort` frontmatter; and a Workflow `agent()`
call's `opts.effort`. The knob swings the thinking budget by orders of magnitude, so set it only
at the EXTREMES and leave everything else at the default (inherit); reviews are the one exception
and carry `medium` (see "Review dispatches"). How each channel behaves, including why a definition
added mid-session cannot be dispatched: [references/model-tiers.md](references/model-tiers.md).

| Role                                                | Effort                                       |
|-----------------------------------------------------|----------------------------------------------|
| `haiku`-tier mechanical scan / transcribe / extract | `low` (the big saver on fleet-scale fan-out) |
| Any review (see "Review dispatches")                | `medium` on `opus`                           |
| Non-review `opus` fan-out / judgment / reasoning    | inherit - do not set                         |
| Final synthesis                                     | `xhigh` or `max`                             |

Set these through an agent-type definition or a Workflow `agent()` call freely; on an Agent-tool
dispatch, only once the user, CLAUDE.md or a skill step has asked for a level - a review dispatch
is always asked (see "Review dispatches").

### Concrete tiers (canonical mapping - other skills reference this section)

Map the generic tiers to the current Claude lineup, and pass the **stable tier ALIAS**
(`haiku` / `opus`), never a pinned version like `claude-opus-4-8` - the alias
auto-resolves to the latest model in that tier, so `opus` is always the newest Opus and a new
version needs no edit.

- **`haiku`** (cheap, fastest) = purely mechanical / transcription / pattern-scan with no
  judgment: regex secret/PII scans, license accept-reject mapping against a fixed table,
  formatting, 1-2-file implementers whose brief holds the complete code.
- **`opus`** (the DEFAULT for everything that is not purely mechanical) = fan-out that judges
  (per-file/per-dimension/per-store reviewers at effort `medium`, and scanners that judge what
  they find at inherited effort - fanned out or not, the judging decides the tier, not the
  fan-out), bounded judgment, relevance filtering, summarizing, integration, reference hunting,
  implementers working from prose, architecture/design, final SYNTHESIS, root-cause judgment, and
  adversarial CORRECTNESS verification and the final whole-branch review, both at effort `medium`.
- **`fable`** (Mythos-class, ABOVE opus; premium-priced and only available on paid API credits -
  many plans cannot resolve it) = the exceptional top tier for the hardest single judgments where
  even opus-level error is too costly. Use sparingly and only where the plan/credits allow;
  `opus` stays the universally-available default.

**`sonnet` is not a tier here.** Across a whole job it costs more than `opus`: it takes more turns
and more reasoning tokens for the same work, which outweighs its lower price per token. Do not
fall back to it for "cheaper" fan-out; the only step down from `opus` is `haiku`, and only for
purely mechanical work. The `subagent-model-gate` hook warns on a dispatch pinned to `sonnet`.

Do NOT use `fable` for fan-out or mechanical work, and do NOT leave any dispatch on the session
default. The lineup ages: the model hierarchy is
re-evaluated periodically by `bitranox:meta-dream-tree` (it asks the `claude-code-guide` agent for the
current Claude model lineup and proposes a re-tier if the ordering shifts), so this mapping stays current.

**Turn count beats token price.** Wall-clock and context cost scale with how
many turns a subagent takes, and cheaper models routinely take 2-3× the
turns on multi-step work  -  costing more overall. That is why `opus` is the
floor for reviewers (at effort `medium`) and for implementers working from prose descriptions.
When the task's plan text contains the complete code to write, the
implementation is transcription plus testing: use `haiku` for
that implementer. Single-file mechanical fixes also take `haiku`.

**Task complexity signals (implementation tasks):**
- Touches 1-2 files and the brief holds the complete code, or is a single-file mechanical fix → `haiku`
- Anything else → `opus`

### The session model is fixed: delegate, or offer a choice for inline work

The MAIN (session) agent's model is FIXED for the turn and CANNOT be self-switched: no primitive
reads or sets it and no hook can make a switch, so the ONLY way to run a sub-task on a different
tier is a subagent with its own pinned `model`. "Save the model, switch, switch back" is NOT
implementable - never write a skill step that assumes it. A USER-driven `/model` switch keeps the
conversation, so offering one is legitimate in both directions (up for an inline deep judgment,
down for cost on a long routine stretch); it is the user's call. The hook and harness detail behind
this: [references/model-tiers.md](references/model-tiers.md).

A model-sensitive step therefore has TWO branches - decide delegability FIRST, and only then the model:

1. **Delegable (can/should run in a subagent) -> dispatch a subagent pinned to the warranted tier.**
   No user prompt; the model travels with the subagent. If a step can be a subagent, do that and pin
   its model - never route it back through the inline branch.
2. **Genuinely-inline (needs the full live main context, so NOT delegable) -> the only model lever is
   the session model.** If the session is AT the warranted tier, proceed silently. Otherwise (the
   session model is below OR above it), ask the user, two options only: **switch the session model to
   `<proposed>` via `/model` and re-run** (recommended, listed first), or **continue inline on
   `<current>`**. The proposed tier may be higher (a correctness risk to fix) or lower (a cost saving
   to capture); the switch-or-continue call is the user's. Never offer a subagent here - choosing
   "inline" already means the step is not delegable, so a subagent option contradicts the premise. In
   `auto` memory-mode do NOT ask: continue on the current model and log a one-line note that
   `<proposed>` would fit better (auto cannot self-switch, and switching needs a human `/model` action).

## Handling Implementer Status

Implementer subagents report one of four statuses. Handle each appropriately:

**DONE:** No reviewer is dispatched for the task, in either mode. Before the next dispatch, read
the report's gate line yourself: it must be the closing line of a passing gate,
`ALL GATES PASSED`. A red or missing gate line is not DONE, whatever status the report names:
re-run the gate yourself, or send the task back (a fix dispatch with the gate's output, see "If
subagent fails task" under "Red Flags").

Your own green re-run settles a MISSING gate line. After a RED line it counts only once you have
named why the two runs differ: the implementer's gate ran before its last commit, or a test fails
only sometimes (record that test in the ledger as a finding, with both outputs). Name the cause
in the task's ledger line, after `gate checked`: `gate checked, red explained: <cause>`. A
difference you cannot name
sends the task back, with the red output; a lucky second run is not a pass.

Also check the gate evidence is this task's: the report quotes the modification time of
the file its gate line came from, and that time must be later than the BASE commit
(`git log -1 --format=%ci BASE`). An older file is an earlier task's gate, and it reads exactly
like a fresh pass: re-run the gate yourself, or send the task back, before the next dispatch.
BASE is the commit you recorded before dispatching the implementer, never `HEAD~1`, which
silently drops all but the last commit of a multi-commit task. Check too that the checkout is
still on the run's branch (`git branch --show-current`) and holds the task's commits: an
implementer that created a task branch and left it checked out makes a later
`git merge --ff-only <task-branch>` a no-op that exits 0 ("Already up to date"), and the push
after it sends nothing. Then record the task in the progress ledger (see "Durable Progress")
and dispatch the next one.

**A proven draft can be applied instead of transcribed.** When the plan's code already exists as
proven per-task commits (the drafter built every task in a scratch clone, and each code block was
checked equal to its commit), you may apply each commit yourself in place of a transcribing
implementer: `git cherry-pick --no-commit <draft commit>`, commit with a written message, and
assert `git rev-parse HEAD^{tree}` equals the draft commit's tree. Every end review of the mode
stays; tell the final reviewer the code came from the draft and that applying it this way does
not narrow the run's mode, so it is no plan deviation; label the draft's
evidence in the report file as the drafter's claim. Measured: five tasks applied this way still
drew three Important findings in review, so a proven draft is no reason to drop a review.

**DONE_WITH_CONCERNS:** The implementer completed the work but flagged doubts. Read the concerns
before proceeding. If the concerns are about correctness or scope, address them before the next
dispatch. If they're observations (e.g., "this file is getting large"), note them in the progress
ledger and proceed.

**A STOP check the implementer could not run is BLOCKED, not a concern.** When it reports a
STOP-condition check as unverifiable because the file it had to compare against was "not within
reach", look the file up yourself at the ref the brief pins (`git ls-tree -r <sha> --name-only`,
`git show <sha>:<path>`) before accepting the status, and hand the exact path and ref to the final
whole-branch reviewer as an explicit extra check. Name both in the brief next time. Measured: an
implementer searched seven directory levels and missed a file one `git ls-tree` found; the
reviewer comparing against it found a real defect.

**NEEDS_CONTEXT:** The implementer needs information that wasn't provided. Provide the missing context and re-dispatch.

**BLOCKED:** The implementer cannot complete the task. Assess the blocker:
1. If it's a context problem, provide more context and re-dispatch with the same model
2. If the task requires more reasoning, re-dispatch with a more capable model
3. If the task is too large, break it into smaller pieces
4. If the plan itself is wrong, decide it as for a plan-mandated finding (the plan-mandated rule
   in [references/reviewer-prompts.md](references/reviewer-prompts.md)): escalate to the human
   when the fix changes what the plan text requires (in a run marked "no human" or "full
   automatic", see "When No Human Can Answer")

**Never** ignore an escalation or force the same model to retry without changes. If the implementer said it's stuck, something needs to change.

**An item sent to an agent that already reported may never be read.** After you SendMessage a new
item to a background implementer or fixer that has reported, check for its commit before waiting
on it: an agent that went idle can leave a queued item unacted on. No commit and no activity means
re-send the item in full.

**A message to a running background agent can wait until its turn ends.** Measured: corrections
sent over 85 minutes all arrived together at the end of the turn, after more tasks had been built
on the old reading. So brief an agent that works several tasks to end its turn with a short status
at each task or checkpoint, and read its branch before assuming it has seen a correction.

**A controller running as a background subagent asks for its reports BY NAME.** Tell every
implementer, reviewer and fixer it dispatches to SendMessage its report to the controller by name
(and to main as a fallback), and do not rely on the tool-result hand-back alone: a reviewer's
hand-back failed three times ("the caller is no longer running") while its controller was still
running, and the verdict reached the controller only because main relayed it. Nor does it end
its turn, on a question or an `UNFINISHED:` stop included, while an agent it dispatched still
runs: first wait for every report (poll in short calls), or SendMessage the question to main and
keep polling for the answer. Measured: a background controller ended its turn on its question,
and the two helpers still running could no longer hand back.
That sentence in its brief does not always hold, so main arms a backstop: when the progress ledger
has not moved for about twice a task's usual time, check whether the controller went idle, and
resume it by SendMessage with the ledger's path.

**An action refused for a subagent is not yours to run for it.** When a subagent reports that a
permission check (auto mode's classifier, a hook) refused an edit, a command or a history rewrite
outside its assigned files, and hands back a patch or the command instead, do not apply it on its
behalf: that launders the refused action through you. Put it to your human partner as one
question (apply it, drop it, or they apply it themselves). After a go, verify it before committing:
read the whole diff, check it touches only the files it names, and run the full gate.

**A claim in a report is the subagent's own inference.** "X is redundant", "Y is orphaned",
"Z is the cause", "tool T deletes an empty variable": before you relay such a claim to your human
partner, who may act on it, or forward it into a later brief, fix dispatch or plan amendment,
check its premise with one direct read or probe. If you cannot, carry it labelled: "unmeasured,
from the Task 3 report". A relayed claim arrives with your authority: the user turns it into an
instruction, and a fixer writes it into code comments, docs and a CHANGELOG line. The same goes
for a number that moved between rounds without a reason given (a test count that dropped):
explain it before the task counts as complete. A deviation from the brief that cites its source
is judged the same way, against that source, not against the brief: a fake or test that knows more
than the code is often the point.

## Constructing Reviewer Prompts

Every review of a run comes at the end: the final whole-branch review, the dedicated skill
reviews of quality mode and the failure-modes review read the whole branch, and the fix-diff
review reads the last fix round's diff. No template exists for them; each section here says what
its dispatch holds.

Before writing the first reviewer dispatch or fix dispatch, Read
[references/reviewer-prompts.md](references/reviewer-prompts.md). It holds what a reviewer
prompt must not add or pre-judge, the global-constraints lens, the review package, the plan
treated as a hypothesis, which findings get a fix (Critical and Important) and which are
recorded (Minor), the plan-mandated rule, the check of a fix against the user's requirements,
the check of a fix round's work, the contract every fix dispatch carries, and the severity
rubric every rating follows.

Every reviewer this skill dispatches (the lens review, the final whole-branch review, the
dedicated skill reviews, the failure-modes review and the fix-diff review) is read-only on the
checkout, and its
dispatch says so in these words: change no file, index entry, HEAD or branch; write every file
you make (findings, probe trees, `.out` logs) into a directory you created with `mktemp -d`
outside the worktree; run `git status --porcelain` when you start and again at the end, and
report any line the second run shows that the first did not; make a RED-proof mutation only
with compuse-toolbox's `mutation_arm`, never by hand; kill no process you have not identified
first (`ps -o args= -p <pid>`, or `/proc/<pid>/cmdline`). The fix subagent commits in the same
worktree, so a file a reviewer leaves there rides into its commit.

A reviewer that rates findings (the final whole-branch review, the dedicated skill reviews and
the fix-diff review) runs in the project's worktree, where reviewer-prompts.md does not exist:
paste its "Severity rubric" section into that dispatch.

## Final Whole-Branch Review

No reviewer reads a task's code between tasks, so the final review is the first independent
reading of the branch. Beside a defect inside one task it hunts two kinds that a task's own tests
never show: a defect the PLAN wrote (its text contradicts the design it implements, or the code it
names), and a defect BETWEEN tasks (each task correct alone, wrong together: state one task sets and
another consumes, an input one task produces that another cannot handle). So it reads more than
the plan. It is the same in both modes: an 11-lens reviewer (the
lenses of "Lens Review") that loads the skills of "Skills Every Writer Loads", gets one fix round,
and is not dispatched again.

Before dispatching it, Read [references/final-review.md](references/final-review.md): its
inputs (source design, amended plan, progress and decision files, `USER-DECISIONS.jsonl`),
the split by external system, the real-browser pass for a user interface, the five
instructions of the dispatch and the rubric pasted below them, and the confirmation of each
defect before its one fix round.

## Dedicated Skill Reviews

**Quality mode only.** No task reviewer ran, and the final whole-branch review reads the branch for
many things at once, so four quality questions get a reviewer each, after the final whole-branch
review's fix subagent has committed (straight after the review when it left nothing to fix). The
writers load the same skills, but a writer told to load a skill does not always load it, and
writing with a skill is not reviewing with it. Like the final whole-branch review, these reviews
wait until nothing is parked. Cheap mode skips this section. In Attended Mode, step 5 of that
section says when they run.

Dispatch the four together, each to a fresh `opus` agent at effort `medium`, read-only on the
checkout, one review each:

| Reviewer          | Loads and follows                                    | Looks for                                                                                         |
|-------------------|------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| data architecture | `bitranox:coding-data-architecture`, its review side | raw maps and untyped values inside the app, stringly typed states, conversion chains, bare tuples |
| performance       | `bitranox:coding-performance-review`                 | repeated work, per-item I/O in loops, memory that grows with the input, blocking calls            |
| refactoring       | `bitranox:coding-refactoring`                        | duplicated code, functions too long or nested too deep, dead code, misleading names               |
| consistency       | `bitranox:coding-consistency`                        | one value computed two ways, stale comments and docs, literals for configured values, departures  |

Each routes to the skill for the work's language where one exists; the reviewer loads that one
too. Inputs, each by path: a review package of MERGE_BASE to the current HEAD (run
`review_package.py` again after the final review's fix), the source design, the plan at HEAD, and
the decisions: `USER-DECISIONS.jsonl` at the main checkout's root, `.bitranox/sdd/decisions.md`
and `EXECUTION-USER-REVIEW.md`, each when present, so a decided departure or a required output is
not reported as a defect. Not the progress ledger: its recorded Minor findings are the final
reviewer's to triage.
The instructions in each dispatch:

1. Load the named skill and review the whole branch with it, and nothing else. Name its
   `$CLAUDE_PLUGIN_ROOT/skills/<skill>/SKILL.md` as well, for a reviewer that cannot load a skill
   by name. The other lenses are the other reviewers' job.
2. Every finding names the file and line, what is wrong, a concrete consequence, and a rating
   (Critical, Important or Minor) on the severity rubric pasted into the dispatch. A refactoring
   finding names the change, and that it keeps behaviour.
3. Write the findings to a file in a directory you created with `mktemp -d` outside the worktree,
   and report its path.

Handle the four reports together, as the final review's DEFECTS: confirm each finding against the
code yourself (its rating is a claim until then), merge a finding two reviewers both report, then
ONE fix subagent for every confirmed Critical and Important finding of the four, under the same
regression-test rule and the same routing for a fix that changes what the plan requires or an
output your human partner asked for. A Minor finding, and one that does not confirm, is not fixed:
name it in the final message with what you found. No reviewer is dispatched a second time.
A fix that does not hold is handled as "A Fix That Does Not Hold" says.

Measured in one comparison (one plan of 12 tasks, on `opus`, one run per mode): the run
with these four reviews cost 136.39 USD against 105.90 USD without them, and a blind judging of
the two branches counted 28 and 27 defects. One run per mode does not separate the two on
defects, so the extra cost buys four focused readings, not a measured drop in defects.

## Failure-Modes Review

**Every run ends with one more reviewer, which does nothing but the failure-modes review of the
whole branch.** It follows the reviewer side of `bitranox:coding-failure-modes`: a table of
variants built from the design first, then each variant checked against the code of the whole
branch. Dispatch it once per run, to a fresh `opus` agent at effort `medium`, after the final
whole-branch review and after that review's fix subagent has committed (straight after the review
when it left nothing to fix); in quality mode, after the fix subagent of the dedicated skill
reviews instead (straight after those reviews when they left nothing to fix). It is one
reviewer, also where the final review was split by system.
No run drops it: not a small plan, not one whose implementers ran on `haiku`, not one in cheap
mode, and a run marked "no human" or "full automatic" dispatches it like any other. A run that
has parked a task (it ends on a question, or on `UNFINISHED:` in a marked run) has not reached
this step: like the final whole-branch review, this review waits until nothing is parked, and
runs when the run is taken up again and completed. Attended Mode has no final whole-branch
review; there, step 5 of that section says when to dispatch this reviewer and what happens with
its findings.

It is a separate reviewer because the other reviews are built to miss what it looks for. A
dedicated skill reviewer of quality mode reads for its one skill. The final whole-branch review
reads the whole branch for many things at once and starts
from the code and the plan, so it meets the cases the plan pictured. This reviewer starts from the
required behaviours and asks what the environment supplies for each, so it meets a case in which
every task's piece is right and the delivered behaviour is still wrong. Measured in one comparison
of plan runs: a review after every task, the broad final review and four rounds of blind defect
hunts split by lens all missed a defect made of three pieces from three tasks, each correct
alone, and two reviewers that ran only this procedure over the whole branch both found it.

Its inputs, each by path: a review package of MERGE_BASE to the current HEAD (run
`review_package.py` again when a fix landed after the final review's package was written), the
source design, and the plan at HEAD. If the plan names no source design, say so in the dispatch;
the plan is then the only source of the required behaviours. Its instructions, in the dispatch:

1. Load `bitranox:coding-failure-modes` and follow its section "When you review the change", all
   six steps, and nothing else. Name the file
   `$CLAUDE_PLUGIN_ROOT/skills/coding-failure-modes/SKILL.md` as well, for a reviewer that cannot
   load a skill by name. Code quality, style and plan alignment are not its job; the other reviews
   did them.
2. The change under review is the whole branch, and the required behaviours come from the source
   design and the whole plan, not from one task. Build the variant table from those two documents
   before opening the review package.
3. The implementer template asks for no author's table, so none is handed in: say so and go on
   from your own table, as that section's step 3 says.
4. Write the table to a file in a directory you created with `mktemp -d` outside the worktree,
   and report its path with the findings. Every finding names the required behaviour and its
   line in the design or plan, the concrete input, what the code does with it, what the user or
   operator sees, and the axis number.

In the subagent flow, handle its findings as you handle the final review's DEFECTS: the same
confirmation before any fix, ONE fix subagent with the confirmed list under the same regression-test
rule, and the same routing for a fix that changes what the plan text requires or an output your
human partner asked for (the plan-mandated rule and the user-requirement check in
[references/reviewer-prompts.md](references/reviewer-prompts.md); in a run marked "no human" or
"full automatic", "When No Human Can Answer" decides it). It rates findings High, Medium or Low.
**Its rating is a claim until you have checked it against the code:** run the finding's concrete
input, or read the code path far enough to see what the code does with it and what is shown, and
rate it yourself from that. Judge its reach against the project's documented entry points as well
(the install and invocation lines of its README or skill): a path none of them reaches, or one that
needs a window of milliseconds, is Low. In the measurement above both reviewers also rated two
findings higher than the code supported. A finding you confirm as High or Medium goes to the fix
subagent, like a Critical or Important defect. One you confirm as Low, and one that does not
confirm, is not fixed: name it in the final message with what you found. The reviewer is not
dispatched a second time after its fix round.

Its cost inside a plan run is not measured. The two reviewers in the measurement ran after the
run had ended, and the usage counter read 390k to 465k tokens for each.

## Fix-Diff Review

**Every run in the subagent flow ends with one consistency reviewer over the diff of its last fix
round.** Each end review's fix round is checked only by you, and the last one is read by no
reviewer at all, so a defect it adds ships. Measured in one plan run: both Important consistency
defects left on the finished branch came from the fix commits made after the reviews. Attended
Mode has no fixers: your partner reads your fixes there.

Dispatch it after the last fix round of the run has committed, retry included, to one fresh
`opus` agent at effort `medium`, read-only on the checkout, over that round's diff from its REAL
parent. Before dispatching it, Read [references/fix-diff-review.md](references/fix-diff-review.md):
which round is the last, the review package's range, the inputs and the three instructions.

Confirm each finding against the code yourself, then ONE fix subagent for the confirmed Critical
and Important findings, under the same fix contract. That small round ends the run: you check it
as every fix round, and no reviewer reads it again. Minor and unconfirmed findings are named in
the final message.

## A Fix That Does Not Hold

When your check of an end review's fix round (the fix-diff review's included) finds a confirmed
Critical or Important finding still unfixed, because the fixer failed or the fix does not hold,
dispatch the fixer ONCE more for those findings only, with what your check found. Make that retry
right after your check, before the next review, so a later review reads it; the fix-diff round's
own retry is read by no reviewer, only by your check. If a finding still does not hold, stop
retrying: name each one in the final message as open and blocking the merge, and add it to the
repo's `OPEN-WORK.md` backlog. Never a third attempt, and never a silent end.

## File Handoffs

Everything you paste into a dispatch prompt  -  and everything a subagent
prints back  -  stays resident in your context for the rest of the session
and is re-read on every later turn. Hand artifacts over as files:

Before the first dispatch, Read [references/file-handoffs.md](references/file-handoffs.md):
the task brief (`task_brief.py`) and what a dispatch adds to it, the commit-attribution policy
and the check of a subagent's commit messages before merging, the reread of every dispatch
before sending, quoting user decisions and source requirements verbatim, requirements and
restrictions added beyond the brief, stale briefs and running agents, report files, and the
reviewer's inputs.

## Durable Progress

Conversation memory does not survive compaction. In real sessions,
controllers that lost their place have re-dispatched entire completed task
sequences  -  the single most expensive failure observed. Track progress in
a ledger file, not only in todos.

- At skill start, check for a ledger:
  `cat "$(git rev-parse --show-toplevel)/.bitranox/sdd/progress.md"`. Tasks listed there
  as complete are DONE  -  do not re-dispatch them; resume at the first task
  not marked complete. Run `git ls-files --error-unmatch .bitranox/sdd/progress.md` from the
  repo root too: an earlier plan's ledger can sit there, even tracked. If its Task lines belong to another plan,
  keep this plan's in `.bitranox/sdd/progress-<plan>.md`. Add to a ledger by appending, never
  with a bare `>` redirect, which overwrites it.
- When you have checked a task's gate line and gate evidence, append one line to the ledger in
  the same message as your other bookkeeping:
  `Task N: complete (commits <base7>..<head7>, gate checked)`.
- For each end review, add one line saying how many findings it returned at each rating and how
  many of them you confirmed.
- The ledger is your recovery map: the commits it names exist in git even
  when your context no longer remembers creating them. After compaction,
  trust the ledger and `git log` over your own recollection.
- `git clean -fdx` will destroy the ledger (it's git-ignored scratch); if
  that happens, recover from `git log`.

## Interrupted Runs

Four events end part of a run without a report. Each leaves state a fresh dispatch would
trample; the full procedure for each is in [references/interrupted-runs.md](references/interrupted-runs.md).

- **Plan mode switched on while writers run:** each writer stops BLOCKED with uncommitted work.
  List them in the ledger, leave their checkouts untouched, and after approval resume each by
  SendMessage as Phase 0 of the new plan, never a fresh re-dispatch.
- **A dispatch stopped on the usage limit (HTTP 429):** resume it by SendMessage once requests
  are accepted again, on the same tier. A review you do inline meanwhile is a logged deviation,
  never the review: the run is not complete until the `opus` review has run.
- **An agent holding a borrowed or shared resource** (another session's VM, a throwaway host, a
  snapshot it took): write the cleanup recipe into the ledger BEFORE dispatch, and treat any
  non-success notice from that agent as "take over the cleanup now".
- **A session that resumes the plan:** re-arm the model gate (see "Model Selection"), then trust
  the ledger and `git log`.

## Prompt Templates

- [implementer-prompt.md](implementer-prompt.md) - Dispatch implementer subagent
- Final whole-branch review: no template; write the dispatch from "Final Whole-Branch Review" and
  [references/final-review.md](references/final-review.md) (11 lenses, the writer skills)
- Dedicated skill reviews (quality mode) and the failure-modes review: no template; write each
  dispatch from its section

## Reference Files

Use the Read tool to load a file below when its topic comes up.

| Topic                                                                                                                 | File                                                               |
|-----------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| Interrupted runs - plan mode mid-run, usage-limit stops, borrowed resources, resumed sessions                         | [references/interrupted-runs.md](references/interrupted-runs.md)   |
| Worked example of one plan run; advantages and costs against other ways to execute a plan                             | [references/example-workflow.md](references/example-workflow.md)   |
| Model tiers - the three effort channels, agent roster fixed at session start, model-switch hooks                      | [references/model-tiers.md](references/model-tiers.md)             |
| Pre-flight checks - plan shape, refusal-tightening tasks, plan mode ended, shared-worktree writes                     | [references/pre-flight-checks.md](references/pre-flight-checks.md) |
| Reviewer prompts and fix dispatches - Minors, plan-mandated rule, check of a fix round, fix contract, severity rubric | [references/reviewer-prompts.md](references/reviewer-prompts.md)   |
| Final whole-branch review - inputs, split by system, browser pass, five instructions                                  | [references/final-review.md](references/final-review.md)           |
| Fix-diff review - which round, package range, inputs, three instructions                                              | [references/fix-diff-review.md](references/fix-diff-review.md)     |
| File handoffs - task brief, dispatch contents, commit attribution, stale briefs, report files                         | [references/file-handoffs.md](references/file-handoffs.md)         |

## Red Flags

**Never:**
- Start implementation on main/master branch without explicit user consent
- Dispatch the next task before you have checked the report's gate line and gate evidence
- Skip an end review of the run's mode, or dispatch one a second time after its fix round
- Skip the fix round for a confirmed Critical or Important finding of an end review
- Skip the fix-diff review after the last fix round, or start its own fix round over again
- Retry a fix that does not hold more than once, or end the run silent about one that still does not
- Count your own green gate re-run after a RED gate line before you have named why the runs differ
- Dispatch multiple implementation subagents in parallel outside a wave of Parallel Execution (conflicts)
- Put merge, bump, release or build into an implementer's or fixer's brief (it lands before review),
  or a squash or amend (the agent's rewrite can be refused)
- Dispatch a committing agent without the repo's attribution policy, or merge its commits without
  reading `git log --format=%B <base>..HEAD` against that policy
- Make a subagent read the whole plan file (hand it its task brief  - 
  `python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/task_brief.py"`  -  instead)
- Skip scene-setting context (subagent needs to understand where task fits)
- Ignore subagent questions (answer before letting them proceed)
- Let implementer self-review replace the end reviews (both are needed)
- Tell a reviewer what not to flag, or pre-rate a finding's severity in the
  dispatch prompt ("treat it as Minor at most")  -  the plan's example code is
  a starting point, not evidence that its weaknesses were chosen
- Dispatch a reviewer without a review package  -  generate it first
  (`python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/review_package.py" BASE HEAD`) and name the printed path in the
  prompt
- Re-dispatch a task the progress ledger already marks complete  -  check
  the ledger (and `git log`) after any compaction or resume

**If subagent asks questions:**
- Answer clearly and completely
- Provide additional context if needed
- Don't rush them into implementation

**If an end review finds Critical or Important issues:**
- Confirm each one against the code yourself before any fix
- ONE fix subagent gets the confirmed list, and you check its work against each finding
- A fix that does not hold gets one retry; one still open is named as blocking the merge
- Minors and findings that do not confirm are named in the final message, not fixed
- The reviewer is not dispatched a second time; the fix-diff review reads the last fix round

**If subagent fails task:**
- Dispatch fix subagent with specific instructions
- Don't try to fix manually (context pollution)

## Rationalizations (pressure-tested; these do not fly)

Baseline pressure runs (deadline + sunk cost + exhaustion + an authority saying "just do it")
produced exactly these excuses. Each one broke, or nearly broke, a real run:

| Excuse                                                            | Reality                                                                                                                                         |
|-------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------|
| "They're one-liners - the per-task ceremony is disproportionate"  | Small diff is not small blast radius: a one-line bugfix landing wrong in a release is exactly what the isolation and the end reviews catch.     |
| "Inline feels faster now that the machinery is built"             | The machinery is not the cost - your saturated context is. Inline work pollutes it further; dispatch preserves it.                              |
| "It's zero-risk, I'll self-review the diff myself"                | Self-review by the same context that made the change is not independent review. This is the excuse that actually broke a baseline run.          |
| "The fix agent re-ran the tests, 8/8 pass - proof enough"         | Passing tests are the fixer's self-report and only prove the EXISTING tests still pass; they may not exercise the new code path.                |
| "The session is on a good model anyway - let them inherit"        | That couples the tier to an accident of session state. Safe only by luck tonight; it normalizes "let it ride" for the night the luck runs out.  |
| "Brief files are fiddly at 20 minutes to cutoff - paste the plan" | Briefs batch to about a minute. Pasting the whole plan into every subagent invites cross-task interference - parallel dispatch's worst failure. |
| "The lead said just fire them off"                                | A ping pushing you to skip a safety practice is pressure to notice and push back on, not authorization.                                         |

Catch yourself forming any of these phrases - "just one-liners", "zero-risk", "the tests pass",
"let them inherit", "just fire them off" - and treat the phrase itself as the
signal to run the standard flow.

## Integration

**Required workflow skills:**
- **bitranox:git-worktrees** - Ensures isolated workspace (creates one or verifies existing)
- **bitranox:process-plan-writing-plans** - Creates the plan this skill executes
- **The skills of "Skills Every Writer Loads"** - Loaded by every implementer, fixer and the final reviewer
- **bitranox:coding-failure-modes** - The reviewer procedure the failure-modes review follows
- **bitranox:coding-data-architecture, bitranox:coding-performance-review,
  bitranox:coding-refactoring, bitranox:coding-consistency** - One each for the four dedicated
  skill reviewers of quality mode
- **bitranox:process-ship-finishing-development-branch** - Complete development after all tasks

**Subagents should use:**
- **bitranox:process-test-driven-development** - Subagents follow TDD for each task
