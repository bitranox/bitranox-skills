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

## When to use

- Setting up bmk in a new or existing project (`uvx bmk install`).
- Running the standard dev loop: `make test`, `make push`, `make bump-patch`, `make release`, `make ship`.
- A tool the pipeline needs is missing (shellcheck, shfmt, pwsh, ...) -> `bmk ensure`.
- Output is empty/terse and you want the full verbose run -> `--human` / `BMK_OUTPUT_FORMAT=text`.
- Customising the config (profiles, `--set` overrides) or adding a `custom` pipeline.

**Not for:** developing bmk's own source (that is the bmk repo's `CLAUDE.md`/`CONTRIBUTING.md`). This
skill is about *using* bmk as a task runner in any project.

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
rewrites them together (a `make` only in JSON mode or when answered; section 4).

### bmk's env holds bmk alone, and is shared

Once a project has the Makefile (section 2), every `make` first runs

```bash
uv tool upgrade bmk        # falls back to `uv tool install --reinstall --force` if damaged
```

which keeps **bmk on its own** in uv's default tool dir and runs it from there
(`$(uv tool dir --bin)/bmk`). Note what is *not* in that command: your project. The env holds
bmk's toolchain and nothing of yours, which is exactly why one env can serve every repo on the
machine - there is nothing project-specific in it to collide.

Do **not** add `--with .` / `--with-editable ".[dev]"`, and do not redirect it per project with
`UV_TOOL_DIR`. Resolving bmk *together with* a project is what caused, in order: one of your
dependencies capping one of bmk's and silently pinning bmk to an ancient release; a yanked
transitive making bmk itself uninstallable; and the tests running in that co-resolved env while
pyright and pip-audit inspected your real `.venv`, so the suite and the audit described different
environments.

- It runs on **every** `make`, deliberately, so a new bmk release is picked up with nothing to
  remember and no version marker to go stale. Do not gate it behind a stamp file: make would skip
  it and the env would silently pin itself to whatever bmk it first saw.
- It **upgrades**; it does not reinstall on the common path. `uv tool upgrade` revalidates the
  index on every run and is a near no-op when bmk is already current. A
  `--reinstall --force` on every `make` would tear the shared env down, deleting the site-packages
  out from under a bmk still *running* in another repo.
  `--refresh` is not needed and uv rejects it (exit 2); offline it simply answers
  "Nothing to upgrade".
- **The rebuild waits for the bmk processes using that env.** Every bmk holds a shared lock on
  the tools root for its lifetime; the upgrade takes the same lock exclusively. Readers do not
  exclude each other, so two repos still gate at the same time - only a *mutation* waits. The
  wait is bounded: an upgrade that cannot get the lock is skipped (the first `make` after the
  running bmk processes exit takes it), while a repair that cannot get it fails rather than
  continuing on a damaged env. Set `BMK_TOOL_LOCK=0` to disable it. **You do not need a
  caller-side lock** (a `flock` around `make`, a coordinator mutex) to stop two repos colliding
  here - and a caller-side one is worse, because it serialises whole gates where bmk serialises
  only the provisioning.
- Two writers stay out of reach by construction: a repo whose Makefile predates this is unguarded
  until a `make` regenerates it (section 4: a text-mode `make` without a terminal never does),
  and a hand-run `uv tool install bmk` always is. So when a
  command fails and the env turns out to have been replaced mid-run, bmk says so on stderr rather
  than leaving an ImportError inside its own dependencies to look like a flake.
- **A `ModuleNotFoundError` whose traceback runs through bmk's own entry point and names a module
  inside bmk's dependencies is bmk's env, not your code.** Before every target the Makefile runs
  `bmk_selfcheck`, which compares each installed package's file list against the disk and
  reinstalls on a missing file, so the next `make` repairs it. Meanwhile check your change with the
  project venv's own tools (`.venv/bin/python -m pytest`, `-m pyright`), then re-run `make` once.
- **`[bmk] another bmk is using the shared tool environment; waited 10s ... and gave up. Nothing
  was changed.`** speaks only for the bmk upgrade, which is skipped; the target you ran continues
  and its result is its own. Do not re-run a `release` or bump past a version on that line: check
  the outcome where it lands (`git ls-remote --tags origin v<version>`, `gh release view
  v<version>`, the release workflow, PyPI).
- **A repo still running the old bmk after a release is usually that skip, not uv's cache.**
  Every running bmk holds the shared lock for its whole run, a hung one included (one waiting on
  the Makefile prompt, section 4), so every `make` elsewhere skips the upgrade until those
  processes exit, and re-running alone does not help. Grep the `make` output for
  `another bmk is using the shared tool environment`, then look for live bmk processes (a working
  directory in another repo, an age far beyond a gate's runtime): let them finish, or answer or
  kill a hung one, and the next `make` upgrades. Do not reach for uv cache flags: `uv tool upgrade`
  already revalidates the index on every run, so a `--no-cache` upgrade that works right after
  those processes exited gets credit it did not earn, and a hand-run upgrade takes no bmk lock.
- Right after a release there is a brief window where uv's index still reports only the previous
  version; the next `make` picks the new one up.
- **bmk's env resolves under bmk's own supply-chain cooldown**, read from `.bmk-cooldown.mk` beside
  the Makefile. The file holds uv flags - bmk's cooldown window plus `false`
  exemptions for bmk and its own libraries - so a dependency release does not reach the env that
  runs every repo's ruff, pyright and pip-audit a minute after its upload. Do not hand-edit it;
  `bmk install` rewrites it. When the window cannot be met (a fresh install whose bmk floor is
  younger than the window), the `make` installs without it and says so on stderr, and the next
  `make` has the window again. A repo without the file installs bmk with no cooldown.

### The project venv `.venv`

This is where **your** dependencies live. Before any command that touches the Python environment
(`test`, `push`, `deps`, `build`, ...), bmk creates the project's own `.venv` if it is missing,
locks the project (`uv lock`) and syncs the venv from that lock (`uv sync --locked`), so it holds
exactly what `uv.lock` pins and CI installs. pytest, pyright and pip-audit all resolve **that**
venv, never bmk's own and never whatever venv happens to be active in your shell -- so the
environment you test in, type-check in and audit are one and the same, and no project can quietly
install its dependencies into an environment it does not own.

**One bmk provisions a venv at a time.** The sync is serialised by an exclusive lock scoped to
that one venv path, so a subagent's `make test` beside yours - or `test-all` beside `test` - cannot
reinstall packages under a running gate. Unguarded, the loser would not crash: provisioning
degrades rather than raising, so it would silently test a different environment. `BMK_VENV_LOCK_TIMEOUT`
(default 600s) bounds the wait and `BMK_VENV_LOCK_DIR` says where the lock files live (outside every
repository). Because the scope is one venv path, `test-all` still provisions its versions in
parallel.

**Which Python it is built on: the newest your classifiers declare, on the patch uv builds it on.**

```toml
[project]
requires-python = ">=3.10"                     # a FLOOR - says nothing about the newest
classifiers = [
  "Programming Language :: Python :: 3",       # ignored: no minor
  "Programming Language :: Python :: 3.10",
  "Programming Language :: Python :: 3.14",    # <- .venv is built on 3.14 (latest patch under uv's default python-preference)
]
```

The classifiers are where a project states the versions it supports, and your CI workflow already
builds its test matrix from the same entries - so your venv and your CI matrix cannot drift apart
about what "newest supported" means. `requires-python` cannot serve: `>=3.10` never names the top.

Before those commands bmk runs `uv python install <X.Y>` and `uv python upgrade <X.Y>`. Both
matter: `install` fetches a version you just added to the classifiers, and `upgrade` is what moves
an already-installed minor onto a newer patch (`install` alone keeps the version it has). Current
and offline, this costs about 0.1s.

**A new patch costs you nothing.** uv builds a venv against the minor alias, so
`uv python upgrade` moves your existing venv onto the new patch by itself; bmk checks the
interpreter, sees it is current, and does nothing. (`pyvenv.cfg` still names the old patch after
that - it is written once at creation. bmk asks the interpreter, not that text, so it does not
rebuild a venv uv has already migrated.)

A **minor** change is the one that cannot be done in place: move `3.14` to `3.15` in your
classifiers and the venv is **rebuilt**. The path never changes, so nothing pointing at it breaks.
If uv cannot say what it would provide, your venv is left alone; bmk never rebuilds on a guess.
Which interpreter counts is uv's choice, so "latest patch" holds only under uv's default
`python-preference`: bmk rebuilds only when the venv differs from what `uv venv --python X.Y`
would use, which `uv python find --system --show-version X.Y` reports. Under
`UV_PYTHON_PREFERENCE=system` the venv stays on the distro Python instead of rebuilding every run.
Declare no `:: Python :: X.Y` classifier and bmk picks no version at all - uv's default stands.

**With a Python minor declared, `UV_PYTHON` does not choose the interpreter a gate runs on.** bmk
never reads the variable: every env-touching `make` hands uv the highest declared minor as an
explicit `--python`, which outranks it, and rebuilds a `.venv` standing on another minor. So
`UV_PYTHON=3.14 make test` in a project declaring 3.14 and 3.15 gates on 3.15, and a `.venv` you
created on 3.14 is back on 3.15 after the run. With no `:: Python :: X.Y` classifier bmk passes no
version when it creates a missing `.venv`, so there the variable decides, as part of uv's default;
an existing `.venv` keeps its interpreter. To gate on another declared minor, run `make test-all`
(its `.venv-<minor>` cell) or let CI do it. In a report of a local gate, name the interpreter it
ran on, read after the run: `.venv/bin/python -V` (a `test-all` cell:
`.venv-<minor>/bin/python -V`; on Windows `Scripts\python.exe` in place of `bin/python`).

The same classifiers drive `make test-all`: it provisions one `.venv-<minor>` per declared version
and runs pytest + pyright in each, in parallel by default, so you can reproduce CI's Python-version
matrix locally before you push. Each cell's pyright makes the same per-OS runs as `make test`'s
pyright stage (section "Proving a gate"), so a type error on any OS in `[tool.ci].os` fails the cell
for that Python version; pytest runs on the host OS only. A project whose suite binds fixed ports or
shares a test database sets `[tool.scripts.test-all] workers = 1` in its `pyproject.toml` (or
`BMK_TEST_ALL_WORKERS=1` for one run) to run the version cells serially instead. The symptom does
not name the cause: dozens of failures and errors per cell (loopback timeouts, database store
tests) that read like real defects, while the same cells run one at a time pass. So when
`test-all` fails like that, re-run it with `BMK_TEST_ALL_WORKERS=1` before diagnosing anything. Any
fixed host-global name collides the same way (a systemd `--user` unit name a test starts, a socket
path); where the name need not be fixed, suffix it with the process id (`os.getpid()`) so the cells
can stay parallel, and keep `workers = 1` for resources that cannot be renamed. Inside a cell,
pytest runs across processes when that cell's pytest loads pytest-xdist; pytest-cov is not needed,
since a cell measures no coverage and checks no floor, and a cell without xdist runs serially
without a hint. `[tool.scripts.test] workers = "auto"` (the default) is divided between the cells
running at once (CPU count // cells, at least 1); an explicit count goes to EVERY cell unchanged, so
six cells with `workers = 8` start 48 workers. Plain `make test`
stays on the newest version only; with no `:: Python :: X.Y` classifier, `test-all` tests the
default interpreter once and prints a WARNING naming the version it used.

Free-threaded cells come from `[tool.ci] free-threaded`, the same key CI's `X.Yt` jobs come from:
each `"X.Y"` it lists adds a second `test-all` cell (pytest + pyright, like every cell) on that
version's free-threaded build (`3.15t`, venv `.venv-3.15t`), next after the regular cell in the cell
order. `make test` is unaffected. An entry CI would refuse is refused before anything installs
(exit 2): a value that is not an array, an entry that is not an `"X.Y"` string (so `"3.15t"` is
refused), and a version no `Programming Language :: Python :: X.Y` classifier declares. A missing
`Programming Language :: Python :: Free Threading :: <level>` classifier only prints a WARNING; the
run goes on.

```toml
[project]
classifiers = [
  "Programming Language :: Python :: 3.15",
  "Programming Language :: Python :: Free Threading :: 2 - Beta",
]

[tool.ci]
free-threaded = ["3.15"]
```

The venv is synced FROM THE LOCK, not from `pyproject.toml`: `uv lock` brings `uv.lock` in line
with the manifest, then `uv sync --locked` makes the venv exactly what the lock pins. Installing
from the manifest instead (`uv pip install --upgrade`) keeps any installed release that still
satisfies it, even one newer than your `[tool.uv]` cooldown admits, so the gates would check a
different tree from the one the lock pins and CI installs. The sync is exact: it removes every
package the lock does not pin for the extras bmk requests. A venv left to drift makes the gates
lie -- pip-audit reports CVEs for packages the project does not actually resolve, while the real
resolution stays hidden. The trade-off: **packages you installed into the venv by hand do not
survive a sync.**

Only when no lock can be made (a `[venv] uv lock failed` line, below) does bmk fall back to
installing from `pyproject.toml`, with `--exact --upgrade`. Moving the lock onto newer releases is
not provisioning's job: provisioning's `uv lock` only brings an existing lock in line with the
manifest, and `make test`'s first stage, `update_deps` (it runs the `deps_update` pipeline), runs
`uv lock --upgrade` and then re-syncs the venv from the new lock.

| Env var                  | Effect                                                                                                    |
|--------------------------|-----------------------------------------------------------------------------------------------------------|
| `UV_PROJECT_ENVIRONMENT` | Venv path (absolute, or relative to the project). Default `.venv`.                                        |
| `BMK_NO_VENV_SYNC=1`     | Skip provisioning and the `deps_update` re-sync (it still upgrades `uv.lock`); use the environment as-is. |

Set `UV_PROJECT_ENVIRONMENT` when one checkout is used from more than one OS (a share mounted on
both Linux and Windows): a single venv cannot serve both, so give each its own (e.g. `.venv-win`).
If provisioning fails, the command still runs: the gates use the venv as the failed step left it, or
bmk's own interpreter when no real venv (no `pyvenv.cfg`) is left at that path. `make test` and
`make push` are the exception whenever a venv is still there to sync: the first stage of each,
`update_deps`, runs the `deps_update` pipeline, which re-syncs from
the lock its `uv lock --upgrade` produced and fails the run if that sync fails. When this run's
provisioning already failed and the upgrade left `uv.lock` byte-for-byte unchanged, it does not
retry; it fails with one line, `<project>: venv provisioning already failed above; uv.lock unchanged
by the update, not retrying`, and the report to read is the `[venv]` one printed before the
pipeline. A failed provisioning that left no venv passes that stage, and the gates fall back to
bmk's own interpreter.

**A gate reporting versions that disagree with `pyproject.toml`** (pip-audit flagging a version the
manifest excludes, or the project's own package at an old version) is not cured by deleting
`.venv`: the next env-touching `make` re-syncs it, and deleting it only forces a full re-resolve.
When the mismatch survives a re-run, check `BMK_NO_VENV_SYNC`, then read the stderr of a run that
showed it (send stderr to a file for an unattended run). Every failed provisioning step prints a
`[venv]` header, in every output mode: in JSON mode a colon and all of uv's own stderr follow it,
indented (the header stands alone when uv printed nothing); in text mode the header comes alone,
after uv's live output.

| Header                                                                                                         | Means                                                                 |
|----------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| `[venv] uv venv failed for <venv> (exit <rc>; venv afterwards: <state>)`                                       | The venv could not be created; nothing was synced.                    |
| `[venv] uv lock failed in <project> (exit <rc>); provisioning <venv> from pyproject.toml instead`              | No lock could be made, so bmk falls back to the manifest install.     |
| `[venv] uv pip install (fallback from pyproject.toml) failed for <venv> (exit <rc>; venv afterwards: <state>)` | That fallback failed too.                                             |
| `[venv] uv sync from uv.lock failed for <venv> (exit <rc>; venv afterwards: <state>)`                          | The lock was made but the venv could not be synced; no fallback runs. |

A `[venv] uv lock failed` line WITHOUT `(exit <rc>)` means uv never ran: another bmk held the
project's lock, and an earlier stderr line says so (`[venv] another bmk is still locking ...`).
`<state>` says what the gates ran in: `venv` is the unsynced venv (the stale versions you see),
while `directory without pyvenv.cfg`, `empty directory` or `absent` means bmk's own interpreter, so
pip-audit audited bmk's packages rather than the project's.
Do not re-run just to see the error: a sync failure can be intermittent, and a re-run that passes
leaves nothing to read. Only when no failed run's stderr was kept, run again with stderr going to a
file; for a `[venv]` failure a text-mode re-run adds nothing, since JSON mode already prints uv's
stderr under the header.

To resync by hand, do what bmk does: `uv lock`, then
`UV_PROJECT_ENVIRONMENT=.venv uv sync --locked --python <X.Y> --no-default-groups --extra dev`.
`<X.Y>` is your highest `:: Python :: X.Y` classifier. With none, bmk asks for what the venv's own
interpreter (`.venv/bin/python`, on Windows `.venv\Scripts\python.exe`) reports: `pypy@X.Y` for
PyPy (its `--version` output names PyPy; `X.Y` is the Python version on the first line, not PyPy's
own: `pypy@3.11`), `X.Yt` for a free-threaded build (`3.13t`, where
`.venv/bin/python -c "import sysconfig; print(sysconfig.get_config_var('Py_GIL_DISABLED'))"`
prints `1`), otherwise the bare minor (`.venv/bin/python --version` printing `Python 3.10.19`
means `--python 3.10`). Use these and nothing else: a bare minor for a PyPy or free-threaded venv
lets a recreate fall back to uv's default CPython. bmk passes the interpreter's path only when that
interpreter cannot report its version (then uv could not build from it either); never type the path
by hand, on any version, because on CPython 3.10 and older it leaves an empty venv when uv
recreates it. Pass
`--extra dev` only if the project declares a `dev` extra, since uv refuses an undeclared one
(exit 2), and `--no-default-groups` keeps `[dependency-groups]` out, as bmk does. For a
`test-all` cell use its `.venv-<minor>` and that minor, and for another venv path the one
`UV_PROJECT_ENVIRONMENT` names. The sync uninstalls whatever no extra on that command line pulls
in. The manifest install, `uv pip install --python .venv/bin/python --exact --upgrade -e ".[dev]"`
(`-e .` for a project without a `dev` extra), is the right resync ONLY after a `[venv] uv lock
failed` line, never after a sync failure: it keeps releases newer than the lock pins, which is the
drift the lock-first sync exists to prevent.

**Before keeping a `[tool.pip-audit] ignore-vulns` entry, check that it still fires.** bmk's
`pip_audit` stage audits this venv, the locked tree, and passes each listed id as
`--ignore-vuln=<id>`; pip-audit then drops every finding whose id OR any of its aliases matches.
An id that matches nothing any more (the package moved past the fix, or left the tree) silences
nothing today and hides the next real finding under that id or alias. After a `make test` has
synced the venv, audit it with bmk's own pip-audit and NO ignores, writing the report outside the
repo (`push` commits every untracked file):

```bash
PIPAPI_PYTHON_LOCATION="$PWD/.venv/bin/python" "$(uv tool dir)/bmk/bin/pip-audit" \
  --skip-editable -f json -o /tmp/audit.json
```

(on Windows `.venv\Scripts\python.exe` and `bmk\Scripts\pip-audit.exe`). Keep an entry only if it
equals the `id` or one of the `aliases` of some `dependencies[].vulns[]` item in that report;
delete the rest.

`clean` does not delete the venv (that would throw away what bmk just built and force a full
re-resolve); `make clean-all` removes every `.venv*` alongside the build artifacts when you do
want them gone. bmk also keeps venvs out of git: it adds a single `.venv*` glob to `.gitignore`
when nothing already ignores them (one line covers `.venv` and every `.venv-<minor>` the matrix
creates), and if git is *tracking* a venv it drops it from the index (`git rm --cached`) while
leaving the files on disk, announcing that it did. A tracked venv would otherwise show thousands
of modified files after every sync.

**After `make clean-all`, rebuild the venv before a fan-out.** The project has no `.venv` until
the next env-touching `make` recreates it. Before dispatching subagents that run the tests or call
the venv's tools, run `make test` once in the main session: a direct call such as
`.venv/bin/python -m pytest` fails outright on the missing venv, and parallel `make` calls do not
race but queue on the venv lock above while the first one rebuilds from scratch.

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
| `make test-windows` `[FRESH=1]`         | Run the suite on the Windows host alone (see "Windows tests" below)                                                 |
| `make testintegration` \| `ti`          | Integration tests only (`pytest -m integration`)                                                                    |
| `make codecov` \| `cov`                 | Upload the coverage report to Codecov                                                                               |
| `make bump-patch` / `-minor` / `-major` | Bump version in `pyproject.toml` and update the changelog (rules below)                                             |
| `make commit` \| `c` `[MESSAGE...]`     | Git commit with a timestamped message                                                                               |
| `make push` \| `p` `[MESSAGE...]`       | Run tests, commit, then push to the remote                                                                          |
| `make release` \| `r`                   | Tag `v` + the current version, push, create the GitHub release via `gh`; needs a `test-all` pass                    |
| `make ship` \| `sh`                     | push -> test-all if needed -> release -> wait for a tag-triggered release workflow; `--ci` adds a dispatched CI run |
| `make build` \| `bld`                   | Build wheel + sdist                                                                                                 |
| `make build-exe` `[TARGET="..."]`       | Compile onefile executables with Nuitka (see "Executables" below)                                                   |
| `make clean` \| `cl`                    | Remove build artifacts and caches                                                                                   |
| `make clean-all`                        | Remove build artifacts, caches AND every virtualenv (`.venv*`)                                                      |
| `make dependencies` \| `deps` `[-u]`    | Check (or `--update`) project dependencies                                                                          |
| `make ensure`                           | Install missing external tools for this OS (see section 5)                                                          |
| `make custom <name> [args...]`          | Run a user-defined pipeline (section 6)                                                                             |
| `make help`                             | List available targets                                                                                              |

**`release` does not bump; `push` always commits.**

- **`make ship` is `make push`, then `make test-all` when needed, then `make release`, with no
  GitHub run in between.** The push's gate (`make test`, the Windows stage included when
  `[tool.ci].os` lists Windows) and `test-all` (every declared Python) are the release gate; ship
  runs `test-all` only when the pushed content has no recorded pass (next point), and a failing
  `test-all` stops it before the tag, with the push already done: fix the defect, then run
  `make ship` again (its push gates and commits the fix). After the tag
  it waits for the `Release` workflow only when that workflow starts on the release tag (the public
  template's PyPI publish). A release workflow that runs only on `workflow_dispatch` (the private
  template's) is neither started nor waited for. ship then prints
  `No Release workflow starts on the release tag; nothing to wait for.` and ends; start that
  workflow yourself with `gh workflow run` when you want its build. `make ship ARGS=--ci`
  dispatches the `CI` workflow on the pushed branch after the push and before the tag, waits for
  that run on the pushed commit, and tags only when it passes; it needs `gh` and refuses before
  pushing anything without it. `--ci-workflow` and `--release-workflow` name other workflows.
- `release` tags `v` + the version already in `pyproject.toml`, on HEAD, and refuses a dirty tree;
  it pushes the CHECKED-OUT branch (`[release] Pushing branch <branch> to <remote>`), then the
  tag, so a local release commit needs no separate push.
- **`release` refuses content no `make test-all` run passed on**, before it pushes or tags:
  ``[release] no `make test-all` pass is recorded for this commit's content (tree <hash>)``.
  `make test` checks only the newest declared Python, so a call that exists only on newer Pythons
  passes it. A passing `test-all` on a clean work tree (`git status --porcelain` empty) records
  HEAD's TREE hash in the repository's common git dir, so the empty commit `make push` adds on a
  committed tree keeps the pass, and a pass from a linked worktree counts in the main checkout.
  A pass on a dirty tree is not recorded, and an untracked file counts as dirty unless
  `.gitignore` covers it (a new test that is not committed yet takes part in the run but is not in
  the commit). Neither is a run whose tree changed while it ran (`git status` no longer empty,
  or a commit with other content: a `uv.lock` rewritten while the version venvs were provisioned).
  `test-all` then says `passed, but not recorded for a release` on stderr with the reason, still
  exits 0, and `release` (and so `ship`, after its push) refuses that content. Commit or remove
  what made it dirty, run `make test-all` on the commit, then `make release`. The record is
  `<git common dir>/bmk/test-all-passes`, one tree hash per line (the newest 64); deleting it only
  forces `test-all` to run again.
- **When that branch push is rejected, nothing was tagged.** If someone pushed to the branch after
  your last push, `release` prints `[release] Pushing branch <branch> to <remote>`, git's
  `! [rejected] ... (fetch first)` (or `(non-fast-forward)` once you have fetched), then a
  `CalledProcessError` traceback, and exits 1 (`make` reports 2). The tag is created only after
  that push, so no tag exists locally or on the remote. Do not pull and re-run straight away:
  that tags the new tip, a commit no gate ever ran on. Decide which commit ships:
  - **The commit you tested** (it is on the remote, now behind the new tip): tag it by hand the
    way `release` does. The failed run already passed `release`'s own checks on it (version
    shape, the skill-version refusal, the clean tree and the recorded `test-all` pass all run
    before the push):
    `git tag -a v<version> -m "Release v<version>" <sha>`, `git push origin v<version>` (the tag
    push is what starts the release workflow), then
    `gh release create v<version> -t v<version> -n "Release v<version>" --verify-tag`.
  - **The new tip, with the other session's work in it:** `git merge --ff-only origin/<branch>`,
    run `make test` and `make test-all` on that commit, then `make release` again.

  If your release commit was never pushed (your branch and the remote have diverged), no gate has
  run on the merged result: integrate, run `make push` (its gate covers the merge), then release.
- **Release from a checkout on the default branch.** Run on a topic branch (a worktree is the usual
  case), `release` creates or updates THAT branch on the remote, a public one included, where it
  reads as real work; nothing in the output flags it. Fast-forwarding the default branch first does
  not prevent it. Afterwards run `git ls-remote --heads origin <branch>`; if the branch is there at
  the same commit as `origin/<default>`, delete it with `git push origin --delete <branch>`.
- **When someone else's uncommitted edit blocks `release`, release from a clean worktree ON the
  branch**: `git worktree add -f <path> <default-branch>` (`-f` allows a branch checked out in
  another worktree), `make release` there, then remove the worktree. `release` pushes the branch
  by name, so a DETACHED worktree is refused before anything is tagged
  (`[release] HEAD is detached`). `release` never rewrites the Makefile (every other target updates
  it to the running bmk), so a bmk version published since the last `make` does not dirty the tree
  in the middle of a release.
- **Before a bump, check whether the current version was ever released**: `git ls-remote --tags
  origin v<version>` (the remote, since `git tag --list` misses a tag pushed from another clone)
  and `https://pypi.org/pypi/<pkg>/<version>/json` (a 404 means PyPI does not have it). A version
  with neither is unreleased, even when the CHANGELOG already carries a dated heading for it from
  the bump that set it. If nothing committed since needs a larger step than that version took,
  release it directly: `bump` first moves past it and that version is never published. If it
  does (a feature on top of a version that was a patch step), bump past it anyway. `bump` checks
  no tag and leaves that older heading as it is (it only renames `[Unreleased]`), so add a line
  under the old heading yourself saying the version was never tagged or published and that its
  changes first ship in the new one; otherwise a reader looks for it on PyPI.
- **Choose the bump step from everything unreleased, not from the change you just made.** Read
  the CHANGELOG `[Unreleased]` section and `git log --oneline <last-tag>..HEAD` first (the last
  tag: `git describe --tags --abbrev=0`):
  earlier commits ride along in the release, and a renamed or removed command, option or API
  among them needs a minor or major step even when your own change is a docs-only patch. In a
  multi-repo batch, read each repo's log; one premise for the whole batch ("every repo only
  carries skill text") is a guess about each repo until its log says so.
- `release` counts only TRACKED changes as dirty (`git diff`, `git diff --cached`); an untracked
  file does not stop it. On `[release] Working tree not clean. Commit or stash changes first.`, do
  not commit an edit that is not part of this release to get past it: the tag lands on HEAD, so it
  would land on a commit no gate ever ran on. Copy the edit aside (or
  `git stash push -m <name>`, then pop the `stash@{N}` that `git stash list` shows under that
  name, never a bare `pop`: the stash list is shared by every worktree), run `release`, then
  restore it. An edit that belongs in the
  release, bmk's own Makefile or floor churn from a `make test` included, is committed (with git
  and those paths, since `push` would sweep in untracked files too), gated with `make test` and
  pushed first: `release` runs no tests itself and never checks CI; it only requires a recorded
  `make test-all` pass for HEAD's content.
- **`make test` mutates the tree, and bmk's own churn ships with your change.** Its first stages
  raise dependency floors in `pyproject.toml` and re-lock (`update_deps`, order 10; an exact pin
  excepted, below) and rewrite sources with `ruff format` and `ruff --fix` (orders 20 and 30), and
  a `make` may rewrite an outdated Makefile and `.bmk-cooldown.mk` (section 4). `make push` does
  all of this through its nested `test`; `make bump-*` raises no floor and reformats nothing. A
  modified Makefile, raised floors, a changed `uv.lock` and ruff's rewrites are the gate's own
  output, not someone else's edit: commit them with your change, a docs-only change included, and
  name a floor bump in the commit message. Never carve them out as "not part of this change" or
  `git checkout` them away: the next `make` writes them again and leaves them for the next commit.
  `ruff format` runs over the whole tree and also reformats the fenced Python code blocks in
  Markdown files, so docs and plans change too. A gate run AFTER the commit it gates
  (`make test && git push`, or a gate jig with a `--then "git push"` action) pushes that commit
  WITHOUT the rewrites the gate just made: read `git status --porcelain` after every gate run and
  commit what bmk changed, before the push or after it. With your change already committed, a
  separate chore commit for the churn is as good as amending it in; after the push it is the
  only form, since amending a pushed commit needs a force-push.
  Files your TEST SUITE rewrites are different: restore those (the `push` point below).
- **When your push is rejected because someone else pushed bmk's churn first, regenerate yours;
  do not merge it.** Both sides wrote the Makefile, the `pyproject.toml` floors and `uv.lock`
  from a gate run, so a rebase conflicts in exactly those files and a hand merge of two lock
  files is guesswork. Put those three files (and `.bmk-cooldown.mk`, when your commit changed it)
  back to the state your commit started from
  (`git checkout <base> -- Makefile pyproject.toml uv.lock`, where `<base>` is
  `git merge-base HEAD origin/<branch>`, then `git commit --amend`), fetch and rebase onto
  `origin/<branch>`, run `make test`, and amend what it regenerates into your commit. A
  `pyproject.toml` edit of your own (a new dependency, a config key) is not churn: re-apply it
  before the `make test`.
- `push` commits AFTER its gate: `update_deps` (order 10), `build` and `test` (20), `clean` (30),
  then `commit` (40), which stages with `git add -A`. So the commit takes the tree as the gate LEFT
  it: every untracked, non-ignored file, a tracked fixture or snapshot a test rewrote, and another
  session's edits made while the gate ran. Staging beforehand cannot scope it, and a clean
  `git status` covers only the moment it was read, so check in the SAME command
  (`test -z "$(git status --porcelain)" && make push ...`) and read `git show --name-only HEAD`
  afterwards. In a repo whose tests rewrite tracked files, or a checkout another session edits,
  skip `push`: run `make test`, read the diff of each file the tests rewrote and
  `git checkout -- <file>` it (or make the test write to `tmp_path`), then commit the intended
  paths and bmk's own churn with git and `git push`. Restore after EVERY gate there, not only
  around a push, and write that restore step into every brief and ship script that gates such a
  repo before a commit. A test-time secrets or privacy scan must walk
  `git ls-files -co --exclude-standard`, not only the tracked files, because `git add -A` commits
  the untracked ones too.
- With nothing staged, `push` makes an empty commit, so a `push` after the release commit is
  already pushed leaves `release` tagging that empty commit. That is expected, not a broken
  release.
- **For a quick signal mid-task, skip the gate and its churn:** run the project venv's own tools
  (`.venv/bin/python -m ruff check`, `-m ruff format --check`, `-m pyright`, `-m pytest -q`, as far
  as the `dev` extra installs them). `make test` stays the gate before a push: it runs bmk's own
  toolchain, raises the floors and checks the coverage floor.
- **On an already-committed tree, the `push` commit's subject is the only record of what the push
  carried.** That empty commit is titled `<timestamp> - <message>`, where the message is the
  trailing words (`make push fix login bug`), else `MSG="..."` (the safe channel for punctuation,
  exported as `BMK_COMMIT_MESSAGE`), else a prompt on a terminal, else the literal `chores`. Pass a
  message that names what the push carries, or skip `push`: run `make test`, commit what bmk
  changed (Makefile, dependency floors, formatting), then a plain `git push` only if it passed, so
  the history keeps only the commits that carry work.
- **A message with punctuation goes in `MSG="..."`, never `ARGS=` or trailing words.** `ARGS=`
  and trailing words are pasted into the recipe text and parsed by bash; `MSG=` is exported to bmk
  through the environment and never touches a command line. How far `ARGS` breaks depends on the
  recipe, and the remedy is the same either way:
  - Quoted recipe (`$(BMK) push "$(ARGS)"`, the current `push` and `commit`): `(` and `;`
    survive, but make eats a `$` (`$HOME` becomes `OME`), a backtick executes, a nested `"`
    vanishes, quotes nested as `ARGS="'...'"` land literally in the subject, and a newline is
    refused.
  - Unquoted recipe (`$(BMK) ship $(ARGS)`, and any older Makefile; check with
    `grep -A1 '^push:' Makefile`): bash re-parses the words bare, so `(` is a syntax error with
    nothing committed, and `;` runs the rest as a command while `push` still commits and pushes
    the truncated subject.

  Pass anything beyond plain words, hyphens and commas (a conventional-commit subject included)
  as `MSG="..."`, with no `ARGS=` and no trailing words beside it (those win over `MSG`), and read
  `git log -1 --format=%s` back. A Makefile that lacks the `MSG` block
  (`grep -n BMK_COMMIT_MESSAGE Makefile` finds nothing) ignores `MSG` and commits a default
  subject: refresh it first with `uvx bmk install` (section 2).
- **Gate the bumped tree, not the tree before the bump.** A bump is a code change, and a test that
  pins the version (a skill's `uvx --from 'pkg>=X'` floors equal to `[project].version`, an
  `__init__conf__` constant, a CHANGELOG heading for the current version) passes before it and
  fails in every CI cell after it. `make push` runs its tests after the bump, so `make bump-*`
  then `make push` is gated; a `git push` after the bump is not. In a script or by hand, run
  `make test` again on the bump commit and refuse to push when it fails or leaves the tree dirty
  (commit what it changed, then gate again). `make bump-*` renames the CHANGELOG's `[Unreleased]`
  heading to `## [X.Y.Z] - YYYY-MM-DD` (Keep a Changelog, no time of day) and syncs `__init__conf__.py` and `plugin.json`, so of these pins only the SKILL.md
  floors can fail (the other pins fail after a hand or script bump): nothing in bmk edits a
  SKILL.md, so raise its `uvx` floors yourself, in the same release commit.
  In a release, and in a sweep over several repos, also gate BEFORE the bump: run `make test`,
  commit only bmk's churn (`uv.lock`, the `pyproject.toml` floors and cooldown pins, the
  Makefile), and gate again until the tree stays clean. A third-party release can cross the
  cooldown between two runs minutes apart, so one pass is not enough; stop on any other changed
  file. Then bump, gate the bump commit as above, and release. Bumping first and gating after
  leaves that churn behind the release commit, where `release` refuses the dirty tree.
- **A raised runtime floor needs a CHANGELOG line, and bmk writes none.** The floor update raises
  the requirements in `[project].dependencies` like any others, and those are what every install
  of the package must satisfy; the only thing bmk writes to `CHANGELOG.md` is the bump's heading
  rename. After the last gate before the bump, compare them with the last tag (any `python3` 3.11
  or later, for `tomllib`; a repo with no tag yet has no released requirements to compare, and
  the command fails there):

  ```bash
  git show "$(git describe --tags --abbrev=0)":pyproject.toml | python3 -c 'import sys, tomllib; old = set(tomllib.loads(sys.stdin.read())["project"].get("dependencies", [])); new = set(tomllib.load(open("pyproject.toml", "rb"))["project"].get("dependencies", [])); sys.stdout.writelines(("- " if r in old else "+ ") + r + "\n" for r in sorted(old ^ new))'
  ```

  It prints nothing when no runtime requirement changed, else a `-` line for each requirement as
  the tag has it and a `+` line as the tree has it. When it prints, add one line under
  `## [Unreleased]` before `make bump-*`, such as
  `runtime dependency floors raised: pydantic >=2.14.1 -> >=2.14.3`. A floor that a gate raises
  after the bump gets its line under the new version's heading, before the release.
- `push` starts as `make test` does: its first stage, `update_deps`, runs the `deps_update`
  pipeline, which raises every dependency floor in `pyproject.toml` that is behind the latest
  PyPI release the project's `[tool.uv]` cooldown admits (any release when it sets none, and for
  your own packages, which are exempt from it; an exact pin is never moved, see "An exact pin is
  never moved" below), upgrades `uv.lock` and re-syncs the venv. A release still inside the
  cooldown counts as up to date and is not raised to. So a new upstream release does not stop a
  push: the raised floors and the new lock go into the push's own commit (`git add -A`), so read
  `git show --stat` after it to see them.
  The stage runs alone, before `build` and `test`, so the build never reads a `pyproject.toml`
  that is being rewritten. If you just released one of your own libraries that this project
  depends on, the floor update can raise it to a version the index does not serve yet (next
  point).
- **In a release cascade, wait until PyPI serves a library before pushing anything that depends
  on it.** The floor update raises a requirement on one of your OWN packages (exempt from the
  `[tool.uv]` cooldown, like every package when the project sets no cooldown) to its newest
  release as PyPI's JSON API lists it. A dependent pushed minutes after the library's publish can
  raise its floor to that version before the index serves it to uv, and the failure reads as a
  stale floor when the floor is in fact too fresh. `make push`, `make test` and `bmk deps --update`
  all fail in the `[deps_update]` block (nested in `[update_deps]` under `make push` and
  `make test`): `<project>: uv lock --upgrade failed after the floor update`, or a failed
  re-sync. CI fails with uv's reason,
  `Because only <pkg><=<old> is available ... your requirements are unsatisfiable`. Before moving
  to the dependent, confirm both endpoints list the new version, since either can lag the other
  by minutes: `info.version` in `https://pypi.org/pypi/<pkg>/json`, and the files in
  `https://pypi.org/simple/<pkg>/`. If a run already failed this way, leave the raised floor
  alone, because it is correct: re-run once the version resolves, and release the dependent only
  after CI is green on that commit. The lag runs the other way too: a floor you raised by hand to
  a release the JSON does not list yet is reported as `floor >=X matches no listed release on
  PyPI, floor kept` and left as written. bmk 3.33.2 LOWERED it instead (measured; older releases
  untested), with the false note `does not install on Python 3.10`, so after a gate on that bmk
  check `git diff pyproject.toml` for a floor that moved down. Restore the floor you wrote, wait
  until both endpoints list the release, and run the gate again: the lock it wrote went with the
  lowered floor.
- **Right after a green publish, a version missing from PyPI is index lag, not a failed upload.**
  Either `info.version` in `https://pypi.org/pypi/<pkg>/json` or the Simple index
  `https://pypi.org/simple/<pkg>/` (what resolvers read; ask for JSON with
  `Accept: application/vnd.pypi.simple.v1+json`) can trail the other by minutes, and neither
  reliably catches up first. `uv --no-cache` cannot help while PyPI itself lags. Poll both rather
  than reading once, treat the release as served only once both list it, and treat it as an upload
  problem only when both still lack it after several minutes. Never delete or re-cut the version on
  this evidence: a deleted filename is burned for good (next point).
- **A publish that fails with this `400` has burned that version for good:**
  `400 This filename was previously used by a file that has since been deleted.` (followed by
  `Use a different version.`). PyPI never frees a filename once any upload of it existed, even
  after the release is deleted, so that a different artifact can never take a name someone
  already pinned; no re-run or re-tag of that version can succeed. It is not an auth problem:
  leave the token and Trusted Publisher configuration alone. Bump to the next patch, release
  again, and record the burned version in the CHANGELOG as not published.
  Leave its tag and GitHub release in place: `make release` created them before the publish ran,
  and deleting a published release is destructive. The JSON API cannot list burned versions (a
  deleted one is absent from `releases` exactly like one never used), so "not listed" does not
  mean free, and the next bump can hit the same wall. If the release workflow's publish step uses
  `skip-existing`, a green run does not prove an upload: look in that step for `Uploading <file>`
  then `200 OK`, then check `https://pypi.org/pypi/<pkg>/<version>/json`.
- **Tests that break right after a floor was raised are a dependency change, not your edit.**
  `make test`'s first stage can move a floor to a release the project never opted into. Before
  changing code, run `git diff pyproject.toml` to see which floor moved and from where, read that
  dependency's CHANGELOG entries between the old and the new floor, and adapt the caller to the
  documented change rather than patching the symptom. Example: a library that starts wrapping a
  `PermissionError` in its own error type breaks an `except PermissionError`; catch the new type
  and walk `__cause__` where the original error matters.
  The same dependency release usually breaks your LAST PUBLISHED version too: a `>=` floor has no
  upper bound, so every fresh install of it resolves that release (a `~=`, `==1.*` or exact pin
  would have kept it out). After adapting, run the published version as a new user gets it,
  `uvx --isolated --refresh <pkg>@latest <a command that reaches the changed code>`, with no
  `exclude-newer` in your own uv config (it would hide a release younger than its window). If
  that fails, release the fix on its own as a patch at once, rather than letting it wait on the
  local default branch behind unrelated work.
- **Before rolling one change out over many bmk repos, dry-run one `make test` per repo** and read
  `git diff pyproject.toml` in each: every gate tests your change PLUS the floors it just raised,
  and one new major release of a shared dependency can block most of the fleet on its own. Land
  the fix for a breaking major first (ported from the template the repos share, where they share
  one) and commit that churn, then roll out, so a blocked repo means your change failed, not the
  bump.
- **An exact pin is never moved.** The floor update reads every requirement list in
  `pyproject.toml` (`[project]` dependencies and optional extras, `[dependency-groups]`,
  `[build-system].requires`, `[tool.pdm.dev-dependencies]`) and raises `>=`, `>`, `~=` and
  wildcard (`==1.*`) requirements, a third-party one only to a release older than the project's
  `[tool.uv]` cooldown. An exact pin (`pkg==1.5.0`, `pkg===1.5.0`) is left as written and reported
  pinned (`[==]` in the `bmk deps` report), so it never fails the `deps` stage either. Use one for
  a release you hold on purpose, such as a test that compares the bytes one release produces. To
  hold a dependency BELOW a release, write the ceiling in `pyproject.toml` (`pkg>=X,<Y`, or an exact
  `==`) with a comment naming the check that lifts it: bmk honours a `<` bound, while a hold kept
  only in a backlog or a note is undone by the next `make test`.
- **The floor update also writes the project's `[tool.uv]` cooldown block.** Before it locks, it
  adds `exclude-newer` when the project has none, and an `exclude-newer-package` entry set to
  `false` for every package named in `[bmk.supply_chain] own_packages` that the project reaches,
  directly or only through another own package: an own library whose newest release needs a newer
  release of another own library resolves to an OLDER release unless both are exempt. The project
  itself gets an entry too when its own name is in that list: `uv pip install <project>` run inside
  the repository (the CI Quickstart notebook installs the published release that way) obeys the
  project's `[tool.uv]`, and with only its libraries exempt it installs a release older than the
  cooldown against the newest libraries. That list defaults to the bitranox libraries, so if you
  publish packages of your own, set it (it REPLACES the default, so list the bitranox libraries the
  project uses as well) or they get no exemption. A third-party floor younger than the cooldown gets
  a per-package pin, a timestamp one second after that release's upload, so the lock can take it; in
  a bmk project declare the floor and let bmk write the pin. A release whose files straddle the
  cooldown cutoff (first wheels older than it, last ones younger, so the lock would see a
  half-uploaded release) gets a pin BACK to one second after the newest file of the latest release
  wholly before the cutoff: older than the cooldown and narrowing on purpose, and gone once the cut
  release clears the cooldown. A pin of bmk's that no declared floor needs any more is removed once
  the cooldown admits the release it served. bmk recognises its pins by VALUE, so a hand pin at
  upload time plus one second counts as bmk's; any other entry is left alone, and so is the whole
  block when PyPI does not answer (bmk says so on stderr). Never lower a floor to get under the
  cooldown: the release the floor names is the one the project needs, and the pin is what admits it.
- **A dependency installed from a git URL (`pkg @ git+https://...`) is invisible to those pins.**
  bmk reads a package's requirements from its PyPI releases, never from a git source, so a floor
  the git source declares is never walked. When that floor needs a release younger than the
  cooldown, `uv lock` fails with `Because only <pkg><=<old> is available` and bmk writes no pin.
  Declare that floor in the consumer's own `pyproject.toml` too: bmk then writes the per-package
  pin that admits that release now, as for any declared floor younger than the cooldown (above).
  Or depend on a PyPI release of the package instead.
- **Which bmk you are running:** `bmk --version` (run `$(uv tool dir --bin)/bmk --version` when
  `bmk` is not on your PATH). The Makefile's first line, `# BMK MAKEFILE X.Y.Z`, names the bmk
  that wrote the Makefile, not necessarily the one the next `make` runs, since every `make`
  upgrades bmk first.

### What version `bump` and `release` accept, and what they produce

`[project].version` may be any **canonical** PEP 440 version - `1.2.3`, `1.2.3a1`, `1.3.0b2`,
`1.2.3rc1`, `1.2.3.dev4`, `1.2.3.post1`, `1.0`, `1.2.3.4`, `1!2.0.0`. That is what hatchling builds
and PyPI accepts, so bmk does not narrow it to `X.Y.Z`.

`release` accepts every one of those - a pre-release is NOT refused for being one - and tags `v` +
the version string verbatim: `1.3.0b2` tags `v1.3.0b2`. Its only version check is the two shapes
below.

Two shapes are refused, each printing the fix:

| Written as                         | Refused because                                                                                                                                                                                |
|------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `v1.0.0`, `1.0.0-beta`, `1.2.3RC1` | Not canonical. `packaging` parses these but normalises them (`1.0.0`, `1.0.0b0`, `1.2.3rc1`), so the tag and the artifact hatchling uploads would disagree - and `v1.0.0` would tag `vv1.0.0`. |
| `1.2.3+local`                      | A local version. It would tag fine and then fail in CI: PyPI rejects a local version on upload.                                                                                                |

**A bump always lands on a plain three-part release, and FINALIZES a non-final version rather than
stepping past it** - so the release an rc was rehearsing stays reachable:

| current       | `bump-patch` | `bump-minor` | `bump-major` |
|---------------|--------------|--------------|--------------|
| `1.2.3`       | `1.2.4`      | `1.3.0`      | `2.0.0`      |
| `1.2.3rc1`    | `1.2.3`      | `1.3.0`      | `2.0.0`      |
| `1.3.0b2`     | `1.3.0`      | `1.3.0`      | `2.0.0`      |
| `1.2.3.dev4`  | `1.2.3`      | `1.3.0`      | `2.0.0`      |
| `1.2.3.post1` | `1.2.4`      | `1.3.0`      | `2.0.0`      |

A post release is FINAL, which is why `1.2.3.post1` increments. The epoch survives a bump; pre,
dev, post and local segments are dropped. bmk has no command that CREATES a pre-release - write one
into `pyproject.toml` yourself, then bump to finalize it.

**If the project ships a Claude Code skill**, two version rules apply and neither is optional.
An install re-fetches a skill only when `.claude-plugin/plugin.json` changes version, so a release
that edits `skills/` without moving that version ships the code and leaves every install on the old
skill - no error, nothing to notice, and the skill then documents behaviour the tool no longer has.

- `bump` and `push` (and `commit`, which `push` runs) raise `plugin.json` to the package version
  whenever it lags, and never lower it; `release` writes nothing and only checks (the refusal at
  the end of this list). The plugin version can legitimately be AHEAD, because a skill ships more
  often than the package it documents; writing the package version there unconditionally would move an
  install backward to a version it already had.
- So after `make bump-*`, do not hand-edit `plugin.json`: the bump already wrote it whenever it
  lagged. The one hand edit is the `release` refusal at the end of this list. The bump writes
  several files at once: `pyproject.toml`, `CHANGELOG.md`, `__init__conf__.py`, `plugin.json`
  when it lags, and a committed `uv.lock`, which it re-locks because the lock records the project's
  own version (left stale it fails `uv sync --locked`). Read `git status --porcelain`, check that
  the versions agree, and commit every one of those files with the bump. Where a repo's own test
  pins `plugin.json` to the `pyproject.toml` version, a plugin-only bump cannot pass it: a
  skill-only change ships there as a package patch bump.
- **Every push that changes `skills/` needs a `plugin.json` version the remote does not have yet,
  release or not.** An install follows the marketplace's default branch, so it is the PUSH that
  uses up a plugin version, not the release. A commit after `make release` that changes only
  `skills/<name>/SKILL.md` and is pushed with `plugin.json` still at the released version reaches
  no install until something moves that version again; "it rides the next release" leaves every
  install on the old text until then. Raise `plugin.json` in that same commit, a patch step above
  the version on the remote. Ahead of `pyproject.toml` is fine: the sync never lowers it, and a
  later `release` passes because the version moved since the last tag. `push` cannot do this for
  you (it only raises a LAGGING version) and the `release` refusal below never sees a plain push.
- A **non-final** package version (`1.2.0rc1`) is NOT written into `plugin.json`. Ordering it is
  not the problem; that manifest is read by Claude Code's marketplace machinery and is only ever
  seen carrying a plain `X.Y.Z`. The final release that follows carries the skill.
- `release` refuses outright when `skills/` changed since the last tag and the plugin version did
  not move. That is the one case the sync cannot fix: no bump ran, or `plugin.json` was already
  ahead of the new package version, so there was nothing to raise. Bump `plugin.json` yourself,
  above its current version, and release again.

Run `bmk --help` or `bmk <command> --help` for the complete, current list (there are also `config`,
`config-deploy`, `config-generate-examples` (writes example TOML files with every option and its
default into `--destination`), `send-email`, `send-notification` (a plain-text notification
email), `run`, `info`, `logdemo`, ...). Most commands have more than one alias, and the table shows
one: `bump` is also `b` and `bmp`, `clean` also `cl` and `cln`, `push` also `p` and `psh`,
`codecov` also `coverage` and `cov`. From Python, `bmk.print_info()` prints the same metadata
block as `bmk info`.

### Windows tests (`make test-windows`, last stage of `make test`)

When `[tool.ci].os` lists a `windows-*` runner, `make test` ends with a `windows_tests` stage: the
suite runs on the Windows host named in bmk's `[windows]` config, reading the source from a share
this machine also mounts. Nothing is written into the project tree; the Windows venv lives in
`%LOCALAPPDATA%\bmk\venvs` and is synced with `uv sync --frozen`. The stage runs after every Linux
stage, never beside one, so a failing Linux stage stops the run before it. The stage exits 0 when
passed, 1 when tests failed on Windows, 2 when the gate could not run; `make` reports 2 for any
failing target, so read the stage's closing line instead: `Windows tests PASSED on <host>`,
`Windows tests FAILED on <host> (pytest exit N)`, or a line containing `Windows gate could not run`
that names the step (config, ssh, share mapping, sync or timeout).

- A project that lists Windows while no `[windows]` config exists fails with exit 2 naming the
  section. `BMK_SKIP_WINDOWS=1 make test` skips the stage for one run, and
  `BMK_SKIP_WINDOWS=1 make push` pushes without it; the Linux stages run as usual.
- `make push` runs it too, as part of its gate. `make test-windows` runs it alone, no Linux stage
  first, ignoring `[tool.ci].os` and the skip; `make test-windows FRESH=1` rebuilds the Windows
  venv first.
- Runs never wait for each other, so two repos, two worktrees, or the same checkout twice can all
  test on Windows at once: each checkout path has its own venv, and a second run of the same
  checkout takes the next free one (`<venv>.1`, `.2`) and says so; a run alone reuses the warm
  first one.
- Keys: `host`, `user` (the ssh login, also used for the share), `ssh_key`, `share_unc` (the
  share as Windows names it) and `local_share_root` (the directory on this machine that share
  exposes), `password_file` (a path to the share password, never the password; it goes over
  ssh's stdin), and optionally `drive` (default `W:`) and `timeout_seconds` (default 3600). Put
  them in the user-layer config (`~/.config/bmk/config.toml` on Linux), or set them for one run as
  `BMK___WINDOWS__<KEY>` environment variables or `--set windows.<key>=...`.
- Only pytest runs there, with the same worker and marker decision as `make test`'s pytest stage.
  pyright already type-checks for every OS in `[tool.ci].os` on Linux, and coverage is measured on
  Linux only.

### Executables (`make build-exe`, and `make release` attaching them)

A `[tool.bmk.nuitka]` table in `pyproject.toml` asks for onefile executables compiled with Nuitka;
`make release` then builds every target before it pushes anything and, after creating the GitHub
release, uploads them plus a `SHA256SUMS` file. `make build-exe` builds them without a release.

```toml
[tool.bmk.nuitka]
targets = ["windows-x86_64", "linux-x86_64-manylinux", "linux-x86_64-debian"]
entry = "mytool"            # optional, a [project.scripts] name; default the first one
nuitka-args = []            # optional, passed to Nuitka; --mode and --output-* are refused
```

- Targets are `<os>-<arch>[-<base>]`. Linux targets build in docker on this machine (docker and uv
  on PATH): `manylinux` is the oldest-glibc build (manylinux_2_28 by default, for old
  distributions), `debian` the newest Debian stable's, and `manylinux_2_<N>` or `debian-<codename>`
  pins one. `windows-x86_64` builds on the `[windows]` host with MSVC (VS Build Tools installed
  there), through the same share and config keys as the Windows tests above. `aarch64` targets
  are refused for now.
- Every executable is compiled on ONE Python, bmk's `nuitka.python` (default `3.15`), and the
  project must declare that Python's classifier (`Programming Language :: Python :: 3.15` by
  default), or nothing builds, test builds without the table included. bmk's `[nuitka]` section
  (`python`, `nuitka` version range, `manylinux_image`, `debian_newest`, `timeout_seconds`) is set
  like `[windows]`, in the user-layer config (`python = "3.14"`, quoted) or for one run with
  `bmk --set 'nuitka.python="3.14"' build-exe` (unquoted, 3.10 would read as the number 3.1). The
  `BMK___NUITKA__PYTHON` variable cannot carry it: the environment turns `3.14` into a number.
- File names say what each runs on: `mytool-1.2.3-linux-x86_64-glibc2.28` runs on glibc 2.28 and
  newer (the glibc of the container it was built in, read there), `mytool-1.2.3-windows-x86_64.exe`
  on Windows. A build from a tree with uncommitted changes carries `+dirty` after the version
  (`mytool-1.2.3+dirty-linux-x86_64-glibc2.41`) and is never cached; a clean tree's build is
  cached, so the same commit builds again in seconds.
- `make build-exe TARGET=linux-x86_64-debian-bookworm` (bmk: `bmk build-exe --target ...`, which
  repeats) builds only the named targets, listed in the table or not, from the working tree as it
  is; a project without the table can test-build this way too (the executable runs the first
  `[project.scripts]` entry, or `ARGS="--entry NAME"`). Output goes to `dist/exe`, or
  `ARGS="--out DIR"`; `ARGS=--human` streams the build logs. `bmk build-exe --list-targets` shows
  every target form and whether this machine can build it.
- Exit codes: 0 every target built, 1 a target failed (its last log lines are in the output), 2 it
  cannot build here (no docker or uv, no `[windows]` host, no classifier for the build Python, an
  aarch64 target), 22 a `[project].version` bmk would not release, 78 a bad target name or table.
  Through `make` every failure reads 2, so run `bmk build-exe` when the code matters.
- `make release` on such a project also needs `gh`, a clean tree (untracked files count) and the
  `test-all` pass; one failed target stops it before anything is pushed. When the upload fails after
  the tag is pushed, release exits 1: run `make release` again, it takes the executables from the
  cache and uploads them.

## 4. Output format: JSON by default

`bmk test` / `bmk testintegration` default to **machine-readable JSON** and stay silent on success --
tool output is captured and shown **only when a stage fails**. To get the full verbose run:

- `make test-human` / any command with `--human`, **or**
- set `BMK_OUTPUT_FORMAT=text`.

The dependency check `deps` (`bmk deps`, `make dependencies`) runs in-process rather than as a tool
and prints nothing in JSON mode, so its `[deps] (exit code: 1)` block holds only
`(no output captured)`; `BMK_OUTPUT_FORMAT=text` shows its report. `deps_update` puts its failure
lines into its captured output, so its `[deps_update] (exit code: 1)` block names the failure in
JSON mode too: a failed re-sync shows the `[venv]` report with uv's reason, a `[tool.uv]` cooldown
uv refuses shows uv's refusal, and a failed lock upgrade is named by its step only
(`<project>: uv lock --upgrade failed after the floor update`), without uv's reason - run
`uv lock --upgrade` by hand in the project directory to see it (the floors bmk raised stay in
`pyproject.toml`, so it resolves the same manifest). `bmk deps update` / `make dependencies-update`
show that `[deps_update]` block directly; in `make test` and `make push` the first stage is
`update_deps`, which runs the `deps_update` pipeline, so the block is `[update_deps] (exit code: 1)`
with the nested `[deps_update] (exit code: 1)` block inside it.

Precedence: `--human` (forces text) > `BMK_OUTPUT_FORMAT` > default (`json`). If a run "does nothing
visible", that is JSON mode succeeding -- add `--human` to watch it work.

**A passing JSON-mode log looks truncated; prove the pass, do not re-run it.** It shows the
dependency install and then almost nothing: no ruff summary, no pyright count, no pytest `passed`
line. The verdict is one line, `{"result":"pass","stages":N,"scripts":M}`, written only in JSON mode
and only on success; it counts stages and scripts, not tests, so to quote a test count read the
pytest stage's own output (`--human`). Read it as the verdict only when it is the LAST line of the
log: with `2>&1` into one file, stdout is block-buffered while stderr is not, so the two streams'
lines can land out
of order. The independent control is the coverage report: bmk deletes `coverage.xml` (the
`[tool.scripts.test] coverage-report-file` setting, which defaults to it) before pytest runs and
writes it again only after the tests AND the `fail_under` floor passed, so an mtime inside the run's
window (`ls -la --time-style=full-iso coverage.xml` against `date`) proves both. Re-run only if
either check fails, and then in the FOREGROUND, whose exit status is the gate's own (a backgrounded
compound's completion notice is not). A failed run prints a `[<stage>] (exit code: N)` block per
failing stage (next paragraph): read those blocks before re-running anything. A failing `pytest`
stage (`[coverage] Tests failed`) ends the run before the floor is checked, so a red run says
nothing about coverage: while a planned failing test sits on the branch, report coverage as
UNMEASURED, never as fine.

**A stage missing from a failed run is not a stage that passed.** Order groups run one after
another and the first group with a failure ends the run, so no stage of a LATER group ran at all.
Inside the failing group every stage ran, and each failing one prints its own
`[<stage>] (exit code: N)` block while a passing one prints nothing (in the default JSON mode; text
mode streams every stage's output, but writes the same markers). So list every marker
(`grep -n '(exit code: '` on the saved log) rather than reading the tail, then place each silent
stage by its order: the same order as a marker means it ran and passed, a later order means it
never ran and tells you nothing. In `make test` every read-only check (`bandit`, `lint_imports`,
`pip_audit`, `pyright`, `pytest`, `ruff_format_check`, `ruff_lint`, `psscriptanalyzer`, and
`shellcheck`, which also runs shfmt and bashate) shares order 40, so a failure in `update_deps`,
`uv_lock` or a ruff apply stage leaves all of them unrun. In `make push` the `test` stage runs that
whole pipeline inside itself, so the grep lists the outer `[test]` marker beside the inner ones
(`[pytest]`, say); place each stage by the order numbers of its own pipeline, and read a failing
`test` as nothing committed or pushed. After each fix, re-run the whole gate and expect the next
group down to fail: on a repo no gate has passed for a while, failures are stacked.

**An outdated Makefile is handled by output mode, and an unanswered terminal hangs.** Before every
command except `install`, bmk compares the Makefile's `# BMK MAKEFILE <ver>` with itself. When the
versions differ, only `BMK_OUTPUT_FORMAT` decides (`--human` and `make test-human` do not count:
the check runs before the subcommand's options are read). A Makefile NEWER than the running bmk,
left by a skipped upgrade, is rewritten back to the older version the same way; there the remedy
is to let the next `make` upgrade bmk, not the `bmk install` the stderr line suggests:

- JSON mode (the default) replaces the Makefile without asking.
- Text mode with any stdin that is not a terminal (a pipe, `</dev/null`, a CI step, `yes y |`)
  keeps the OLD Makefile, prints `run 'bmk install' to update it` on stderr, and runs the command.
- Text mode with a terminal on stdin asks `Makefile is outdated (<old> -> <new>). Update? [y/N]`
  (the arrow prints as a Unicode character) and waits for an answer, with no timeout. A
  pseudo-terminal nobody answers (a detached tmux pane, pexpect, `ssh -tt`) is a terminal, so the
  gate blocks forever before its first stage. All that time it holds bmk's shared lock on the tool
  env (section 1), so every other repo's `make` skips its bmk upgrade with the
  `another bmk is using the shared tool environment` line until this one is answered or killed.

A hung gate looks like a slow one. When a gate shows no new output long past the suite's usual
runtime (and other repos keep skipping the bmk upgrade), read the pane's last line for the question
and look for a bmk process whose working directory is that repo and whose age is far beyond the
suite's runtime; answer or kill it rather than waiting longer. **Run unattended gates in JSON mode,
or in text mode with stdin that is not a terminal** (`BMK_OUTPUT_FORMAT=text make test </dev/null`),
and refresh an old Makefile with `bmk install`, which never asks.

## 5. Missing external tools: `bmk ensure`

Some pipeline stages call external tools (git, pwsh, shellcheck, shfmt, bashate, PSScriptAnalyzer).
If a run complains one is missing:

```bash
make ensure                 # install everything missing for this OS
bmk ensure --dry-run        # just report what would be installed
bmk ensure --strict         # non-zero exit if anything is still missing
```

**The `.sh` shell-lint gate's settings (know these before "fixing" a diff).** bmk runs
`shfmt -d -i 4 -bn -ci` and `bashate --max-line-length=<N> --ignore=<codes>`, taking `N` and the
codes from `[tool.bashate]` in `pyproject.toml` (`max-line-length`, `ignores`); with no such section
it warns and uses 120 and `E003`. Every flag matters: shfmt with the right indent but without
`-bn` (binary operators like `&&` and `|` may start a line) or `-ci` (indent switch cases) still
yields a rejected diff. And `bashate` itself reads NO config file, so run by hand without those
flags it falls back to its 79-char default and flags lines the gate accepts. Reformatting to your
local defaults instead of these values is the usual cause of "passes locally, fails the gate".
To reproduce the stage, run `shfmt -i 4 -bn -ci -w <file>`, confirm `shfmt -d -i 4 -bn -ci <file>`
prints nothing, then run `shellcheck -S warning -x <file>` (the gate's severity and its
`source` following) and
`bashate --max-line-length=<N> --ignore=<codes> <file>` with those values.

**Which `.sh` files it lints.** Inside a git work tree: every `.sh` git tracks (even one under an
ignore pattern) plus every untracked one no `.gitignore` excludes. Outside a work tree, or where
the enclosing repository ignores the project directory, it walks every `.sh` below the project.
Either way it skips virtualenvs (`.venv*`), `node_modules`, `.git` and nested checkouts (a
directory holding a `.git` directory or a `gitdir:` file: a nested clone, a submodule, a linked
worktree). The PSScriptAnalyzer stage picks its `.ps1` files the same way. So keep scratch and
debug scripts outside the project (a session scratch directory), and say so in every subagent
brief that may run the gate. When the stage is red on a `.sh` you never edited, ask git what it
is before touching it: `git ls-files --error-unmatch <path>` exits 0 for a tracked file (the
project's own script: fix it, or raise it with its owner), while `git status --porcelain <path>`
showing `??` marks an untracked stray (a leftover of yours or a peer's: move it out or delete it
if it is yours, never reformat it to pass).

## 6. Configuration and custom pipelines

**Layered config** is merged from defaults + files + env by `lib_layered_config`. Inspect and override:

```bash
make config                                   # show the merged config
bmk --profile production test                 # load a named profile
bmk --set email.from_address=me@example.com test   # one-off override (repeatable)
```

**Custom pipelines:** add, remove or replace stages under `[tool.bmk.pipelines.<prefix>]` in the
project's `pyproject.toml` (or `bmk_makescripts/stages.toml`). Each stage is a declarative argv list.
Run one with `bmk custom <name>` / `make custom <name>`. This is the only override mechanism.

**Test markers: what `make test` runs.** `make test` runs `pytest -m "not <exclude-markers>"`
(combined with the project's own `-m`, see below), where `exclude-markers` comes from
`[tool.scripts.test].exclude-markers` and **defaults to `"integration"`**. So out of the box
`make test` runs your unit tests AND `local_only` tests and skips `integration`;
`make testintegration` runs `-m integration`; the bitranox CI template runs
`pytest -m "not local_only"` plus whatever `[tool.ci].pytest-exclude-markers` adds (see below).
pytest takes ONE `-m` and the last wins (addopts, then `PYTEST_ADDOPTS`, then the command line,
where bmk's goes); pytest ANDs nothing, so bmk combines them itself. It asks the project's pytest
which `-m` its configuration ends up with (a `PYTEST_ADDOPTS` `-m` drops the addopts one, so the
addopts exclusions do not apply), and `make test` and `test-all` pass
`-m "(<project expr>) and not (<exclude-markers>)"`. So
`addopts = "-m 'not slow'"` becomes `-m "(not slow) and not (integration)"`, and the slow tests stay
out. `make testintegration` alone replaces it on purpose (its `-m integration` comes last and wins),
since that lane runs exactly the integration tests. The local-vs-CI difference is intentional -
`make test` is not meant to be identical to CI.

| Marker                                                              | Meaning                                                                    | Where it runs                                                    |
|---------------------------------------------------------------------|----------------------------------------------------------------------------|------------------------------------------------------------------|
| `local_only`                                                        | needs a local resource the CI runners lack (a service, device, OS feature) | `make test` LOCALLY (guard with `skipif`); excluded from CI      |
| `integration`                                                       | long-running / external                                                    | `make testintegration`; push CI too unless `[tool.ci]` lists it  |
| `os_agnostic` / `os_windows` / `os_macos` / `os_posix` / `os_linux` | labels the target OS                                                       | a label only - pair each with its own `skipif(sys.platform ...)` |

**`integration` is skipped locally, not in CI.** The marker names the TEST, not the lane, and the
two lanes are decided in different places: `[tool.scripts.test].exclude-markers` for `make test`,
and `[tool.ci].pytest-exclude-markers` for the bitranox CI template, which builds its marker
expression from `local_only` plus that list and never reads the bmk key. So a test marked
`integration` stays out of `make test` and still runs in push and PR CI. For HEAVY integration
tests (Docker databases, dataset or model downloads, anything that hangs a small runner) that a
project-owned workflow runs instead, set in `pyproject.toml`:

```toml
[tool.ci]
pytest-exclude-markers = ["integration"]
```

Never edit the template-managed `.github/` for this. Then check that the project's own workflow
collects EVERY integration-marked file, or excluding them leaves some running nowhere. Light
integration tests that skip cleanly when their resource is absent can stay in CI.

**Register every marker the `-m` names.** bmk always passes `not (<exclude-markers>)`, and with
strict markers on (`--strict-markers` in `addopts`, or `strict = true`) pytest 9.2 refuses an
UNREGISTERED marker named in `-m`: it exits 4 with
`Unknown marker(s) in '-m' expression: integration` and runs no test, where pytest 9.1 ran the
suite (measured on one project: 9.1.1 exit 0, 9.2.0 exit 4). So a pytest floor bump alone turns
the gate red with no code change. Register `integration` under
`[tool.pytest.ini_options] markers` (`"integration: long-running / external"`), and every
other marker your `exclude-markers` or your own `addopts` `-m` names (in `pytest.ini`, the
`markers` key of its `[pytest]` section).

Raise `exclude-markers` only to skip MORE from `make test` - e.g. a project whose `local_only`
tests MUTATE the host and are unsafe on a real dev machine can tag them `mutating` and set
`exclude-markers = "mutating"` (a common project-specific marker). Do NOT set it to "match CI" -
that drops the fast local coverage `local_only` exists to provide.

`make test-all` applies the same selection on every declared Python version, so it is the only
cross-version run your `local_only` tests ever get: CI excludes them. Run it before a release.
When `make testintegration` collects no test, pytest exits 5 ("no tests collected"): bmk prints
`[pytest_integration] (exit code: 5)` and exits 5, and make then prints `Error 5` and exits 2, its
code for any failed recipe. Key on the bmk line, not on make's exit code. If no test carries the
marker (no `mark.integration` in the tests), the lane is empty by construction: report it as an
empty lane, neither passed nor failed, and do not add a placeholder test. If integration tests exist
and none were collected, something is filtering them out, which is a real fault: run
`.venv/bin/python -m pytest --collect-only -m integration` to see what the lane collects. `push`, `ship` and `release` do not run this lane.

bmk runs pytest in **this project's own `.venv`** (section 1), which it syncs with the project's
`[dev]` extra, so `[dev]`-only test-import deps (fakes, test-support libraries, property-test
helpers) are present. That is the same venv pyright and pip-audit resolve, so the suite, the type
check and the audit all describe one environment.

**pytest runs in parallel once the project's pytest loads pytest-xdist and pytest-cov.** bmk runs the project's own
pytest configuration in its venv and directory and asks which plugins it LOADS, not which are
installed. When both `xdist` and `pytest_cov` load, the stage runs
`pytest -n <workers> --dist loadgroup --cov=<source>`; otherwise it runs serially. bmk never
installs xdist itself. The one-line hint names the package that is NOT INSTALLED (`pytest-xdist`,
else `pytest-cov`; shown in JSON mode only when the stage fails); a plugin that is installed but
not loaded (plugin autoload off, `-p no:xdist` in `addopts`) gives a serial run and no hint, and
with autoload off, `-p xdist -p pytest_cov` in `addopts` loads them again and the run is parallel.
Coverage, `fail_under` and `coverage.xml` come out the same either way. The parallel run passes
`--cov-fail-under=0`, so the floor is checked once, by the `coverage report` step that follows:
`fail_under` defaults to 80, `[tool.coverage.report] fail_under` overrides it, and a floor
failure prints the report table naming the missing lines (in JSON mode too) followed by
`[coverage] Coverage is below fail_under = <N>`; `[coverage] Tests failed` means a test failed. In
a parallel run, a `-n` (or `--dist`) the project already passes in `addopts` is left to it.
`[tool.scripts.test] workers` takes `"auto"` (the default) or a count; `1` means one process, also
against a `-n` in the project's `addopts` (bmk then adds `-n 0`), and a venv without pytest-cov is
kept to one process the same way, because `coverage run` measures only that process.
`BMK_TEST_WORKERS` overrides the setting for one run, and a bad value in either is refused with one
line and exit 2. Tests that
share a database, a fixed port or a file must carry the same `@pytest.mark.xdist_group("<name>")`
so they run one at a time on one worker. A conftest that adds that mark in
`pytest_collection_modifyitems` must decorate the hook `@pytest.hookimpl(tryfirst=True)`: xdist
reads the marks in its own hook of that name, so without `tryfirst` the mark arrives too late and
the tests spread over every worker while the run stays green (measured: 8 fixture-grouped tests
ran on gw0..gw3 without it, all on gw0 with it). A module-level `pytestmark` needs no hook. Check a
group by its node ids in a `pytest -n 4 --dist loadgroup -v` run (each grouped id ends in
`@<name>`, all on one worker), never by a green run. Before adding pytest-xdist to an existing
project, find those tests (or set `workers = 1`) and run `-n auto` several times; those runs hunt
for order dependence, they never prove a group. A test that fails only in parallel is order- or
resource-dependent, not flaky: group it or fix it. pytest 9.2.0 with pytest-xdist 3.8.0 drops EVERY
group, `pytestmark` included (xdist renames the node id, pytest 9.2.0 no longer reads it;
pytest-xdist issue #1386): bmk detects that pair and collects the suite once. A suite with no
`xdist_group` mark loses nothing and still runs in parallel. One that carries the mark, or whose
collection fails or takes over 120 s, runs serially, `-n 0` added over a `-n` in the project's own
addopts, and says so in one line:
`[coverage] tests run in one process: the suite marks tests with xdist_group, and this pytest drops those marks`
(shown in JSON mode only when the stage fails).
Keep the marks; forcing `-n` would race the groups. The check reads the installed code, not
version numbers, so a pytest-xdist release newer than 3.8.0 with the fix, or `pytest<9.2` in the
dev extra (relock), restores the parallel run.

**`make test`'s `pytest` stage also uploads coverage to Codecov**, so a failed upload is reported
as `[pytest]` failing even when every test passed. The upload runs only when a `CODECOV_TOKEN` is
found (the environment first, else a `.env` in the project or any parent directory) and
`codecovcli` is on `PATH`; if either is missing the upload is skipped and the stage passes (text
mode prints a `[codecov] warning: ... skipping upload` line). bmk takes the Codecov slug
from the `origin` remote, so in a repo with no `origin` the uploader gets none and refuses
(observed: `ValueError: The provided slug is invalid`), and the stage exits 1 with
`[codecov] upload failed (exit <N>)`. Before debugging code, read the stage's last lines: a
`[codecov] upload failed` line after a passing test run means the code is fine. For a clean local
run, add an `origin` remote, or drop the token for local runs, from the `.env` and from an
exported `CODECOV_TOKEN` alike (ask first: the `.env` holds a secret).

## Proving a gate actually ENFORCES (two wrong readings of a green `make test`)

Two independent readings of a green `make test` are wrong, and both come from bmk's stage table
rather than from your code.

**1. `ruff --fix` rewrites the tree before any checker runs.** In the stage registry
`ruff_fix_apply` is order **30**, while `bandit`, `lint_imports`, `pip_audit`, `pyright`, `pytest`,
`ruff_format_check`, `ruff_lint`, `psscriptanalyzer` and `shellcheck` are ALL order **40**. So a probe you plant to prove a checker fires can be DELETED
before that checker ever sees it: a bare unused `import` is removed at stage 30 and the gate greens
having never examined it. To plant a probe that survives, BIND the imported name so `--fix` cannot
remove it, and keep the binding after the last import or `E402` fires instead.

**2. An undeclared tool does NOT mean its stage is skipped.** The registry lists every stage
unconditionally, and `context._prepend_tool_bin_to_path` deliberately puts bmk's OWN venv bin dir
first on the child `PATH` so bare-name stages resolve to bmk's pinned toolchain rather than to
whatever sits first on your `PATH`. `lint_imports_argv` returns a bare `["lint-imports"]`. So a
floor declared in your `pyproject.toml` never governs the gate, and a genuinely missing tool fails
LOUDLY with `FileNotFoundError` rather than silently skipping. Do not file a defect against a stage
on the theory that it was skipped.

The pinning differs per tool, which decides which environment a stage actually used: `pytest` runs
on `ctx.python_cmd`, `pyright` is pinned via `--pythonpath`, and `lint-imports` is pinned to
nothing.

**`pyright` checks every OS your CI runs on.** pyright type-checks one platform
per run, so a check on Linux passes code whose types break under Windows' stubs (`os.geteuid()`,
`signal.SIGHUP`). Unless one of the two project files below changes the runs, the stage runs
`pyright --pythonplatform` once per OS family listed in `[tool.ci].os`, the key CI builds its OS
matrix from (`ubuntu-*` -> Linux, `windows-*` -> Windows, `macos-*` -> Darwin), at the same time,
and fails if any run does. The runs are listed in a fixed order: each OS in the order
`[tool.ci].os` first names it (or the one pinned run), then the `pyrightconfig.<platform>.json`
arms. The stage takes the exit code of the first failing run in that order, not the first to
finish, and prints each run's output whole, in that order, headed by its command line. With `PYRIGHT_PYTHON_FORCE_VERSION` or
`PYRIGHT_PYTHON_USE_BUNDLED_PYRIGHT` set, pyright may install itself from npm into one unlocked
cache, so the first run goes alone and the others start together after it.
With no `[tool.ci].os` it checks the host only. So in a project that declares Windows, a
Windows-only type error turns `make test` red on Linux: fix the code (a `sys.platform` guard,
which pyright narrows), not the stage. Every `make test-all` cell makes the same runs.

Two project files change those runs:

- **A `pythonPlatform` pinned in the pyright config** (`[tool.pyright]` or `pyrightconfig.json`):
  the main config runs ONCE, under its pin, the way CI's bare `pyright` runs it, never once per OS
  with `--pythonplatform` forced over the pin.
- **A `pyrightconfig.<platform>.json` in the project root** (`linux`, `windows` or `darwin`, for an
  OS in `[tool.ci].os`): runs as one more arm, `pyright --project pyrightconfig.<platform>.json`,
  beside the main config. Use it for modules that only type-check on that OS. A file for an OS not
  in `[tool.ci].os` is ignored.

The two combine: with a pin, the gate makes the one pinned run plus one run per platform file, so
a pinned project type-checks another OS only through that OS's `pyrightconfig.<platform>.json`.

**`make test` never executes a notebook; CI does.** No bmk stage runs `notebooks/Quickstart.ipynb`,
while the bitranox CI template's "Execute notebooks" job runs it under nbclient with
`allow_errors=False`. A change a notebook cell depends on (CLI output it asserts on, a new
refusal, a renamed option) therefore passes `make test` and turns CI red. When a change touches
what the notebook calls, run it the way that job does, from the repo root, before pushing:

```bash
env -u VIRTUAL_ENV uv run --no-project -q --python 3.14 --with nbclient --with ipykernel \
  --with nbformat python -c "
import nbformat
from nbclient import NotebookClient
nb = nbformat.read('notebooks/Quickstart.ipynb', as_version=4)
NotebookClient(nb, timeout=900, kernel_name='python3', allow_errors=False).execute()
print('NOTEBOOK OK')
"
```

It exits 0 and prints `NOTEBOOK OK` when every cell ran, and exits 1 with a `CellExecutionError`
naming the failing cell otherwise; exit 1 is the CI failure you would push, so fix it first. The
notebook file is not rewritten. `--python` must be the version the CI job's notebook step names
(edit `3.14` to match). No `resources` path is passed, as in CI, so the kernel starts in the repo
root.

The command installs only the notebook runner, as the CI job does: the notebook's own install
cell installs the project. Read that cell before trusting a local run. A notebook that installs
from the checkout it runs in (`pip install <checkout root>` when it finds the project's
`pyproject.toml` in its working directory or a parent) tests your change. One that always installs
`git+https://github.com/...` installs what is already pushed, so a run before the push says
nothing about the change; for that notebook, run a scratch copy whose install line names the
checkout path instead of the URL (read that copy in the command, and leave the tracked notebook
alone), or let CI be the check.

**Prove it rather than reasoning about it:** run the arm where the check must FAIL, and require the
gate to go red. A gate that has only ever passed has not been shown to gate.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `make test` prints almost nothing | JSON mode succeeding (output shown only on failure). Use `--human` to see it. |
| A stage fails: `<tool>` not found | Install it with `make ensure` (section 5). |
| `make: command not found` (Windows) | Install a `make`: non-admin box -> `winget install --id ezwinports.make -e --scope user` (run make from Git Bash so `SHELL := /bin/bash` resolves); `choco install make` needs an elevated shell. bmk itself needs no shell. |
| `make release` runs green but no GitHub Release appears (Windows) | `make release` detects `gh` via `shutil.which` and SILENTLY skips the GitHub Release when `gh` is not on the INVOKING process's PATH (tag push + PyPI publish still succeed). Put gh's dir on PATH first, or run `gh release create v<version>` after. |
| `bmk: command not found` | uv's tool bin dir is not on your PATH. You do not need it there - inside a project use `make <target>` (the Makefile calls the absolute path); to bootstrap a new one use `uvx bmk install`. To put it on PATH anyway: `uv tool update-shell`. |
| Tools resolve the wrong deps / import errors | Re-run `make`: it re-syncs the PROJECT's venv (what the gates resolve) before every env-touching target. If it persists, check `BMK_NO_VENV_SYNC` (section 1); deleting `.venv` only forces a full re-resolve. |
| `make` keeps using an old bmk right after a release | Usually another bmk holds the tool lock (the output says `another bmk is using the shared tool environment`), so the upgrade is skipped on every `make` until no bmk is running, a hung one included; else uv's index lags briefly. Not uv's cache (section 1). |
| `make test` runs host-mutating `local_only` tests you want only on a throwaway host | Tag those tests `mutating` and set `[tool.scripts.test].exclude-markers = "mutating"` (section 6). `make test` running `local_only` is by design - do NOT exclude `local_only` to "match CI". |
| `make test` fails on a `[dev]`-only import | bmk runs pytest in this project's `.venv`, synced with the `[dev]` extra before every env-touching target. Re-run `make`; if it persists, check `BMK_NO_VENV_SYNC` (section 1). |
| `make release` refuses: version is not canonical / carries a local segment | Not a read failure - the version WAS read. bmk accepts any canonical PEP 440 version but refuses a spelling `packaging` would normalise (`v1.0.0`, `1.0.0-beta`) or a local segment (`1.2.3+local`); the message names the canonical form to write. See section 3. |
| `make release` refuses: `Working tree not clean. Commit or stash changes first.` | A tracked edit is pending. Never commit an unrelated one to get past it: set it aside, release, restore it (section 3). |
| `make release` fails at `Pushing branch` with `[rejected]` and a traceback | Someone pushed after you; nothing was tagged. Do not pull and re-run: tag the commit you gated by hand, or fast-forward and run `make test` and `make test-all` on the new tip (section 3). |
| `make release` refuses: ``no `make test-all` pass is recorded for this commit's content`` | `make test` checks only the newest declared Python. Run `make test-all` on this commit (clean work tree; it says on stderr when a pass is not recorded, and why), then `make release`; `make ship` runs it for you (section 3). |
| `make push` or `make test` fails in `[deps_update]` with `uv lock --upgrade failed after the floor update` | Not your edit: a floor was raised to a release the index does not serve yet (often your own library, just released). Keep the raised floor; re-run once `https://pypi.org/simple/<pkg>/` lists the version (section 3, release cascade). |
| `make test` fails at `[pytest]` though every test passed, in a repo with no remote | The pytest stage also uploads coverage when a `CODECOV_TOKEN` and `codecovcli` are found; with no `origin` there is no slug and the upload fails. Look for `[codecov] upload failed` before debugging code (section 6). |
| CI fails with `Because only <pkg><=<old> is available` after releasing the library | The dependent's floor was raised to a release the index does not serve yet. The pin is correct: confirm PyPI lists the version, then re-run (section 3). |
| Right after a green publish, PyPI's `/json` or Simple index lacks the version | Index lag, not a failed upload: poll both endpoints for a few minutes, served once both list it. Never delete or re-cut the version on this evidence (section 3). |
| PyPI publish fails `400 This filename was previously used` | That version is burned on PyPI for good; not an auth problem. Bump the patch, release again, record it in the CHANGELOG as not published, leave its tag and GitHub release (section 3). |
| `make test-all` fails dozens of tests per cell in a fixed-port or shared-DB suite | The version cells run in parallel and collide, not a code defect: re-run with `BMK_TEST_ALL_WORKERS=1` before diagnosing; set `[tool.scripts.test-all] workers = 1` for good (section 1). |
| Tests break right after `make test` raised a dependency floor | A dependency change, not your edit: `git diff pyproject.toml`, read its CHANGELOG, adapt the caller; then check the published version with `uvx --isolated --refresh <pkg>@latest` (section 3). |
| `ModuleNotFoundError` inside bmk's own dependencies | bmk's shared env, not your code; the next `make` repairs it (section 1). |
| `make test` exits 4: `Unknown marker(s) in '-m' expression: integration` | Strict markers refuse an unregistered marker that bmk's `-m` names (pytest 9.2 and later). Register it under `[tool.pytest.ini_options] markers` (section 6). |
| `make testintegration` fails: `[pytest_integration] (exit code: 5)` | pytest collected no test: an empty lane, or a filter hiding the tests (section 6). |
| Private GitHub deps fail to resolve | `git config --global url."https://<TOKEN>@github.com/<ORG>/".insteadOf "https://github.com/<ORG>/"` before install. |

## Further reading

Self-contained above; for depth, read these (WebFetch the URL, or the local clone if you have it):

| Topic                            | URL                                                        |
|----------------------------------|------------------------------------------------------------|
| Overview + full command table    | https://github.com/bitranox/bmk/blob/master/README.md      |
| Every install method             | https://github.com/bitranox/bmk/blob/master/INSTALL.md     |
| Configuration reference          | https://github.com/bitranox/bmk/blob/master/CONFIG.md      |
| Development / architecture notes | https://github.com/bitranox/bmk/blob/master/DEVELOPMENT.md |
