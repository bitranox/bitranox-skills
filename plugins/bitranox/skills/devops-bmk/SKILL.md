---
name: devops-bmk
description: Use when installing, configuring or running bmk - the bitranox cross-OS build/test/release task runner - in a project (bootstrapping it with uv, deploying its Makefile via bmk install, running make test / push / bump / release / ship, fixing missing external tools with bmk ensure, reading its JSON-by-default vs --human output, layered config with --profile / --set, or defining custom staged pipelines). Works on Linux, macOS and Windows.
---

# devops-bmk

Install, configure and use **bmk** -- a cross-OS CLI task runner that orchestrates a project's
**build, test, clean, release** and custom staged commands from a single thin `Makefile`. It runs
a pure-Python stage runner (no shell/PowerShell scripts), so the same commands work natively on
Linux, macOS and Windows. Source and docs: https://github.com/bitranox/bmk

**Mental model:** you install bmk once with `uv` to bootstrap, drop a bmk-managed `Makefile` into
the project, and from then on drive everything through `make <target>`. The Makefile keeps bmk
itself installed (bmk alone, in uv's own tool dir, shared by every project) and delegates to it.
Your project's dependencies live in your project's own `.venv`, which bmk provisions separately.
Each command runs a **pipeline** of stages grouped by an order number: stages run sequentially and
fail-fast; stages sharing the same order run in parallel.

This file holds the must-hold rules; the full detail is in `references/` (the "Reference pages"
table near the end).
Use the Read tool to load referenced files identified as relevant for full details.

## When to use

- Setting up bmk in a new or existing project (`uvx bmk install`).
- Running the standard dev loop: `make test`, `make push`, `make bump-patch`, `make release`, `make ship`.
- A tool the pipeline needs is missing (shellcheck, shfmt, pwsh, ...) -> `bmk ensure`.
- Output is empty/terse and you want the full verbose run -> `--human` / `BMK_OUTPUT_FORMAT=text`.
- Customising the config (profiles, `--set` overrides) or adding a `custom` pipeline.

**Not for:** developing bmk's own source (that is the bmk repo's `CLAUDE.md`/`CONTRIBUTING.md`).

**Not a bmk project:** a repo that is only a Claude Code skill plus helper scripts run with
`uv run` (PEP 723 or plain) - no `src/` package, nothing built or published to PyPI, a `pyproject.toml` (if any)
holding tool configuration only. bmk's build, import-linter, pip-audit and release stages have
nothing to act on there, and adopting it adds a generated Makefile and a package skeleton the repo
does not need, so do not adopt bmk or raise its adoption as an open question. Gate the scripts with
`uv run --no-project --with pytest --with <deps> python -m pytest`, ruff, and pyright strict on
the declared Python floor. The test is the repo's shape, not its language: a skill shipped INSIDE a
package repo stays under that repo's bmk gate.

## 1. Install

uv is the only prerequisite. You never install bmk yourself: run `bmk install` once, ephemerally,
to drop the Makefile in - from then on the Makefile installs and updates bmk for you, in one env
shared by every project on the machine (see below).

```bash
# Install uv first if needed (https://astral.sh/uv)
curl -LsSf https://astral.sh/uv/install.sh | sh          # macOS/Linux
# Windows (PowerShell): powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

cd your-project
uvx bmk install            # writes the Makefile and .bmk-cooldown.mk; installs nothing permanently
make test                  # from here on, everything goes through make
```

You do not need `uv tool install bmk` yourself: once the Makefile is in place it keeps bmk
installed for you (see below). `uvx bmk install` is only the bootstrap that writes the Makefile
and its companion `.bmk-cooldown.mk`. **Commit both**: they are versioned as a pair (the Makefile's
first line carries the version), and `bmk install`, or a `make` that finds the Makefile outdated,
rewrites them together (a `make` only in JSON mode or when answered; `references/output-format.md`).

**bmk's env holds bmk alone, and is shared.** Every `make` first runs `uv tool upgrade bmk`, which
keeps bmk on its own in uv's default tool dir, one env for every repo on the machine. Do **not**
add `--with .` / `--with-editable ".[dev]"`, and do not redirect it per project with
`UV_TOOL_DIR`. A `ModuleNotFoundError` whose traceback runs through bmk's entry point and names a
module of bmk's own dependencies is bmk's env, not your code; the next `make` repairs it.

**Your dependencies live in the project's own `.venv`.** Before every env-touching command bmk
creates it if missing, runs `uv lock` and syncs it FROM THE LOCK (`uv sync --locked`), on the
newest Python your `Programming Language :: Python :: X.Y` classifiers declare. pytest, pyright
and pip-audit all run in it. The sync is exact: packages you installed by hand do not survive it.
`UV_PYTHON` does not choose the gate's interpreter when a classifier is declared; another declared
minor is gated with `make test-all`. Detail: `references/venv.md`.

## 2. Bootstrap the Makefile

```bash
uvx bmk install    # writes / updates a bmk-managed Makefile in the current directory
                   # (`uvx` so this works before bmk is on PATH; plain `bmk install` once it is)
make test          # from now on, drive everything through make
```

The Makefile keeps bmk installed and your project's `.venv` synced from `uv.lock` (which bmk keeps
in line with `pyproject.toml`), so once it is in place you rarely call `bmk` directly. On
**Windows** you still need a `make` implementation. On a non-admin box install it user-scope with
`winget install --id ezwinports.make -e --scope user` (run `make` from Git Bash so the Makefile's
`SHELL := /bin/bash` resolves); `choco install make` needs an elevated shell. bmk itself needs no
shell.

## 3. Everyday commands

Drive these with `make <target>` (or call `bmk <command>` directly). Arguments after the target are
forwarded (e.g. `make push fix login bug`). Most have short aliases.

| Target / command                        | What it does                                                                                                        |
|-----------------------------------------|---------------------------------------------------------------------------------------------------------------------|
| `make test` \| `t`                      | Full test pipeline: lint, format-check, type-check, security, tests + coverage                                      |
| `make test-human` \| `th`               | Same, forced human-readable (verbose) output                                                                        |
| `make test-all`                         | Run pytest + pyright on EVERY declared Python version, plus each free-threaded `X.Yt` cell                          |
| `make test-windows` `[FRESH=1]`         | Run the suite on the Windows host alone (`references/windows-and-executables.md`)                                   |
| `make testintegration` \| `ti`          | Integration tests only (`pytest -m integration`)                                                                    |
| `make codecov` \| `cov`                 | Upload the coverage report to Codecov                                                                               |
| `make bump-patch` / `-minor` / `-major` | Bump version in `pyproject.toml` and update the changelog (rules below)                                             |
| `make commit` \| `c` `[MESSAGE...]`     | Git commit with a timestamped message                                                                               |
| `make push` \| `p` `[MESSAGE...]`       | Run tests, commit, then push to the remote                                                                          |
| `make release` \| `r`                   | Tag `v` + the current version, push, make the entry (GitHub or a Gitea); needs a `test-all` pass                    |
| `make ship` \| `sh`                     | push -> test-all if needed -> release -> wait for a tag-triggered release workflow; `--ci` adds a dispatched CI run |
| `make build` \| `bld`                   | Build wheel + sdist                                                                                                 |
| `make build-exe` `[TARGET="..."]`       | Compile onefile executables with Nuitka (`references/windows-and-executables.md`)                                   |
| `make clean` \| `cl`                    | Remove build artifacts and caches                                                                                   |
| `make clean-all`                        | Remove build artifacts, caches AND every virtualenv (`.venv*`)                                                      |
| `make dependencies` \| `deps` `[-u]`    | Check (or `--update`) project dependencies                                                                          |
| `make ensure`                           | Install missing external tools for this OS (see section 5)                                                          |
| `make custom <name> [args...]`          | Run a user-defined pipeline (section 6)                                                                             |
| `make help`                             | List available targets                                                                                              |

**`release` does not bump; `push` always commits.** These rules must hold; their full text, the
recovery steps and the version and dependency-floor rules: `references/release-and-push.md`.

- **`release`** tags `v` + the version already in `pyproject.toml`, on HEAD, pushes the checked-out
  branch, then the tag. It refuses a dirty tree (tracked changes) and content no `make test-all`
  run passed on (a clean-tree pass records HEAD's tree hash). Never commit an unrelated edit to
  get past a dirty-tree refusal: set it aside, release, restore it. An edit that belongs in the
  release, bmk's churn included, is committed, gated with `make test` and pushed first. Release
  from a checkout ON the default branch; from a topic branch it pushes that branch to the remote.
- **`push`** runs `update_deps`, `build`, `test` and `clean`, THEN commits with `git add -A`: the
  commit takes the tree as the gate left it (untracked files, files your tests rewrote, another
  session's edits). Check in the same command: `test -z "$(git status --porcelain)" && make push`,
  and read `git show --name-only HEAD` afterwards. With nothing staged it makes an empty commit.
  In a repo whose tests rewrite tracked files, or a checkout another session edits, skip `push`:
  run `make test`, restore what the tests rewrote, commit with git, then `git push`.
- **`make test` mutates the tree:** it raises dependency floors, re-locks `uv.lock`, runs
  `ruff format` and `ruff --fix`, and may rewrite the Makefile and `.bmk-cooldown.mk`. That churn
  is the gate's output: commit it with your change. Read `git status --porcelain` after EVERY
  gate run, also one after the commit it gates. Files your tests rewrite are not churn: restore
  them (the `push` point above).
- **A message with punctuation goes in `MSG="..."`, never `ARGS=` or trailing words**, which bash
  re-parses (`$` eaten, a backtick executes, `(` or `;` breaks the recipe). Read
  `git log -1 --format=%s` back. `ARGS=` stays the channel for flags (`make ship ARGS=--ci`).
- **Gate the bumped tree, not the tree before the bump.** `make bump-*` then `make push` is gated;
  a `git push` after a bump is not, so run `make test` again on the bump commit. In a release, gate
  BEFORE the bump too, until the tree stays clean.
- **Before a bump**, check whether the current version was ever released
  (`git ls-remote --tags origin v<version>`, PyPI) and choose the step from EVERYTHING unreleased
  (`[Unreleased]`, `git log <last-tag>..HEAD`). A raised runtime floor needs a CHANGELOG line; bmk
  writes none.
- **A project that ships a Claude Code skill:** every push that changes `skills/` needs a
  `.claude-plugin/plugin.json` version the remote does not have yet, release or not.
- **`make ship`** is `make push`, then `make test-all` when the pushed content has no recorded
  pass, then `make release`, with no GitHub run in between (`ARGS=--ci` dispatches one).
- **Right after publishing a library**, wait until PyPI serves it (both the JSON API and the Simple
  index) before pushing a dependent. A publish failing `400 This filename was previously used`
  has burned that version for good: bump past it.

Run `bmk --help` or `bmk <command> --help` for the complete, current list (there are also `config`,
`config-deploy`, `config-generate-examples` (writes example TOML files with every option and its
default into `--destination`), `send-email`, `send-notification` (a plain-text notification
email), `run`, `info`, `logdemo`, ...). Most commands have more than one alias, and the table shows
one: `bump` is also `b` and `bmp`, `clean` also `cl` and `cln`, `push` also `p` and `psh`,
`codecov` also `coverage` and `cov`. From Python, `bmk.print_info()` prints the same metadata
block as `bmk info`.

## 4. Output format: JSON by default

`bmk test` / `bmk testintegration` default to **machine-readable JSON** and stay silent on success --
tool output is captured and shown **only when a stage fails**. To get the full verbose run:

- `make test-human` / any command with `--human`, **or**
- set `BMK_OUTPUT_FORMAT=text`.

Precedence: `--human` (forces text) > `BMK_OUTPUT_FORMAT` > default (`json`). If a run "does nothing
visible", that is JSON mode succeeding -- add `--human` to watch it work.

- A passing JSON-mode log looks truncated: the verdict is a LAST line
  `{"result":"pass","stages":N,"scripts":M}`. Prove a pass from it, do not re-run.
- A stage missing from a failed run did not pass: list every `(exit code: ` marker in the log.
  `update_deps` is the first stage of `make test` and `make push`, so when it fails no other stage
  ran, pytest included.
- An outdated Makefile prompts in text mode on a terminal and waits forever: run unattended gates
  in JSON mode, or in text mode with stdin that is not a terminal.

Details, the `[deps]` / `[deps_update]` blocks and the hung-gate checks:
`references/output-format.md`.

## 5. Missing external tools: `bmk ensure`

Some pipeline stages call external tools (git, pwsh, shellcheck, shfmt, bashate, PSScriptAnalyzer).
If a run complains one is missing:

```bash
make ensure                 # install everything missing for this OS
bmk ensure --dry-run        # just report what would be installed
bmk ensure --strict         # non-zero exit if anything is still missing
```

The `.sh` gate's exact shfmt, shellcheck and bashate flags and which `.sh` files it lints:
`references/shell-lint.md`.

## 6. Configuration and custom pipelines

**Layered config** is merged from defaults + files + env by `lib_layered_config`. Inspect and override:

```bash
make config                                   # show the merged config
bmk --profile production test                 # load a named profile
bmk --set email.from_address=me@example.com test   # one-off override (repeatable)
```

**Custom pipelines:** add, remove or replace stages under `[tool.bmk.pipelines.<prefix>]` in the
project's `pyproject.toml` (or `bmk_makescripts/stages.toml`). Run one with `bmk custom <name>` /
`make custom <name>`. This is the only override mechanism. `make release` runs the pipeline `rel`,
not `release`: a stage there above order 10 runs after the tag.

```toml
[tool.bmk.pipelines.test]          # an overlay on the built-in `make test` pipeline
add    = [{ name = "licence-check", order = 45, argv = ["reuse", "lint"] }]
remove = ["bandit"]                # stage names; `replace` takes { name, order, argv }

[tool.bmk.pipelines.deploy]        # a new pipeline: `make custom deploy`
add = [{ name = "upload", order = 10, argv = ["rsync", "-a", "dist/", "host.example:/var/www/"] }]
```

`argv` is a list, never a shell string; stages sharing an `order` run in parallel. An invalid
overlay is refused, not ignored (exit 78, naming the table and the problem).

`make test` skips `integration`-marked tests by default; which tests it selects (markers,
`exclude-markers`), parallel pytest and the Codecov upload: `references/pytest-and-markers.md`.

## Reference pages

For an error the table below does not name, start at `references/troubleshooting.md`, whose rows
name the page with the detail.

| Topic | Page |
|---|---|
| bmk's shared tool env (`uv tool upgrade`, the tool lock (`BMK_TOOL_LOCK`, `another bmk is using`), `.bmk-cooldown.mk`, old bmk after a release); the project `.venv` (which Python and patch, `UV_PYTHON`), `make test-all` cells (fixed ports colliding: `BMK_TEST_ALL_WORKERS`), free-threaded cells, `[venv]` failure headers, resyncing by hand, `UV_PROJECT_ENVIRONMENT`, `BMK_NO_VENV_SYNC`, `pip-audit` `ignore-vulns` and `No module named pip`, pyright hanging for hours (`[tool.pyright].exclude`), `clean-all` | `references/venv.md` |
| `make release` / `push` / `ship` / `bump`: dirty-tree and `test-all` refusals, a rejected branch push, releasing from a worktree, bmk's churn, `MSG=` quoting, gating the bump, CHANGELOG floor lines, dependency floors (`update_deps`, exact pins, cooldown pins, git-URL deps), release cascades and PyPI index lag, a burned version (`400 filename previously used`), canonical PEP 440 versions and the bump table, `plugin.json` for a project that ships a skill | `references/release-and-push.md` |
| `make test-windows` and the Windows stage of `make test` (`[windows]` keys, `BMK_SKIP_WINDOWS`, a project tested only on Windows, `FRESH=1`, a linked worktree failing there with `gitfile does not point to a valid repository`); Nuitka executables (`[tool.bmk.nuitka]`, targets, `include-package-data`, `make build-exe`, build a Windows exe or Linux binary, release uploads) | `references/windows-and-executables.md` |
| JSON vs text output: `[deps]` / `[deps_update]` failure blocks, proving a pass from the verdict line and `coverage.xml`, which stages ran in a failed run, the outdated-Makefile prompt and a gate that hangs | `references/output-format.md` |
| The `.sh` lint stage: `shfmt -i 4 -bn -ci`, `shellcheck`, `bashate` and `[tool.bashate]`, which `.sh` and `.ps1` files are linted, a red stage on a file you never edited | `references/shell-lint.md` |
| Which tests run where: `exclude-markers`, `local_only` vs `integration`, `[tool.ci].pytest-exclude-markers`, registering markers (pytest exit 4), an empty `testintegration` lane (exit 5); parallel pytest (pytest-xdist, `workers`, `BMK_TEST_WORKERS`, `xdist_group`), `fail_under`, the Codecov upload failing a green suite | `references/pytest-and-markers.md` |
| Proving a gate enforces: `ruff --fix` deleting a planted probe, `envcheck` (an `env=` losing the caller's environment, `WinError 10106`), an undeclared tool's stage running, pyright per OS in `[tool.ci].os` (`pythonPlatform`, `pyrightconfig.<platform>.json`), the CI notebook run locally | `references/gate-enforcement.md` |
| `make` prints nothing, tool not found, `make` or `bmk` not found, `gh` missing on Windows, wrong deps, refusals of `make release`, `[deps_update]` failures, codecov, test-all collisions, marker errors | `references/troubleshooting.md` |

## Further reading

More depth (WebFetch the URL, or read a local clone):

| Topic                            | URL                                                        |
|----------------------------------|------------------------------------------------------------|
| Overview + full command table    | https://github.com/bitranox/bmk/blob/master/README.md      |
| Every install method             | https://github.com/bitranox/bmk/blob/master/INSTALL.md     |
| Configuration reference          | https://github.com/bitranox/bmk/blob/master/CONFIG.md      |
| Development / architecture notes | https://github.com/bitranox/bmk/blob/master/DEVELOPMENT.md |
