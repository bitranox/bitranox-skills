# Proving a plan: more traps, drafter fan-outs, review rounds, branches and twins

Detail for `SKILL.md` of process-plan-writing-plans: "File Structure" sends you here before you
split the work into parallel branches or change a file that has a twin in another repo, and
Self-Review item 9 ("Run the plan's code") before the run. Hand this page to a delegated runner
together with item 9's text.

## More ways the run of the plan's code checks the wrong thing

These add to the three traps item 9 lists.

- **A child process started with its own environment drops `PYTHONPATH`.** Item 9's
  `PYTHONPATH=<scratch>/src` reaches only processes that inherit it. A test that starts a child
  with a fresh or filtered environment (an MCP stdio server through
  `StdioServerParameters(env=...)`, any `subprocess` call given `env=` built without
  `os.environ`) runs the child on whatever the
  venv has installed: the main checkout's source through an editable install, or an earlier
  RELEASE of the package sitting in `site-packages`. The test then fails or passes on the old code
  while every gate stage reads green. Before the run, make the child import the code under test
  once and print the package's `__file__`, and compare it with the scratch clone's `src`. When a
  test fails only in the scratch run and starts a child, check the child's environment first;
  forward `PYTHONPATH` in the scratch clone only (or give the clone its own venv with an editable
  install of the clone), never in the plan's code, and re-run.
- **Prove on every axis the release gate covers, not only the one `make test` covers.** A gate
  that type-checks and tests only the NEWEST declared Python (bmk's `make test`; its `make test-all`
  runs each declared minor) lets a stdlib difference in the floor version through every task gate
  and every review, to be found at release. Run the type checker against the floor interpreter too
  (`pyright --pythonpath <floor venv>/bin/python`) and for every platform the gate types
  (`--pythonplatform Linux`, `Windows`, `Darwin`). Where the gate also runs a Windows stage, build
  test paths with `pathlib.Path`, never a POSIX string literal, and guard a POSIX-only call
  (`os.mkfifo`) so the Windows type pass knows it is not reached there.
- **A gate stage the scratch clone cannot reach is NOT RUN, never passed.** A clone outside the
  tree a remote stage can see (bmk refuses a project "not below windows.local_share_root", exit 2,
  for its Windows stage) cannot run that stage. Put the scratch clone below that root, or report
  the stage as NOT RUN and write into the plan that the first gate run in the real checkout is the
  first run of the code on that platform. A pass with the stage skipped (`BMK_SKIP_WINDOWS=1`) is
  never reported as the full gate.
- **The gate's own edits get into the per-task commits.** A gate that raises dependency floors or
  re-locks (bmk rewrites `pyproject.toml` and `uv.lock`) puts a change no plan block writes into the
  task's commit, and the replay comparison fails. In the scratch clone, restore those files after
  each gate run, before committing the task, and note in the plan that the executor's gate will
  make the same refresh. Where a plan block edits one of those files itself, restore it to that
  block's version, not to the commit before.
- **Fence an edit-anchor fragment `text`.** A block that only shows the lines a Change step
  searches for is not code the formatter may touch: fence it `text` (or `diff` when it shows the
  change) so a Markdown formatter over the plan file leaves it alone.
- **Generated code blocks lose bytes to `rstrip()`.** When a script writes diffs or files into the
  plan's Markdown, strip only trailing NEWLINES (`rstrip("\n")`), never `rstrip()`: a unified diff
  whose last hunk ends on a whitespace-only context line loses that line and `git apply` refuses
  the block as a corrupt patch. A drafter that applied its own patch FILES stays green; compare each
  block in the plan byte for byte with the patch it was generated from, or replay from the plan
  text.

## Drafting and proving a long plan with subagents

For a plan over a day's work with complete code in every task:

- **The controller fixes the interfaces first,** in a decomposition file whose `Produces:` names
  are binding for every drafter, and each drafter appends a "Settled after Task N" section to it
  naming what it had to decide. The controller's context then holds reports, not drafts.
- **Sequential drafters share one scratch clone:** each applies its blocks from files, commits,
  and replays the plan text onto the previous tip to a tree-identical result, with the planted
  one-character control (item 9's stand-in rule).
- **Parallel drafters each get their OWN scratch clone and venv.** In a shared clone one drafter's
  whole-suite run overlaps another's uncommitted edits, and every child-process test imports the
  clone through the editable install, so the green run proves nothing about the commit it names.
  Run the final proof by checking out each task's commit in a pristine clone with its own editable
  venv, then the whole suite on the last commit.
- **A behaviour claim in a drafted task is checked against the current code** before it is logged
  as a decision or carried into the plan: "stays refused (today's behaviour)", "unchanged", "as
  now". A drafter writes what it expects the code to do; read the branch that decides it.
- **Copy the drafts out of the session scratchpad before any pause:** the task texts, the notes
  and a `git bundle` of the clone, into an ignored directory of the worktree. A scratchpad does
  not survive a reboot or a cleanup, and a budget pause mid-task then costs the drafts.

## Review rounds on the plan

When a plan goes through several review-and-fix rounds and each fix round introduces the next
round's findings, brief the fixer to keep edits minimal and to list the line ranges it changed,
then verify that diff yourself (each fix against its finding, nothing else moved) instead of
running another full review round over the whole plan.

## Branches and twins

- **Parallel branches per feature group:** before the DETAILED plan relies on one worktree or
  branch per group over a shared base, check that each group merges alone: cherry-pick each
  group's commits ALONE onto the base. Groups that each edit a changelog, a shared registry or
  index, or one shared module conflict that way; put them on one ordered branch instead.
- **A file with a twin in another repo:** before writing a task that changes such a file (a skill
  page a tool repo ships and a marketplace mirrors, a vendored copy, a file a template
  distributes), find the twin. For a bitranox skill,
  `python3 plugins/bitranox/hooks/repo-gate.py --mirrors` in the marketplace checkout lists the
  pairs, or compare the page with the other repo's default branch. If there is
  one, the plan schedules the edit for BOTH copies in one release, each repo with its own version
  bump, and never states from memory what the other copy holds.
  Put both edits into the SAME step, both written before either is committed: a commit gate that
  compares the copies refuses either one while the other does not match. When the page describes
  something not yet released, that step belongs to the release, not to an earlier task.
