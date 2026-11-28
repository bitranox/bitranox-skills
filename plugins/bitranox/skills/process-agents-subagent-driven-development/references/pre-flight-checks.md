# Pre-flight checks before the first dispatch

Reference page of `bitranox:process-agents-subagent-driven-development`, read from
its SKILL.md ("Pre-Flight Plan Review").
SKILL.md holds the procedure; this page holds the detail it points at.

**Check the plan's SHAPE in the same pass.** `task_brief.py` extracts a task by its
`Task <id>` heading and prepends the plan's `Global Constraints` section. A plan written in plan
mode as Context / Design / Verification prose, or with its tasks as a numbered list
(`1. **Spike**: ...`) or as numbered sections (`## 1. Parser`), has neither, and the script exits 1
saying the plan has no task headings at all. Do not hand-cut briefs with `sed`: they lose the
constraints block, and with it the decisions every task relies on. Restructure the PLAN first,
content unchanged: the decisions, measured facts and design under `## Global Constraints`, one
`### Task <id>: <name>` heading per task. Commit it where the plan is tracked, and log the
restructure in `EXECUTION-USER-REVIEW.md` as a decision you took.

**In a worktree-isolated session (EnterWorktree) that log is a different file.** The worktree guard
refuses an edit of the main checkout's `EXECUTION-USER-REVIEW.md`, and the file is gitignored, so
the worktree has no copy. Keep a gitignored copy at the worktree root and fold it into the main
log at merge (after ExitWorktree keep).

**A task that ADDS or TIGHTENS a refusal** (a new validator, an empty-directory check, a stricter
path rule) also breaks every existing test, fixture and doc example that relied on the old
leniency, and those are part of the task. Before dispatching it, find them: grep the tests and
fixtures for the shape the new check refuses, or apply only the new check with compuse-toolbox's
`mutation_arm --mutate` and run the affected test files once. Name each one in the task's Files
list (amend the plan and regenerate the brief). A brief silent about them reaches the implementer
as a STOP, or as a test edit nobody can explain in review.

**A brief's "stop if an existing test asserts the old behaviour" must add: decide by the test's
SUBJECT.** A bug fix also breaks tests that passed only because the bug masked an input they
never meant to depend on (a rounding that swallowed a default offset under a scaling test). Such
a test keeps its subject and its expectation: the implementer pins the masked input with a
comment saying why, and STOPs only when the test is about the old behaviour itself. The
implementer template carries this rule; keep it when you write a brief's constraints by hand.

**Plan mode must have ended before the first dispatch.** A subagent dispatched
while the session is still in plan mode has been observed to inherit it: it
explores, writes a plan file of its own and returns "ready to execute on
approval" instead of code. A user who approves by REJECTING the ExitPlanMode
call with approving text ("yes, do it") has not ended plan mode, and the
session can stay in it for several turns. Before dispatching an implementer,
confirm plan mode has actually ended: the "Exited Plan Mode" notice has
arrived, or a Write outside the plan file succeeds. An implementer that comes
back with a plan and no code is obeying the mode, not being timid: resume that
same agent with an approval message via SendMessage ("approved, execute now")
rather than re-dispatching from scratch, since its plan and context are
already right. Plan mode switched on while writers are ALREADY running is a different case, with
code already written: see "Interrupted Runs" in SKILL.md.

**Before the first dispatch, settle what the session itself writes into the shared worktree.**
Implementers and fixers commit from the tree you work in, and the commit gate reads that working
tree whole. Commit your own edits there (a record file, an in-session task) before a writer
commits, or give the writers a separate worktree: otherwise a writer's pathspec commit is refused
over a file only you touched, and a fixer round is lost. The `reformat-md-tables` hook also writes
there: it realigns the tables of every markdown file a Write or Edit targets or a Bash call leaves
freshly changed. When the plan forbids editing markdown, or the checkout is a vendored upstream
whose docs follow someone else's style, run `git config bitranox.reformatMdTables false` inside
the checkout before the first Bash call (at once, if Bash already ran, then check `git status`
for tables it already realigned), and after the first dispatch check `git status` for markdown
nobody meant to change.

**Never resume a FINISHED writer while another writer works in the same worktree.** Send a late
item to the writer that is running, or to the next one. And tell every fixer to undo only the
gate's own hunks, after reading `git diff`, never `git checkout -- <file>` on a whole file.
Measured: a resumed fixer ran `git checkout -- pyproject.toml uv.lock` to undo the gate's version
bump, wiped the other writer's uncommitted step, and that writer's gate then ran on a changed file.
