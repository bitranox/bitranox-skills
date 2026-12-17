# More judging steps

Supporting page of `meta-skill-ab-test`. SKILL.md, "Judging the arms", holds the core procedure
(blind judges, the shared checklist, two checklist judges, the defect hunts, the departure rule);
these steps add to it.

## The user's decisions are part of the spec

When the arms could read the user's decision log (a `USER-DECISIONS.jsonl` or any answers file
the plan rests on), put the entries the plan rests on in the judge dir beside the spec. A
departure that follows a user answer the plan narrowed is ruled on its merit like any other
departure, with that answer as its ground, and the judge records a `user-answer` flag beside the
`stated`/`silent` flag. Measured: every arm's final reviewer read the log, one arm cited "your
answer" for two departures, and a judge given only the spec could not rule on them.

## A run-confirmed hunt finding overrides the checklist

After the defect hunts, check every hunt finding that a run CONFIRMED against ALL checklist
cells, not only for new rows: a hunt run that refutes a cell both checklist judges scored FIXED
overrides that cell, and the report says so. Two judges reading the same code agree for the same
reason; their agreement is not evidence against a run. Measured: both judges scored a walker
FIXED for skipping a pseudo filesystem below the root, and a hunter's run of the tool through a
symlink to `/` recorded tens of thousands of rows under it.

## An arm redefined mid-experiment

Write into `PREREG.md`, when the arm changes, which original question each arm still answers,
which it answers only in a narrower form, and which becomes untested; then report results per
original question in those terms, never as a bare "untested". Example: an arm planned as "the
plugin without the consistency skills" redefined as "with a dedicated consistency reviewer"
still answers "does an end review on that axis help", not "does the skill help".

## An OS stage run outside the sandbox

A stage run per arm after the run (the Windows suite on each arm's branch, say) gives FAILURE
counts, never defect counts. Classify each failure before reporting it: CODE (the arm's
product), TEST (a test that cannot pass on that OS, such as a POSIX-only assumption) or SPEC
(the plan pins the failing behaviour). Also check whether an arm rewrote the plan's tests to
match its own departure, which hides that departure from the suite: compare the arms' test
diffs, not only their failure counts. Measured: raw failures 7, 6 and 3 classified to product
defects 1, 0 and 0; two arms made the same departure, but one had rewritten its tests to match,
so only the other's suite went red.

## A review lens an arm adds

When a variant adds a review lens that a skill teaches (consistency, data architecture, input
sanitization), judge that axis with reviewers that load the same skill, one per arm, besides the
shared checklist: a few generic checklist items undercount it (measured: 2 against 2 on four
checklist items, 7 against 3 from skill-loading reviewers). Run at least two such reviewers per
arm before quoting the difference; one per arm cannot separate the lens from reviewer variance.

## Attributing a fix to a reviewer

`run` keeps each arm's coordinator and subagent transcripts under `arms/<label>/transcripts/`,
and `prune-run` leaves them in the run dir: check they are there (`subagents=` is not `-`)
before relying on them. When an arm adds reviewers that share one fixer, also require in the
task and `PREREG.md` that each fix commit names the reviewer and the finding it answers;
otherwise a later "which reviewer found this" cannot be answered from the commits.

## Reviewing an arm with `/code-review`

The built-in code-review skill takes a repository path as its target. Per arm, build a scratch
repository whose default branch is the base commit and whose second branch holds the arm's
commits (from the arm's `bundle.git`, or `<run dir>/branches.bundle` after `prune-run`), name
the repository and branch neutrally (`review-a`, `solution`; never the arm or variant), and
invoke the skill with the arguments `"<level> <repo path>"`. It reviews the branch against the
default branch there, runs its probes in that repository and returns its findings. Pick the
same level for every arm, and a level the user asked for; never `max` or `ultra` unasked.

## Landing the chosen arm's code

When the workpiece is a real project, the arms' code is real work that otherwise survives only
in `<run dir>/branches.bundle` after `prune-run`. After the verdict, put to the user which arm's
code to land, naming the scores that decided the pick. With their go:

1. fetch that arm's branch from the bundle under a name outside `abx/`
   (`git fetch <run dir>/branches.bundle abx/<run>/<label>:landing/<label>`);
2. in a worktree of its own (a live session may hold the main checkout), cherry-pick
   `<base>..landing/<label>` onto the workpiece's current default branch;
3. check the commits for attribution lines, private names and paths, and changes to
   template-managed paths (`.github/` of a repo whose CI is distributed from a template);
4. run the workpiece's own gate;
5. ask before any push to the workpiece's remote.
