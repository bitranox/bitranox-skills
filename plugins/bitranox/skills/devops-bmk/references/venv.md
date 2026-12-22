# devops-bmk: bmk's env and the project venv

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

### bmk's env holds bmk alone, and is shared

Once a project has the Makefile (`SKILL.md`, section 2), every `make` first runs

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
  until a `make` regenerates it (`references/output-format.md`: a text-mode `make` without a
  terminal never does),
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
  the Makefile prompt, `references/output-format.md`), so every `make` elsewhere skips the upgrade
  until those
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
requires-python = ">=3.12"                     # a FLOOR - says nothing about the newest
classifiers = [
  "Programming Language :: Python :: 3",       # ignored: no minor
  "Programming Language :: Python :: 3.12",
  "Programming Language :: Python :: 3.14",    # <- .venv is built on 3.14 (latest patch under uv's default python-preference)
]
```

The classifiers are where a project states the versions it supports, and your CI workflow already
builds its test matrix from the same entries - so your venv and your CI matrix cannot drift apart
about what "newest supported" means. `requires-python` cannot serve: `>=3.12` never names the top.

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
pyright stage (`references/gate-enforcement.md`), so a type error on any OS in `[tool.ci].os` fails
the cell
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

**An advisory with no fixed release fails the gate although your code is fine.** `pip_audit` runs
beside the Linux tests and linters, which still finish, but no later stage starts, so the Windows
tests never run. Whether to ignore the advisory is the user's decision. Before you ask, add the id
to `ignore-vulns` without committing it and run `make test`, so the question comes with the state
of the whole gate; then take it out again. Do not run `make push` meanwhile: it commits the entry.

**`No module named pip` from pip-audit means the audited venv has no pip.** pip-audit runs
`<interpreter> -m pip`, and a uv-built venv ships no pip, so before every audit the `pip_audit`
stage runs `uv pip install --python <audited interpreter> --upgrade pip`. That step is
best-effort: when it fails (no index reachable), the stage does not fail on it, and pip-audit then
fails with this error; read the stage's captured output for uv's line. For the hand run above,
run `uv pip install --python .venv/bin/python --upgrade pip` first (the next sync removes it
again). Do not use `python -m ensurepip`: the pip it bundles can itself be flagged by pip-audit.

`clean` does not delete the venv (that would throw away what bmk just built and force a full
re-resolve); `make clean-all` removes every `.venv*` alongside the build artifacts when you do
want them gone. bmk also keeps venvs out of git: it adds a single `.venv*` glob to `.gitignore`
when nothing already ignores them (one line covers `.venv` and every `.venv-<minor>` the matrix
creates), and if git is *tracking* a venv it drops it from the index (`git rm --cached`) while
leaving the files on disk, announcing that it did. A tracked venv would otherwise show thousands
of modified files after every sync.

**bmk keeps its venvs out of pyright too, and a pyright that hangs for hours is the symptom.**
pyright's `exclude` REPLACES its defaults (`**/node_modules`, `**/__pycache__`, `**/.*`), so a
project that lists an `exclude` of its own loses `**/.*`, and pyright then walks every in-tree
`.venv*`: thousands of site-packages files, for hours, with no output and no error. So when
`[tool.pyright]` in `pyproject.toml` has an `exclude` list that does not cover the venv, every
provisioning appends the venv names to it (comments kept) and prints
`[bmk] excluded from pyright: <names>`; that edit is bmk's churn, commit it. With no `exclude`
key, or with an `include` list, nothing changes. A `pyrightconfig.json` is never edited: list the
venvs in its `exclude` yourself.

**After `make clean-all`, rebuild the venv before a fan-out.** The project has no `.venv` until
the next env-touching `make` recreates it. Before dispatching subagents that run the tests or call
the venv's tools, run `make test` once in the main session: a direct call such as
`.venv/bin/python -m pytest` fails outright on the missing venv, and parallel `make` calls do not
race but queue on the venv lock above while the first one rebuilds from scratch.
