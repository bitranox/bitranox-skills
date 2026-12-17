# File handoffs: briefs, dispatches, reports

Reference page of `bitranox:process-agents-subagent-driven-development`, read from
its SKILL.md ("File Handoffs").
SKILL.md holds the procedure; this page holds the detail it points at.

- **Task brief:** before dispatching an implementer, run this skill's
  `python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/task_brief.py" PLAN_FILE N` (from the repo under review)  -  it extracts the task's full text to a
  uniquely named file and prints the path. The brief opens with the plan's
  `Global Constraints` section, verbatim: a constraint that names the
  tasks it binds ("applies to Tasks 1, 2 and 6, so tests/test_launch.py is
  in scope") lives there and not in the task, so without it the task's
  Files list reads complete and is wrong. A plan that files constraints
  under any other heading gets none of them carried: reconcile the brief's
  Files list against those constraints yourself and forward each one that
  names this task. Exit 1 means no such task; exit 2 with a list of
  `line N:` headings means two headings share the id (a plan whose phases
  restart numbering) - never dispatch the pair as one task: ask the human
  which heading is meant, as for a plan contradiction whose fix changes
  the plan text, and re-run once
  the plan gives each its own id.
  Compose the dispatch so the
  brief stays the single source of requirements. Your dispatch should
  contain: (1) one line on where this task fits in the project; (2) the
  brief path, introduced as "read this first  -  it is your requirements,
  with the exact values to use verbatim"; (3) interfaces and decisions
  from earlier tasks that the brief cannot know; (4) your resolution of
  any ambiguity you noticed in the brief; (5) the report-file path and
  report contract; (6) for any agent that may commit, the repo's commit-attribution policy
  line (see the next bullet). Exact values (numbers, magic strings, signatures, test
  cases) appear only in the brief; the policy line is the one the dispatch repeats. Never add a
  merge, version bump, release or build step to an implementer or fixer dispatch: the agent does
  it before any independent review, and a defect the review finds is already on the main branch.
  You merge once the end reviews of the run's mode are done and the commit messages pass the
  attribution check below; a release or build is a dispatch of its own after that. Nor ask an
  agent to squash or amend: have it leave plain new commits and hand back the exact squash
  command and message file, and run the squash yourself. In auto mode the permission classifier
  judges each subagent's history rewrite on its own and refuses some, and a rewrite refused for
  the subagent is not yours
  to run on its behalf: that one goes to your human partner.
- **Commit attribution is a stated policy, never the subagent's default.** A subagent's harness
  can carry a system reminder telling it to append attribution lines to every commit (a
  `Co-Authored-By:` trailer, a "Generated with" footer), and the subagent follows it unless its
  dispatch says otherwise, whether the repo forbids such lines or requires different ones.
  Determine the policy once per run: your human partner's instructions (their standing rules
  included) first, then the project's `CLAUDE.md`/`AGENTS.md` or `CONTRIBUTING`, else the
  convention the repo's own `git log` shows. Write it into the plan's Global Constraints, so every
  brief states it, and into the `[ATTRIBUTION_POLICY]` line of every dispatch whose agent may
  commit, as the rule that governs over any conflicting reminder in the agent's context:
  "Commit messages: no tool attribution lines" and "Commit messages: end each with
  `Co-Authored-By: <assistant>`" are both valid policies.
- **Before merging or pushing a subagent's commits**, read their messages,
  `git log --format=%B <base>..HEAD` (`<base>` = the BASE you recorded before the dispatch; the
  branch's merge base before finishing the branch), and check each against the stated policy,
  both what it forbids and what it requires. A forbidden tool trailer shows in
  `git log --format=%B <base>..HEAD | grep -inE '^co-authored-by:|generated with'` (judge each
  hit against the policy: a human co-author can be allowed); a required trailer `<Key>` shows on
  every line of `git log --format='%h [%(trailers:key=<Key>,valueonly,separator=%x2C)]' <base>..HEAD`,
  and `[]` marks a commit without it. Reword a violation before the merge (a fix dispatch
  carrying the policy line, or a reword on the branch); never merge it to fix it later. A reword
  that changes only messages keeps the clean review valid, and needs no test re-run, when
  `git rev-parse --verify HEAD^{tree}` is the same before and after; then re-run the check.
- **Before you send any dispatch**, read the assembled prompt once more for two things that
  make an agent answer confidently from nothing:
  - an unfilled placeholder token (`EXCERPT_PLACEHOLDER`, `[BRIEF_FILE]`, `<paste here>`) left
    from a template or an earlier dispatch: the agent runs with no material and returns an
    empty or invented answer instead of asking;
  - a path that does not exist where the agent runs. A worktree holds only TRACKED files, so a
    project `CLAUDE.md` (or any doc you point at) that is untracked or gitignored is absent from
    every worktree: check with `git ls-files --error-unmatch CLAUDE.md` and, when it is not
    tracked, give the main checkout's absolute path instead. The same goes for a report path:
    name one the agent can write where it runs.
- **Quote a user decision verbatim, never the plan's restatement.** When a task rests on a
  decision your human partner took through a question, generate the brief with
  `task_brief.py PLAN_FILE N --decision "<text>"` (repeatable, one per decision): it quotes the
  decision's own text under "## User decisions" (the question, the chosen label, each chosen
  option's description, any note), from `USER-DECISIONS.jsonl` at the main checkout's root, where
  every answered question is logged. `<text>` must occur in exactly one record's question or
  chosen label; the script refuses (exit 1, naming the text) when it matches none or several, so
  lengthen it until it names one. Quote words of the question or the option label as recorded:
  the question's short header chip and a paraphrase of the decision match nothing. A decision
  given as a plain chat message has no record at all, so write it into the plan's Global
  Constraints. A reviewer reads the same plan text, so it judges against the same words. A plan's
  one-line summary of an option drops qualifiers, and code built and reviewed against the summary
  passes review while contradicting the decision.
- **A requirement you add from a source document** (the design, a spec section) quotes its
  sentence verbatim with the section it comes from, never your restatement: the implementer builds
  to your wording, so a restatement that shifts one word ("the connection is marked broken"
  restated as "that direction is broken") becomes the design. Record each requirement a dispatch
  adds in the progress ledger, and tell the final reviewer to check it against the text it cites,
  not against the dispatch.
- **A test you require beyond the brief names the defect it must catch, never its shape.** For a
  test of a wiring or a choice (which collaborator gets built, which branch runs), state the mutant
  it must kill ("with the stand-in still wired, the test fails") and leave the method to the
  implementer. A prescribed method is followed literally and can produce a test that asserts its
  own setup and stays green with the wiring broken; the stated mutant is also what the reviewer
  checks the test against.
- **A requirement you add beyond the brief that names an observable** (assert a flag, a status
  bit, a field): first grep that the code under change can PRODUCE it. A requirement copied from a
  reference implementation is a premise, not a fact about this code. If the mechanism is missing,
  say so in the brief: the plumbing is a decision of its own.
- **A restriction you add beyond the brief** ("do not run X", "skip Y", "leave
  Z alone") reaches the implementer with MORE force than the brief, and in auto
  mode the permission classifier enforces it too, refusing the step the brief
  asks for. Before adding one, read the task's FULL text in the brief file -
  every step body, not only the step headers - and never decide from a filtered
  view (a `grep` of step headers, `cut -c`, `head`): it drops a step's
  continuation lines, which is where a step's second action ("roll back, then
  restore-wu") sits. Short context is no exception: one brief costs less to
  read than the rerun a wrong restriction causes. When the restriction NAMES A FILE and says what
  it holds ("leave X alone, it is the deploy code"), read that file too: never characterise a
  file from a file list (a stopped run's `git status`, a diff stat), where a deleted file next to
  the one you worry about looks like part of it. Then:
  - no step needs the action and nothing is ambiguous: drop the restriction -
    the brief already does not ask for the thing you feared;
  - a step needs the action you meant to forbid: the step wins. Drop the
    restriction when your worry was the action itself; when the action is
    still unacceptable HERE (the target it runs against, data it would
    destroy), that is a constraint the plan does not state - last bullet;
  - the brief is genuinely ambiguous and the plan or an earlier task settles
    it: write that under item (4) as a positive pointer that quotes the brief
    text it clarifies ("the rollback is Step 6's command"), never as a bare
    prohibition;
  - the plan settles nothing - a meaning nobody chose, or a constraint it does
    not state ("never against staging", or a restriction you still want
    although the first bullet says to drop it): ask the human before
    dispatching, then put the answer into the PLAN and regenerate the brief,
    as for a stale brief below. Never pick the answer yourself, in the
    dispatch or in the plan.
- **Stale brief:** a brief is a snapshot of the plan, and the work moves under
  it. The brief is the implementer's requirements, so a stale line arrives with
  full authority. Before generating or dispatching any task after the first,
  re-read it and the plan's Global Constraints against the shipped code when
  any of these happened since the plan was written:
  - a fix or a sent-back task changed behaviour (removed or reshaped a mechanism), not
    just fixed a bug: later tasks still describe the old behaviour, in prose,
    docs and CHANGELOG lines alike;
  - a fix changed code the plan pins verbatim as a code block: a regenerated
    brief, even for the same task's next fix round, hands the old block back;
  - a task's report names a deviation from its brief that you ACCEPT (a keyword not added, a
    renamed function, a different signature): before marking the task
    complete (or, once it is complete, now), grep the remaining tasks and the
    plan for the planned name, then either send the task back to have the deviation fixed
    or correct every later task that depends on it,
    and record the deviation in the progress ledger
    beside the task;
  - a fix round ADDED something a later task must consume or carry on (a new counter or field, a
    new session rule): write it into that later task's plan section in the same turn the fix
    lands. That task's code block in the plan does not carry it, so a brief generated later from
    the plan drops it;
  - a decision changed how work is DONE (the gate command, a lock, the commit
    form, the test invocation), wherever it was recorded: grep the Global
    Constraints for the retired mechanism and replace it with the new one in
    the same turn, because that block
    reaches every later implementer with the most authority, and re-reading
    "the task" never covers it;
  - fix commits of an earlier milestone or run (task, end-review or failure-modes fixes) changed
    files that a later milestone's tasks carry as verbatim code drafted against the code AS
    PLANNED. This holds for the first task of a new run too. Before its dispatch, list per later
    task which of its Files those fix commits touched (`git diff --name-only <fix range>`), then
    amend the plan's block, or tell the implementer to adapt minimally and report each
    adaptation; re-anchor any mutation battery arm written for those lines, and add an
    "Execution notes" line to the plan per departure a fix made.

  Amend the PLAN, then regenerate the brief. When a correction cannot wait, put
  it in the dispatch as governing over the brief and name the brief text it
  supersedes. Check by grep that each symbol the Files list names lives where
  the plan says. When an earlier task was sent back, forward the
  findings that apply to later tasks as short rules under dispatch item (3),
  never as that task's history.
- **Agents already running are a bet on the plan.** Every dispatched brief
  freezes the plan's assumptions into a fresh context, so a plan defect voids
  every agent in flight at once, not only the next brief, and their tokens are
  already spent. Dispatch no further ahead than the plan is validated: the next
  task's implementer waits for your check of the current task's report, and no background
  queue of later-task implementers or fixers runs ahead of it, however
  much spare capacity there is (one more reason for the Never rule against
  parallel implementers). Two signals are an order to stop dispatching, not to
  backfill the queue: a fix that changes behaviour, and a pending user
  decision that later tasks depend on. When the plan is being rewritten, stop
  new dispatches first, then decide what to do with what is already running.
- **Report file:** name the implementer's report file after the brief
  (brief `.../task-<ID>-<plan8>-brief.md` -> report `.../task-<ID>-<plan8>-report.md`, where
  `<plan8>` is the plan-path digest `task_brief.py` puts in the brief's name) and put it in
  the dispatch prompt. The implementer writes the full report there and
  returns only status, commits, a one-line test summary, and concerns. Keep that shape: the
  harness refuses a subagent's Write by file NAME, and a name that starts with `report` or
  `findings` is refused ("Subagents should return findings as text"; measured with
  `report-task1.md`, `report.md`, `findings_batch1.md`), while `task-1-<plan8>-report.md` and
  `fix-report.md` were written. An implementer whose write was refused puts the report in its
  final message, so check the file exists before you read it as the record.
- **A task in another project.** When a task changes code in a project other than the
  session's (a machine repo, a sibling library), read that project's memory index (the
  `CLAUDE.local.md` chain of its directory) before writing the brief, and copy every rule that
  binds the work into the dispatch, with the index path to read: facts filed there never load
  from your cwd. Measured: two recorded facts said a deploy runner shows nothing a passing hook
  prints and only the last line of a failing one; neither loaded from the run's cwd, and a task
  whose pass criterion was "its output shown" cost a fix round in three repos.
- **A task that names another plan section** ("per the design summary"): the brief carries the
  Global Constraints, the enclosing section's preamble and the task, nothing else.
  `task_brief.py` prints a `note:` line to stderr for each plan heading the task text names that
  the brief does not carry; name each in dispatch item (3) with the plan path, or copy the text
  the task relies on.
- **Reviewer inputs:** every reviewer gets its inputs as paths: the review package and the
  documents its section in SKILL.md names (for the final review, the list in
  [final-review.md](final-review.md)), plus the global constraints that bind the plan.
- Fix dispatches write their fix report (with test results) to a report file of their own and
  return a short summary; you read that file when you check the fixer's work.
