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
include-package-data = true # optional (default): ship the entry package's data files
```

- bmk adds `--include-package-data=<top-level package of the entry point>` to every build, so a
  CLI that reads its own `defaultconfig.toml` runs compiled (without it the compile succeeds and
  the binary dies on start). `include-package-data = false` turns it off; a `nuitka-args` entry
  naming that package, with or without a `:pattern`, replaces bmk's flag.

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
