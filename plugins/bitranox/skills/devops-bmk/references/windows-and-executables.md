# devops-bmk: Windows tests and executables

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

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
  `BMK_SKIP_WINDOWS=1 make push` pushes without it; the Linux stages run as usual. The next bullet
  is the exception.
- **A project tested only on Windows** lists nothing but `windows-*` runners in `[tool.ci].os`
  (`os = ["windows-latest"]`). Run from Linux or macOS, its tests run on the Windows host and not
  here:
  - `make test`: lint, security and type checks here, pytest only on Windows. The coverage floor is
    enforced in that Windows run; a `fail_under` above 0 needs pytest-cov in the `dev` extra and no
    `--no-cov` in the project's own pytest options, or the stage refuses with exit 2.
  - `make testintegration`: on Windows. `make test-all`: each version's pytest on Windows, its
    pyright here. Neither checks the coverage floor.
  - `make codecov` is unchanged: it runs the suite here, so tests that need Windows fail in it.
  - `BMK_SKIP_WINDOWS=1` is refused (bmk exits 2) by `make test`, `make testintegration`,
    `make test-all` and `make push`, which then pushes nothing: no test would run. While the host is
    down `make push` cannot pass.
  - Run on Windows itself, bmk tests locally and needs no `[windows]` config.
  - A pipeline overlay that removes or replaces `windows_tests` moves the suite back to this machine,
    where tests that need Windows fail. It never turns testing off.
- `make push` runs it too, as part of its gate. `make test-windows` runs it alone, no Linux stage
  first, ignoring `[tool.ci].os` and the skip; `make test-windows FRESH=1` rebuilds the Windows
  venv first.
- Runs never wait for each other, so two repos, two checkouts, or the same checkout twice can all
  test on Windows at once: each checkout path has its own venv, and a second run of the same
  checkout takes the next free one (`<venv>.1`, `.2`) and says so; a run alone reuses the warm
  first one.
- **Several Windows machines.** With `windows.hosts` set, bmk asks each machine whether its screen is
  locked and how busy it is, and prints the one it takes and why
  (`bmk: Windows machine <host> (locked, nobody works on it, CPU 4 %)`). Busy ones are passed over,
  then locked ones win, then `workday_host` on a weekday, then list order. `WARNING: Windows machine
  <host> is not available` names one that did not answer: tell the user. `windows.host` is the last
  resort. A red suite is never repeated on another machine. To force one machine for one run:
  `bmk --set 'windows.hosts=["<host>"]' test-windows`.
- **Machines in `windows.copy_hosts` test from a copy** bmk sends (tracked and new files, uncommitted
  edits, `uv.lock`, the root `.env`), not from the share. Its git directory has HEAD and the index
  only, so a test that needs history, tags or a remote fails there; the linked-worktree problem
  below does not occur.
- **A linked worktree made with plain `git worktree add` breaks git on the Windows host.** Its
  `.git` is a one-line file, `gitdir: <absolute path>` (`cat .git` in the worktree shows it),
  naming a path on THIS machine that does not exist on Windows. Every git command a test runs
  inside that checkout, even `git config --global --list`, exits 128 with
  `fatal: gitfile does not point to a valid repository: //<server>/<share>/.../.git`. The stage
  reports it as `Windows tests FAILED on <host> (pytest exit 1)`, not as
  `Windows gate could not run`, so it reads like a defect in your change, while the same commit
  passes from the main checkout. Gate from the main checkout, whose `.git` is a directory: commit
  in the worktree, then in a clean main checkout on the default branch run
  `git merge --ff-only <worktree branch>` and `make test` there. A worktree made with
  `git worktree add --relative-paths` (git 2.48 or newer on both machines, `git --version` on
  each) works on Windows too, but it writes `extensions.relativeWorktrees` and
  `core.repositoryformatversion=1` into the repo's shared config, which every tool and session
  using the repo must then support, so ask the repo's owner first; and
  `git worktree repair --relative-paths` with no arguments rewrites every worktree of the repo,
  other sessions' included. To undo, remove the relative worktree, then run
  `git config --unset extensions.relativeWorktrees` and, when no other extension is set,
  `git config core.repositoryformatversion 0`.
- Keys: `host`, `user` (the ssh login, also used for the share), `ssh_key`, `share_unc` (the
  share as Windows names it) and `local_share_root` (the directory on this machine that share
  exposes), `password_file` (a path to the share password, never the password; it goes over
  ssh's stdin), and optionally `drive` (default `W:`) and `timeout_seconds` (default 3600). Put
  them in the user-layer config (`~/.config/bmk/config.toml` on Linux), or set them for one run as
  `BMK___WINDOWS__<KEY>` environment variables or `--set windows.<key>=...`.
- Only pytest runs there, with the same worker and marker decision as `make test`'s pytest stage.
  pyright already type-checks for every OS in `[tool.ci].os` on Linux, and coverage is measured on
  Linux only, except for a project tested only on Windows (above).
- It runs on ONE Python, the newest your classifiers declare, and has no option for another;
  `make test-all` covers the other declared Pythons on Linux only, except for a project tested only
  on Windows (above), whose `test-all` runs each of them there. So in every other project a fault
  that only an older Python shows on Windows (a child started with a fresh `env` dict on 3.10, say)
  passes the local gate. To prove a fix for one, run the suite on the host under that interpreter
  by hand.
- The checkout must lie below `local_share_root`, or the stage stops with
  `Windows gate could not run: <path> is not below windows.local_share_root (<root>)` (exit 2),
  after the Linux stages already rewrote the tree. Put a worktree you gate inside the share (the
  repo's own `.claude/worktrees/`), not in a home or temp directory. A linked worktree's `.git` is a
  FILE naming the common git dir by its path on THIS machine, which git on Windows cannot follow
  (`gitfile does not point to a valid repository`), so a test that runs git fails on the Windows
  stage only. Gate such a repo from the main checkout, or create the worktree with
  `git worktree add --relative-paths` (git 2.48 and later; it sets `extensions.relativeWorktrees`
  in the shared config, which the Windows host's git must also support).
- A host that stops answering mid-run ends the stage with `Windows gate could not run on <host>:
  ssh exited 255 without a verdict from the agent`, followed by ssh's last line (such as
  `Timeout, server <host> not responding`): a lost connection, not a test result. Check that the
  host answers again (and that no `python.exe` from the aborted run is left on it), then re-run.
- **Stopping a gate here does not stop its Windows stage.** Ctrl-C or a kill ends the local ssh,
  not the agent it started, so the pytest on the Windows host can run on with all its workers and
  slow the next run. Find it there by the project's venv path in its command line, end that tree,
  and check that none is left.
- To prove ONE Windows-only test ran there rather than skipped: `make test-windows ARGS=--human`.
  Text mode runs pytest with `[tool.scripts.test] pytest-verbosity` (`-v` by default), so each node
  id prints with `PASSED` or `SKIPPED`; require the test's node id with `PASSED`. JSON mode runs
  `-q` and keeps no per-test line, so a green JSON run cannot show it.

### Executables (`make build-exe`, and `make release` attaching them)

A `[tool.bmk.nuitka]` table in `pyproject.toml` asks for standalone executables compiled with Nuitka;
`make release` then builds every target before it pushes anything and, after creating the GitHub
release, uploads them plus a `SHA256SUMS` file. `make build-exe` builds them without a release.

```toml
[tool.bmk.nuitka]
targets = ["windows-x86_64", "linux-x86_64-manylinux", "linux-x86_64-debian"]
form = "onefile"            # optional (default), or "folder"
entry = "mytool"            # optional, a [project.scripts] name; default the first one
nuitka-args = []            # optional, extra Nuitka flags; what is refused is listed below
include-package-data = true # optional (default): ship the entry package's data files
```

- bmk adds `--include-package-data=<top-level package of the entry point>` to every build, so a
  CLI that reads its own `defaultconfig.toml` runs compiled (without it the compile succeeds and
  the binary dies on start). `include-package-data = false` turns it off; a `nuitka-args` entry
  naming that package, with or without a `:pattern`, replaces bmk's flag.
- `nuitka-args`, the table's and an `executables` item's, take flags only, a flag's value written
  as `--name=value`: at most 256, none empty. Refused, since bmk sets them: `--mode`,
  `--onefile`, `--standalone`, `--output-dir`, `--output-filename` (or `-o`), `--main`,
  `--script-name` and `--main-entry-point`, also abbreviated as Nuitka reads them (`--output-fi`);
  and a bare word or `--`, which Nuitka would read as the file to compile, so
  `["--include-package-data", "mytool"]` is refused and `["--include-package-data=mytool"]` is not.
- `form = "folder"` builds a folder with the program and its libraries in place of a single file,
  for every executable of the table (needs a bmk whose CHANGELOG lists it; an older one refuses the
  key, exit 78). It comes out as one archive holding one folder: `mytool-1.2.3-windows-x86_64.zip`
  starts with `mytool-1.2.3\mytool.exe`, `mytool-1.2.3-linux-x86_64-glibc2.28.tar.gz` with
  `mytool-1.2.3/mytool.bin`. Take it when the start time of a onefile program matters (that one
  unpacks itself to a temporary folder at each start). The `.bin` is needed: Nuitka stops with
  `data file to be placed in distribution as 'mytool' conflicts with executable 'mytool'` when a
  Linux program is named like the package whose data files it ships. `--output-folder-name` is then
  refused in `nuitka-args` too, and a version may have at most 98 characters.
- Building by hand with `python -m nuitka --mode=standalone`: keep no launcher script named after
  the package in the launcher's folder. Nuitka takes that file for the package and stops with
  `'<pkg>' is a module not a package, cannot have package data`. On Linux, name the program
  `--output-filename=<name>.bin` too: named like the package, it runs into the data file conflict
  above.
- Several executables from one project (a console and a window program, like `python.exe` and
  `pythonw.exe`) go under `executables` instead of `entry` (the two together are refused):

  ```toml
  [tool.bmk.nuitka]
  targets = ["windows-x86_64"]
  nuitka-args = ["--enable-plugin=tk-inter"]   # every executable
  executables = [
      { entry = "mytool" },
      { entry = "mytoolw", nuitka-args = ["--windows-console-mode=disable"] },
  ]
  ```

  Each is built for every target, named after its entry (`mytoolw-1.2.3-windows-x86_64.exe`) and
  cached apart; `make release` attaches all of them, in one `release.json` and one `SHA256SUMS`.
  An item's `nuitka-args` come after the table's. An unknown item key, an entry listed twice (also
  when the two differ only in case) and an empty list are refused. `ARGS="--entry mytoolw"` builds
  that one alone, with its own arguments. The `build-exe` JSON adds `entries` (every executable the
  run set out to build) and an `entry` on each asset and failure. Every build runs the executable
  once with `--version`, so a window program must exit 0 on `--version` without a console.
- That `--version` run is the first time the compiled program imports its dependencies, and it
  catches what the compile does not:
  - A build carries a package's metadata only when Nuitka sees it asked for, so a
    dependency that reads its own version on import (`importlib.metadata.version()`,
    `Distribution.from_name()`) can die with `PackageNotFoundError`. Add one
    `--include-distribution-metadata=<distribution name>` per such package to `nuitka-args`;
    before the first build, grep the runtime dependencies in the venv's site-packages for
    `metadata.version(` and `Distribution.from_name(`.
  - Nuitka follows an import only when it is a literal `import` statement. A lazy import through
    `importlib.import_module()` or `__import__()` with a name taken from a table or a variable (a
    PEP 562 `__getattr__` lazy export) is invisible to it: the compile succeeds and the program
    dies with `ModuleNotFoundError` at first use. In your own code write the literal statement
    inside the function; for a dependency, `--include-package=<package>` is the workaround until
    that library ships the literal form.
- An executable's name (its `[project.scripts]` key) names its files, so it must be a plain file
  name: a letter or digit first, then only letters, digits and `. _ + -`, at most 64 characters.
  Any other name is refused before anything builds, exit 78, from `entry`, an `executables` item,
  `ARGS="--entry NAME"` and the first `[project.scripts]` name alike. The version goes into the
  file names too: one with an epoch (`1!2.0`) or over 105 characters (98 with
  `form = "folder"`) is refused before anything builds, exit 22.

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
  cached, so the same commit builds again in seconds. The cache keeps the 4 working trees used
  last, each with all its entries (one per executable and per `[nuitka]` settings); the tree a
  run just built is one of the 4 and is never pruned, and a build copied from the cache counts as
  use.
- `make build-exe TARGET=linux-x86_64-debian-bookworm` (bmk: `bmk build-exe --target ...`, which
  repeats) builds only the named targets, listed in the table or not, from the working tree as it
  is; a project without the table can test-build this way too (the executable runs the first
  `[project.scripts]` entry, or `ARGS="--entry NAME"`). Output goes to `dist/exe`, or
  `ARGS="--out DIR"`; `ARGS=--human` streams the build logs. `bmk build-exe --list-targets` shows
  every target form and whether this machine can build it.
- Exit codes: 0 every target built, 1 a target failed (its last log lines are in the output), 2 it
  cannot build here (no docker or uv, no `[windows]` host, no classifier for the build Python, an
  aarch64 target), 22 a `[project].version` bmk would not release or a file name cannot carry, 78
  a bad target name, executable name or any other value of the table refused above (a refused
  `nuitka-args` flag, a duplicate entry), before anything builds.
  A project with no table and no `TARGET` also exits 78 (`no targets`), so never call `build-exe`
  from another pipeline of a project that may lack the table.
  Through `make` every failure reads 2, so run `bmk build-exe` when the code matters.
- `make release` on such a project also needs a server for the release entry (`gh` for GitHub, a
  usable `[gitea.<host>]` table for a Gitea; `release-and-push.md`), a clean tree (untracked files
  count) and the `test-all` pass; one failed target stops it before anything is pushed. When the
  upload fails after the tag is pushed, release exits 1: run `make release` again, it takes the
  executables from the cache and uploads them.
