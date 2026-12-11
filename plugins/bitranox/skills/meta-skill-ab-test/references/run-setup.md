# Setting up a run: what seal refuses, what the sandbox hides

Supporting page of `meta-skill-ab-test` (SKILL.md holds the subcommands and the live-run rules).
Read it before `seal`: `abtest.toml`, the task files and the variants are frozen there.

## Paths and what seal refuses

- **Relative paths are fine.** The run dir, `init --repo`, `run --skills-repo` and
  `--credentials` are made absolute against the current directory when the command starts, so
  the frozen plugin checkout and the `prune-run` bundle always land in the run dir.
- **`skills_ref` and `base` must be full 40-character lowercase shas.** Expand a short one with
  `git -C <repo> rev-parse <short sha>` before writing it into `abtest.toml`.
- **A run dir needs at least one `[[variant]]`.** For a run dir meant to run only the control (a
  rerun of `C` under a higher cap, a fix round's own control), add a placeholder variant whose
  `dir` holds a copy of the shipped `SKILL.md` (with one `changes` entry saying it is a
  placeholder), write in `PREREG.md` that it is never run, and start every `run` with `--only C`.
- **`floor.suite_from` names ONE file.** A multi-file suite goes in as a tarball, with a
  `suite_cmd` that unpacks it first, for example
  `suite_cmd = ["sh", "-c", "tar -xf {suite} && python -m pytest acceptance -q"]`.
- **A failed gate skips the suite.** When the suite counts completeness and the arms' own test
  command may be red, give the floor a gate that only prepares the environment and run that
  test command inside `suite_cmd` before the suite, printing its exit code into the log:
  `suite_cmd = ["sh", "-c", "make test; echo make-test-rc=$?; python -m pytest {suite} -q"]`.
  The suite step's exit code stays the suite's own.

## What the sandbox hides from an arm

Under either bwrap kind the arm sees the root read-only, a private empty `/tmp`, an empty tmpfs
over the real home, and only its own worktree, home and config dir writable. The `home_links`
entries (default `.cargo`, `.rustup`, `.local`, `.cache`, `.gitconfig`) are linked into the
arm's home and re-exposed READ-ONLY.

- **A file the prompt names must be readable inside.** A plan or spec under the real home or
  `/tmp` is invisible to the arm: commit it into the workpiece at the base commit, or keep it in
  a directory outside both. Do not inline a large one into `task.md` instead: the prompt is one
  argv element of `claude -p`, and Linux caps one argv element at 128 KiB.
- **A gate that writes into a linked home dir fails inside.** A tool that self-updates into
  `~/.local`, or a uv cache under `~/.cache`, gets a read-only path and the arm's own gate exits
  non-zero before any test runs, so each arm improvises a workaround and adds noise to the cost
  comparison. Point such a tool at a writable path through a variable exported before `run` and
  listed in `[run] env_keep` (`UV_CACHE_DIR=/tmp/abx-uv-cache`: `/tmp` is the arm's private,
  writable tmpfs).
- **A gate that reads config from the real home sees none.** Example: a bmk workpiece whose
  `[tool.ci].os` lists a `windows-*` runner makes `make test` exit 2 inside every arm, because
  bmk's `[windows]` config under `~/.config` is hidden. Add `BMK_SKIP_WINDOWS` to
  `[run] env_keep` before `seal` (the profile is frozen there), export `BMK_SKIP_WINDOWS=1`
  before each `run`, and run the Windows suite on each arm's branch while judging. Never hand an
  arm a fleet credential to make it pass.
- **The floor runs outside the sandbox, with the user's environment,** so a clean dry run says
  nothing about the gate INSIDE it. Before a live run, check the gate once inside the sandbox with
  a one-task probe run (a throwaway run dir whose task is "run `<gate command>` and report its
  exit code and last lines"), and name its result in `PREREG.md`.
- **A tool the gate installs from the network is the newest at each arm's start.** A pre-run
  probe or a prep commit covers only the version it saw, and a newer release can change what the
  arm meets mid-run (measured: a build tool released between the probe and the first arm
  rewrote a generated file on every gate, and the arm spent decisions reverting it). Pin the
  tool's version for every arm, or record the version each arm ran under and compare it while
  judging.

## A workpiece that needs a remote host

The sandbox hides `~/.ssh`, and `run` has no per-arm setup or reset step. Either keep the arms
offline and check only the winner on the host once, or:

- create a dedicated key authorised ONLY on a throwaway VM, keep it in its own directory of the
  real home and list that directory in `home_links` (never `.ssh`: that would hand every arm
  every key on the machine);
- snapshot the VM, run one arm per `run --only <arm>` and roll the VM back to the snapshot
  between arms, so no arm inherits another's changes.

## An arm without skills other than the one under test

`remove_skill = true` removes only the skill under test. To compare against a plugin that also
lacks other skills, build a local-only commit of the skills repository with those skills
removed (regenerate its derived files, such as the trigger map, and edit the lines of the
remaining skills that name them), keep it under a ref such as `refs/abtest/<name>` in a clone,
and run it as the control `C` of a second run dir: its `skills_ref` is that commit, and every
`run` of it passes `--skills-repo <that clone>`. Its cost comes from another run dir; say so
beside it.
