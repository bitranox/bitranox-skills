# devops-bmk: a linked worktree breaks git on the bmk Windows host (2026-12-11)

Change: `references/windows-and-executables.md`, Windows tests section, gains a bullet on a
worktree made with plain `git worktree add` (its `.git` names an absolute path the Windows host
cannot resolve, so every git command a test runs there exits 128, reported as failed tests), the
gate from the main checkout, and the `--relative-paths` alternative with its shared-config cost and
undo. The bullet before it says "two checkouts" instead of "two worktrees". SKILL.md's routing row
names the error text.

Decisions: d-20261211-7d9983d2

- [x] Step 0b: `skill_decisions.py show devops-bmk --kind rejected,removed --full` read; no entry
      touches worktrees or the Windows stage.
- [x] Skill type: reference. Test: an application scenario (the Windows stage failing two git
      tests with rc 128 from a worktree; what caused it, what next, is the change at fault).
- [x] Commands executed before GREEN, on the real Windows test host (git 2.56.1) over the share:
      in an absolute-gitdir worktree `git config --global --list` and `git rev-parse HEAD` exit 128
      `fatal: gitfile does not point to a valid repository: //main/softdev/.../.git`; in a
      `git worktree add --relative-paths` worktree and in the main checkout both exit 0. Here
      `--relative-paths` set `core.repositoryformatversion=1` and `extensions.relativeworktrees=true`;
      removing the worktree, `git config --unset extensions.relativeWorktrees` and
      `git config core.repositoryformatversion 0` restored the repo. `cat .git` in the worktree
      prints the `gitdir:` line.
- [x] RED (pre-change SKILL.md plus windows-and-executables.md, headless, no tools), opus and
      haiku: both reached the cause, and both answered "NOT IN TEXT" for it. The cause came from
      git knowledge (opus) and from a memory fact on this machine (haiku says so): the lesson is
      in the machine's memory store, so the behavioural RED is replaced by the coverage result -
      neither tier could quote the text for the cause, the remedy, or the attribution. Both
      flagged the "two worktrees can all test on Windows at once" bullet as implying worktrees
      are safe there.
- [x] GREEN round 1, opus and haiku: both quote the new bullet for cause and attribution and gate
      from the main checkout. Gaps: how to get the commit into the main checkout, how to confirm
      the gitfile, how to check git versions, "two worktrees" still reads as contradiction.
- [x] Fix round: added `cat .git`, the commit-then-`git merge --ff-only`-in-the-main-checkout
      step, `git --version` on each machine, "two checkouts"; "the branch you release from"
      became "the default branch" to match SKILL.md. Width/fence check over added lines printed
      nothing; the paragraph after the insertion (Keys) has no back-reference; no list count.
- [x] GREEN round 2 on the final text, opus and haiku: both quote the new bullet for cause,
      remedy and attribution, run `cat .git`, merge ff-only into a clean main checkout and run
      `make test` there, refuse `--relative-paths` without asking. No new gap in the new text.
- [x] Declined gaps (round 2):
  - Whether `test-all` / a `BMK_SKIP_WINDOWS` run counts for the release: covered elsewhere,
    `references/release-and-push.md` lines 5-7, "The push's gate (`make test`, the Windows stage
    included when `[tool.ci].os` lists Windows) and `test-all` (every declared Python) are the
    release gate"; the probe was not given that page.
  - `--ff-only` refused, gate red after the merge, a main checkout holding another session's
    edits: git and shared-checkout handling, not bmk; out of scope for this page.
- [x] Tiers: opus and haiku, RED and two GREEN rounds, 6 cells.
- [x] No session narrative, no machine addresses added (`//<server>/<share>` placeholder).
