# Tools and Scripts

## Tools

Tools are Python packages that provide command-line interfaces. uv has specialized support for easily invoking and installing tools. For configuring tool storage directories, see `10-configuration.md`.

### The `uv tool` Interface

uv includes a dedicated interface for interacting with tools. Tools can be invoked without installation using `uv tool run`, in which case their dependencies are installed in a temporary virtual environment isolated from the current project.

Because it is very common to run tools without installing them, a `uvx` alias is provided for `uv tool run` -- the two commands are exactly equivalent. For brevity, the documentation will mostly refer to `uvx` instead of `uv tool run`.

Tools can also be installed with `uv tool install`, in which case their executables are available on the `PATH` -- an isolated virtual environment is still used, but it is not removed when the command completes.

### Running Tools

The `uvx` command invokes a tool without installing it.

For example, to run `ruff`:

```console
$ uvx ruff
```

Arguments can be provided after the tool name:

```console
$ uvx pycowsay hello from uv

  -------------
< hello from uv >
  -------------
   \   ^__^
    \  (oo)\_______
       (__)\       )\/\
           ||----w |
           ||     ||

```

Tools are installed into temporary, isolated environments when using `uvx`.

**Note:** If you are running a tool in a _project_ and the tool requires that your project is installed, e.g., when using `pytest` or `mypy`, you'll want to use `uv run` instead of `uvx`. Otherwise, the tool will be run in a virtual environment that is isolated from your project. If your project has a flat structure, e.g., instead of using a `src` directory for modules, the project itself does not need to be installed and `uvx` is fine. In this case, using `uv run` is only beneficial if you want to pin the version of the tool in the project's dependencies.

### Execution vs Installation

In most cases, executing a tool with `uvx` is more appropriate than installing the tool. Installing the tool is useful if you need the tool to be available to other programs on your system, e.g., if some script you do not control requires the tool, or if you are in a Docker image and want to make the tool available to users.

### Commands with Different Package Names

When `uvx ruff` is invoked, uv installs the `ruff` package which provides the `ruff` command. However, sometimes the package and command names differ.

The `--from` option can be used to invoke a command from a specific package, e.g., `http` which is provided by `httpie`:

```console
$ uvx --from httpie http
```

### Requesting Specific Versions

To run a tool at a specific version, use `command@<version>`:

```console
$ uvx ruff@0.3.0 check
```

To run a tool at the latest version, use `command@latest`:

```console
$ uvx ruff@latest check
```

The `--from` option can also be used to specify package versions:

```console
$ uvx --from 'ruff==0.3.0' ruff check
```

Or, to constrain to a range of versions:

```console
$ uvx --from 'ruff>0.2.0,<0.3.0' ruff check
```

Note the `@` syntax cannot be used for anything other than an exact version.

### A Supply-Chain Cooldown for `uvx` and `uv tool`

Put `--exclude-newer` BEFORE the package spec. Everything after the spec belongs to the tool, so
`uvx pkg@latest --exclude-newer "14 days"` hands the option to the tool: one that rejects it fails
loudly, but one that tolerates unknown arguments runs unprotected and looks as if it worked.

```console
$ uvx --exclude-newer "14 days" ruff@latest check
$ uv tool install --exclude-newer "14 days" ruff@latest
```

- `@latest` then means the newest release the cutoff admits, not the newest overall, and the
  cutoff covers transitive dependencies too (`--from boto3@latest` holds `botocore` back as well).
  Pinning a version younger than the cutoff fails with a hint naming the cutoff and
  `exclude-newer-package`.
- `UV_EXCLUDE_NEWER="14 days"` and `exclude-newer = "14 days"` in the user `uv.toml` apply to
  `uvx` as well, so a cooldown can be set once instead of on every line.
- `uv tool install` stores the cooldown in the tool receipt as `exclude-newer-span` (`"P14D"` for
  14 days), and `uv tool upgrade` keeps it. A reinstall with `uv tool install pkg@latest`
  WITHOUT the flag installs the newest release and drops the stored cutoff, so repeat the flag on
  every reinstall.
- Verify that the cooldown took effect: print the tool's version, for example
  `uvx --exclude-newer "14 days" ruff@latest --version`, and compare it with the newest release on
  PyPI and with the newest one older than the cutoff; for an installed tool, also read
  `exclude-newer-span` in `<uv tool dir>/<tool>/uv-receipt.toml`. Measured on uv 0.13.0.
- The INSTALLED package's own `[tool.uv]` settings do not apply. `uv tool install --from
  git+<repo>@<tag>` (and `--from <local path>`) ignores the `exclude-newer` the
  package's `pyproject.toml` declares under `[tool.uv]`: its dependencies resolve to the
  newest releases and the receipt records no cutoff. Pass the cooldown and any per-package
  exemptions on the install line, or set them in the user `uv.toml` or `UV_EXCLUDE_NEWER`.
- The install cutoff also governs `build-system.requires` when uv builds the package. A cutoff
  LONGER than the one the project develops under fails as soon as the project raised a floor
  inside the gap, a build-backend floor included (`hatchling>=X` where X is younger than the
  cutoff: "No solution found when resolving: `hatchling>=X`", with a hint naming
  `exclude-newer-package`). Keep the project's own cooldown at least as long as the one its
  installs use, or exempt that package on the install line.
- Exempt a package on the same line with `--exclude-newer-package <name>=false` (repeat it per
  package). `uv tool install`, `uv tool upgrade` and `uvx` all take it, and an install stores it in
  the receipt as `exclude-newer-package = { <name> = false }`.
- A tool installed WITHOUT a cooldown takes one from `uv tool upgrade --exclude-newer "7 days"
  [--exclude-newer-package <name>=false ...] <tool>` only when that upgrade changes the
  environment (a new release, or a Python move as below): the receipt then gains `exclude-newer`,
  `exclude-newer-span` and the exemptions. An upgrade that prints `Nothing to upgrade` leaves the
  receipt as it was, so retrofit with `uv tool install --force` and the full flag set, then read
  the receipt. Measured on uv 0.13.0.
- The cutoff filters index uploads by their upload time; a Git dependency has none and is not held
  back (two git dependencies with commits 3 and 5 days old installed under a 7-day cutoff).
- Prove an install line with a scratch install BEFORE the deploy: the same flags, a throwaway
  `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR`, and `--no-cache`. A cached build of the same commit skips
  resolving `build-system.requires`, so without `--no-cache` the floor gap above stays hidden until
  a host with a cold cache installs it. Measured on uv 0.13.0.

**Gotcha: a system-wide tool still links to the installer's own Python (measured on uv 0.13.0).**
`UV_TOOL_DIR=/opt/...` moves the tool venv, not the interpreter: the venv links to a uv-managed
Python under the installing user's `UV_PYTHON_INSTALL_DIR` (default `~/.local/share/uv/python`), so
a tool installed as root fails for everyone else with `bad interpreter: Permission denied`, because
`/root` is 0700. Set `UV_PYTHON_INSTALL_DIR` to a world-readable directory (`/opt/uv/python`) and
pass `--managed-python`; without the flag an empty install dir silently falls back to a Python
already on the machine.

### Requesting Extras

The `--from` option can be used to run a tool with extras:

```console
$ uvx --from 'mypy[faster-cache,reports]' mypy --xml-report mypy_report
```

This can also be combined with version selection:

```console
$ uvx --from 'mypy[faster-cache,reports]==1.13.0' mypy --xml-report mypy_report
```

### Requesting Different Sources

The `--from` option can also be used to install from alternative sources.

For example, to pull from git:

```console
$ uvx --from git+https://github.com/httpie/cli httpie
```

You can also pull the latest commit from a specific named branch:

```console
$ uvx --from git+https://github.com/httpie/cli@master httpie
```

Or pull a specific tag:

```console
$ uvx --from git+https://github.com/httpie/cli@3.2.4 httpie
```

Or even a specific commit:

```console
$ uvx --from git+https://github.com/httpie/cli@2843b87 httpie
```

Or with [Git LFS](https://git-lfs.com) support:

```console
$ uvx --lfs --from git+https://github.com/astral-sh/lfs-cowsay lfs-cowsay
```

### Including Additional Dependencies

Additional packages can be included during tool execution:

```console
$ uvx --with mkdocs-material mkdocs --help
```

And, during tool installation:

```console
$ uv tool install --with mkdocs-material mkdocs
```

The `--with` option can be provided multiple times to include additional packages.

The `--with` option supports package specifications, so a specific version can be requested:

```console
$ uvx --with <extra-package>==<version> <tool-package>
```

The `-w` shorthand can be used in place of the `--with` option:

```console
$ uvx -w <extra-package> <tool-package>
```

If the requested version conflicts with the requirements of the tool package, package resolution will fail and the command will error.

**`uvx --with . --from <tool>` checks a BUILT copy of your package, not your working tree.** uv
builds the local directory into the tool's environment and rebuilds it only when its
`pyproject.toml`, `setup.py` or `setup.cfg` changes, or a `src` directory appears or disappears
(`10-configuration.md`, Dynamic metadata). An edit under `src/` after the first build stays
invisible, so an analyser run this way (an import linter, a type or architecture checker) keeps
reporting a defect you already removed, at a line that may now hold something else. Clearing the
analyser's own cache does not help, and `--refresh` has been observed not to rebuild the copy
either (uv version not recorded). Run an analyser of your own code from the project venv instead
(`.venv/bin/lint-imports`, or `uv run <tool>` with the tool in a dev group), where the package is
installed editable and the tool reads `src/` directly.

When a checker insists on a violation the source provably lacks (grep the file, read the cited
line), suspect what the tool is reading before you suspect the code, since nothing in its output
says which copy it read. Prove the loop both ways before believing either verdict: plant the
defect and require RED, remove it and require GREEN, clearing the tool's caches in between. A
violation still reported after the removal means the tool reads something other than your tree.

### Installing Tools

If a tool is used often, it is useful to install it to a persistent environment and add it to the `PATH` instead of invoking `uvx` repeatedly.

To install `ruff`:

```console
$ uv tool install ruff
```

When a tool is installed, its executables are placed in a `bin` directory in the `PATH` which allows the tool to be run without uv. If it's not on the `PATH`, a warning will be displayed and `uv tool update-shell` can be used to add it to the `PATH`.

After installing `ruff`, it should be available:

```console
$ ruff --version
```

Unlike `uv pip install`, installing a tool does not make its modules available in the current environment. For example, the following command will fail:

```console
$ python -c "import ruff"
```

This isolation is important for reducing interactions and conflicts between dependencies of tools, scripts, and projects.

Unlike `uvx`, `uv tool install` operates on a _package_ and will install all executables provided by the tool.

For example, the following will install the `http`, `https`, and `httpie` executables:

```console
$ uv tool install httpie
```

Additionally, package versions can be included without `--from`:

```console
$ uv tool install 'httpie>0.1.0'
```

And, similarly, for package sources:

```console
$ uv tool install git+https://github.com/httpie/cli
```

Or package sources with [Git LFS](https://git-lfs.com):

```console
$ uv tool install --lfs git+https://github.com/astral-sh/lfs-cowsay
```

**With `--from`, the positional argument is the PACKAGE name, unlike `uvx` (measured on uv
0.13.0).** `uv tool install --from <source> <name>` requires `<name>` to be the package that
`<source>` builds, normalised (dashes and underscores both match, so `my-tool-lib` and
`my_tool_lib` name the same package), never a console-command name. A package `my-tool-lib` that
provides the command `mytool` fails the command-name form with exit 2:

```console
$ uv tool install --from "$PWD" mytool
error: Package name (`my-tool-lib`) provided with `--from` does not match install request (`mytool`)
```

`uvx --from <pkg> <command>` takes the COMMAND in that position, which is where the wrong habit
comes from: a `uv tool install` line modelled on a `uvx` line above it breaks. The same holds for a
git source (`--from "git+https://github.com/example/my_tool_lib" my-tool-lib`). No test runs a
README's install line, so run it yourself before shipping it, into a scratch tool dir that leaves
your installed tools alone:

```console
$ T=$(mktemp -d); UV_TOOL_DIR=$T/tools UV_TOOL_BIN_DIR=$T/bin uv tool install --from "$PWD" my-tool-lib
```

Exit 0 plus an `Installed 1 executable: mytool` line (count and names vary) proves it works.
Read that result first, then remove the scratch dir with `rm -rf "$T"`.

### Gotcha: installing a tool from a folder, offline

`uv tool install --offline --no-index --find-links <dir> <pkg>` installs from a folder of wheels.

- It refuses a wheel whose metadata names a dependency by URL, a transitive one too
  (`was included as a URL dependency`). Pass `--overrides <file>` with one `<name>==<version>` line
  for each, the version of its wheel in the folder.
- `pip download --platform win_amd64` on Linux evaluates markers for LINUX, so a dependency with
  `; sys_platform == 'win32'` is skipped without a word: compare the folder with the lock's export
  and fetch the rest by name.
- Python itself: `UV_PYTHON_INSTALL_MIRROR=file:///<dir>`, laid out as `<release date>/<archive>`
  as in the URLs of `uv python list --only-downloads --output-format json`, with a `%2B` in the
  archive name written as `+`.
- Add `--compile-bytecode`, or the first start compiles every module it imports.

### Installing Executables from Additional Packages

When installing a tool, you may want to include executables from additional packages in the same tool environment. This is useful when you have related tools that work together or when you want to install multiple executables that share dependencies.

The `--with-executables-from` option allows you to specify additional packages whose executables should be installed alongside the main tool:

```console
$ uv tool install --with-executables-from <package1>,<package2> <tool-package>
```

For example, to install Ansible along with executables from `ansible-core` and `ansible-lint`:

```console
$ uv tool install --with-executables-from ansible-core,ansible-lint ansible
```

This will install all executables from the `ansible`, `ansible-core`, and `ansible-lint` packages into the same tool environment, making them all available on the `PATH`.

The `--with-executables-from` option can be combined with other installation options:

```console
$ uv tool install --with-executables-from ansible-core --with mkdocs-material ansible
```

Note that `--with-executables-from` differs from `--with` in that:

- `--with` includes additional packages as dependencies but does not install their executables
- `--with-executables-from` includes both the packages as dependencies and installs their executables

### Tool Versions

Unless a specific version is requested, `uv tool install` will install the latest available of the requested tool. `uvx` will use the latest available version of the requested tool _on the first invocation_. After that, `uvx` will use the cached version of the tool unless a different version is requested, the cache is pruned, or the cache is refreshed.

For example, to run a specific version of Ruff:

```console
$ uvx ruff@0.6.0 --version
ruff 0.6.0
```

A subsequent invocation of `uvx` will use the latest, not the cached, version.

```console
$ uvx ruff --version
ruff 0.6.2
```

But, if a new version of Ruff was released, it would not be used unless the cache was refreshed.

To request the latest version of Ruff and refresh the cache, use the `@latest` suffix:

```console
$ uvx ruff@latest --version
0.6.2
```

Once a tool is installed with `uv tool install`, `uvx` will use the installed version by default.

For example, after installing an older version of Ruff:

```console
$ uv tool install ruff==0.5.0
```

The version of `ruff` and `uvx ruff` is the same:

```console
$ ruff --version
ruff 0.5.0
$ uvx ruff --version
ruff 0.5.0
```

However, you can ignore the installed version by requesting the latest version explicitly, e.g.:

```console
$ uvx ruff@latest --version
0.6.2
```

Or, by using the `--isolated` flag, which will avoid refreshing the cache but ignore the installed version:

```console
$ uvx --isolated ruff --version
0.6.2
```

`uv tool install` will also respect the `{package}@{version}` and `{package}@latest` specifiers, as in:

```console
$ uv tool install ruff@latest
$ uv tool install ruff@0.6.0
```

### Upgrading Tools

Tool environments may be upgraded via `uv tool upgrade`, or re-created entirely via subsequent `uv tool install` operations.

To upgrade all packages in a tool environment:

```console
$ uv tool upgrade black
```

To upgrade a single package in a tool environment:

```console
$ uv tool upgrade black --upgrade-package click
```

Tool upgrades will respect the version constraints provided when installing the tool. For example, `uv tool install black >=23,<24` followed by `uv tool upgrade black` will upgrade Black to the latest version in the range `>=23,<24`.

To instead replace the version constraints, reinstall the tool with `uv tool install`:

```console
$ uv tool install black>=24
```

Similarly, tool upgrades will retain the settings provided when installing the tool. For example, `uv tool install black --prerelease allow` followed by `uv tool upgrade black` will retain the `--prerelease allow` setting.

**Note:** Tool upgrades will reinstall the tool executables, even if they have not changed.

To upgrade all tools:

```console
$ uv tool upgrade --all
```

To reinstall packages during upgrade, use the `--reinstall` and `--reinstall-package` options.

To reinstall all packages in a tool environment:

```console
$ uv tool upgrade black --reinstall
```

To reinstall a single package in a tool environment:

```console
$ uv tool upgrade black --reinstall-package click
```

**An exact pin holds an installed tool where it is; move it with `install @latest`.** After
`uv tool install pkg==X`, `uv tool upgrade pkg` and `uv tool upgrade --all` print
`Nothing to upgrade` with a hint that `pkg` "is pinned to `X`", and exit 0, so an updater that
runs them never moves the tool and never fails. To keep a tool on the newest release, run
`uv tool install pkg@latest` (no `--force` needed): it installs the newest release and records an
unpinned requirement (`requirements = [{ name = "pkg" }]` in `uv-receipt.toml`), after which
`uv tool upgrade pkg` moves it too; `uv tool install pkg==X` moves it back the same way. A bare
`uv tool install pkg` over a pinned install unpins the receipt but keeps the old version.
Measured on uv 0.13.15, as are the two points below.

- A failed install leaves the installed version and the receipt as they were, and its exit code
  varies (1 for a version that does not exist, 2 for an unreachable index): treat any non-zero
  as a failed update. A successful run exits 0 whether or not it changed the version, so read
  the installed version after every run (`uv tool list` prints a `pkg v<version>` line) instead of
  assuming it.
- An `install` line without `--exclude-newer` drops a stored cooldown, so repeat it on every
  line (see "A Supply-Chain Cooldown for `uvx` and `uv tool`" above).

**An upgrade replaces the files under every process that runs from the tool.** A service started
from the installation keeps its old code in memory while its templates, data files and late imports
are read from the new release, or are gone (measured on uv 0.14.0: a running tool got
`FileNotFoundError` for its own data file after `uv tool install` of the next version). Restart
every service that shares the installation right after the upgrade. To try a release beside the
running one, install it with its own `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR`.

### Tool Environments

When running a tool with `uvx`, a virtual environment is stored in the uv cache directory and is treated as disposable, i.e., if you run `uv cache clean` the environment will be deleted. (That is the whole-cache clean; a per-package `uv cache clean <pkg>` has been observed to leave the environment in place, and a clean waits while a `uvx`-launched process runs; see `10-configuration.md`, Dependency caching.) The environment is only cached to reduce the overhead of repeated invocations. If the environment is removed, a new one will be created automatically.

When installing a tool with `uv tool install`, a virtual environment is created in the uv tools directory. The environment will not be removed unless the tool is uninstalled. If the environment is manually deleted, the tool will fail to run.

**Important:** Tool environments are _not_ intended to be mutated directly. It is strongly recommended never to mutate a tool environment manually, e.g., with a `pip` operation.

### Python Versions

Each tool environment is linked to a specific Python version. This uses the same Python version discovery logic as other virtual environments created by uv, but will ignore non-global Python version requests like `.python-version` files and the `requires-python` value from a `pyproject.toml`.

The `--python` option can be used to request a specific version.

For example, to request a specific Python version when running a tool:

```console
$ uvx --python 3.10 ruff
```

Or, when installing a tool:

```console
$ uv tool install --python 3.10 ruff
```

Or, when upgrading a tool:

```console
$ uv tool upgrade --python 3.10 ruff
```

If the Python version used by a tool is _uninstalled_, the tool environment will be broken and the tool may be unusable.

**Moving an installed tool to a newer Python (measured on uv 0.13.0).** A plain `uv tool upgrade
<tool>` keeps the tool on the Python it was installed with, so after the package raises its
`requires-python` past that version the upgrade fails and the tool stays on the old release.
`uv tool upgrade --python 3.15 --managed-python <tool>` recreates the environment on a uv-managed
3.15 (downloading it if needed) and prints
``Upgraded tool environment for `<tool>` to Python 3.15``; a second run prints
`Nothing to upgrade` in about 0.2 s, and a later plain upgrade keeps 3.15. That makes it safe in a
launcher that runs on every start: it repairs a tool left on an older Python and costs almost
nothing otherwise. Add the tool's cooldown flags to the same line.

### Tool Executables

Tool executables include all console entry points, script entry points, and binary scripts provided by a Python package. Tool executables are symlinked into the executable directory on Unix and copied on Windows.

**Note:** Executables provided by dependencies of tool packages are not installed.

The executable directory must be in the `PATH` variable for tool executables to be available from the shell. If it is not in the `PATH`, a warning will be displayed. The `uv tool update-shell` command can be used to add the executable directory to the `PATH` in common shell configuration files.

#### Overwriting Executables

Installation of tools will not overwrite executables in the executable directory that were not previously installed by uv. For example, if `pipx` has been used to install a tool, `uv tool install` will fail. The `--force` flag can be used to override this behavior.

### Legacy Windows Scripts

Tools also support running [legacy setuptools scripts](https://packaging.python.org/en/latest/guides/distributing-packages-using-setuptools/#scripts). These scripts are available via `$(uv tool dir)\<tool-name>\Scripts` when installed.

Currently only legacy scripts with the `.ps1`, `.cmd`, and `.bat` extensions are supported.

For example, below is an example running a Command Prompt script:

```console
$ uv tool run --from nuitka==2.6.7 nuitka.cmd --version
```

In addition, you don't need to specify the extension. `uvx` will automatically look for files ending in `.ps1`, `.cmd`, and `.bat` in that order of execution on your behalf:

```console
$ uv tool run --from nuitka==2.6.7 nuitka --version
```

### Relationship to `uv run`

The invocation `uv tool run <name>` (or `uvx <name>`) is nearly equivalent to:

```console
$ uv run --no-project --with <name> -- <name>
```

However, there are a couple notable differences when using uv's tool interface:

- The `--with` option is not needed -- the required package is inferred from the command name.
- The temporary environment is cached in a dedicated location.
- The `--no-project` flag is not needed -- tools are always run isolated from the project.
- If a tool is already installed, `uv tool run` will use the installed version but `uv run` will not.

If the tool should not be isolated from the project, e.g., when running `pytest` or `mypy`, then `uv run` should be used instead of `uv tool run`. For details on running commands within projects, see `02-projects.md`.

### Gotcha: `uv run` raises the open-files limit

`uv run` starts its command with the soft limit on open files raised to the hard limit (measured on
uv 0.14.0, Linux: 1024 in the shell, 524288 in the child). A program that leaks descriptors, or
uses `select()` on a high one, therefore behaves differently under `uv run` than as a service with
the default soft limit. To test under the service's limit, set it inside:
`uv run -- prlimit --nofile=1024:524288 <command>`.

## Scripts

A Python script is a file intended for standalone execution, e.g., with `python <script>.py`. Using uv to execute scripts ensures that script dependencies are managed without manually managing environments.

**Note:** If you are not familiar with Python environments: every Python installation has an environment that packages can be installed in. Typically, creating [virtual environments](https://docs.python.org/3/library/venv.html) is recommended to isolate packages required by each script. uv automatically manages virtual environments for you and prefers a declarative approach to dependencies.

### Running a Script Without Dependencies

If your script has no dependencies, you can execute it with `uv run`:

```python
# example.py
print("Hello world")
```

```console
$ uv run example.py
Hello world
```

Similarly, if your script depends on a module in the standard library, there's nothing more to do:

```python
# example.py
import os

print(os.path.expanduser("~"))
```

```console
$ uv run example.py
/Users/astral
```

Arguments may be provided to the script:

```python
# example.py
import sys

print(" ".join(sys.argv[1:]))
```

```console
$ uv run example.py test
test

$ uv run example.py hello world!
hello world!
```

Additionally, your script can be read directly from stdin:

```console
$ echo 'print("hello world!")' | uv run -
```

Or, if your shell supports [here-documents](https://en.wikipedia.org/wiki/Here_document):

```bash
uv run - <<EOF
print("hello world!")
EOF
```

Note that if you use `uv run` in a _project_, i.e., a directory with a `pyproject.toml`, it will install the current project before running the script. If your script does not depend on the project, use the `--no-project` flag to skip this:

```console
$ # Note: the `--no-project` flag must be provided _before_ the script name.
$ uv run --no-project example.py
```

### Running a Script with Dependencies

When your script requires other packages, they must be installed into the environment that the script runs in. uv prefers to create these environments on-demand instead of using a long-lived virtual environment with manually managed dependencies. This requires explicit declaration of dependencies that are required for the script. Generally, it's recommended to use a project or inline metadata to declare dependencies, but uv supports requesting dependencies per invocation as well.

For example, the following script requires `rich`.

```python
# example.py
import time
from rich.progress import track

for i in track(range(20), description="For example:"):
    time.sleep(0.05)
```

If executed without specifying a dependency, this script will fail:

```console
$ uv run --no-project example.py
Traceback (most recent call last):
  File "/Users/astral/example.py", line 2, in <module>
    from rich.progress import track
ModuleNotFoundError: No module named 'rich'
```

Request the dependency using the `--with` option:

```console
$ uv run --with rich example.py
For example: ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100% 0:00:01
```

Constraints can be added to the requested dependency if specific versions are needed:

```console
$ uv run --with 'rich>12,<13' example.py
```

Multiple dependencies can be requested by repeating with `--with` option.

Note that if `uv run` is used in a _project_, these dependencies will be included _in addition_ to the project's dependencies. To opt-out of this behavior, use the `--no-project` flag.

### Creating a Python Script

Python recently added a standard format for [inline script metadata](https://packaging.python.org/en/latest/specifications/inline-script-metadata/#inline-script-metadata) (PEP 723). It allows for selecting Python versions and defining dependencies. Use `uv init --script` to initialize scripts with the inline metadata:

```console
$ uv init --script example.py --python 3.12
```

### Declaring Script Dependencies

The inline metadata format allows the dependencies for a script to be declared in the script itself.

uv supports adding and updating inline script metadata for you. Use `uv add --script` to declare the dependencies for the script:

```console
$ uv add --script example.py 'requests<3' 'rich'
```

This will add a `script` section at the top of the script declaring the dependencies using TOML:

```python
# example.py
# /// script
# dependencies = [
#   "requests<3",
#   "rich",
# ]
# ///

import requests
from rich.pretty import pprint

resp = requests.get("https://peps.python.org/api/peps.json")
data = resp.json()
pprint([(k, v["title"]) for k, v in data.items()][:10])
```

uv will automatically create an environment with the dependencies necessary to run the script, e.g.:

```console
$ uv run example.py
[
│   ('1', 'PEP Purpose and Guidelines'),
│   ('2', 'Procedure for Adding New Modules'),
│   ('3', 'Guidelines for Handling Bug Reports'),
│   ('4', 'Deprecation of Standard Modules'),
│   ('5', 'Guidelines for Language Evolution'),
│   ('6', 'Bug Fix Releases'),
│   ('7', 'Style Guide for C Code'),
│   ('8', 'Style Guide for Python Code'),
│   ('9', 'Sample Plaintext PEP Template'),
│   ('10', 'Voting Guidelines')
]
```

**Important:** When using inline script metadata, even if `uv run` is used in a _project_, the project's dependencies will be ignored. The `--no-project` flag is not required.

uv also respects Python version requirements:

```python
# example.py
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///

# Use some syntax added in Python 3.12
type Point = tuple[float, float]
print(Point)
```

**Note:** The `dependencies` field must be provided even if empty.

`uv run` will search for and use the required Python version. The Python version will download if it is not installed.

### Using a Shebang to Create an Executable File

A shebang can be added to make a script executable without using `uv run` -- this makes it easy to run scripts that are on your `PATH` or in the current folder.

For example, create a file called `greet` with the following contents:

```python
#!/usr/bin/env -S uv run --script

print("Hello, world!")
```

Ensure that your script is executable, e.g., with `chmod +x greet`, then run the script:

```console
$ ./greet
Hello, world!
```

Declaration of dependencies is also supported in this context, for example:

```python
#!/usr/bin/env -S uv run --script
#
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///

import httpx

print(httpx.get("https://example.com"))
```

### Using Alternative Package Indexes

If you wish to use an alternative package index to resolve dependencies, you can provide the index with the `--index` option:

```console
$ uv add --index "https://example.com/simple" --script example.py 'requests<3' 'rich'
```

This will include the package data in the inline metadata:

```python
# [[tool.uv.index]]
# url = "https://example.com/simple"
```

### Locking Dependencies

uv supports locking dependencies for PEP 723 scripts using the `uv.lock` file format. Unlike with projects, scripts must be explicitly locked using `uv lock`:

```console
$ uv lock --script example.py
```

Running `uv lock --script` will create a `.lock` file adjacent to the script (e.g., `example.py.lock`).

Once locked, subsequent operations like `uv run --script`, `uv add --script`, `uv export --script`, and `uv tree --script` will reuse the locked dependencies, updating the lockfile if necessary.

If no such lockfile is present, commands like `uv export --script` will still function as expected, but will not create a lockfile.

### Improving Reproducibility

In addition to locking dependencies, uv supports an `exclude-newer` field in the `tool.uv` section of inline script metadata to limit uv to only considering distributions released before a specific date. This is useful for improving the reproducibility of your script when run at a later point in time.

The date should be specified as an [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339.html) timestamp (e.g., `2006-12-02T02:07:43Z`).

```python
# example.py
# /// script
# dependencies = [
#   "requests",
# ]
# [tool.uv]
# exclude-newer = "2023-10-16T00:00:00Z"
# ///

import requests

print(requests.__version__)
```

### Using Different Python Versions

uv allows arbitrary Python versions to be requested on each script invocation. For details on how uv discovers and manages Python versions, see `06-python-versions.md`. For example:

```python
# example.py
import sys

print(".".join(map(str, sys.version_info[:3])))
```

```console
$ # Use the default Python version, may differ on your machine
$ uv run example.py
3.12.6
```

```console
$ # Use a specific Python version
$ uv run --python 3.10 example.py
3.10.15
```

### Using GUI Scripts

On Windows, `uv` will run your script ending with `.pyw` extension using `pythonw`:

```python
# example.pyw
from tkinter import Tk, ttk

root = Tk()
root.title("uv")
frm = ttk.Frame(root, padding=10)
frm.grid()
ttk.Label(frm, text="Hello World").grid(column=0, row=0)
root.mainloop()
```

```console
PS> uv run example.pyw
```

Similarly, it works with dependencies as well:

```python
# example_pyqt.pyw
import sys
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QGridLayout

app = QApplication(sys.argv)
widget = QWidget()
grid = QGridLayout()

text_label = QLabel()
text_label.setText("Hello World!")
grid.addWidget(text_label)

widget.setLayout(grid)
widget.setGeometry(100, 100, 200, 50)
widget.setWindowTitle("uv")
widget.show()
sys.exit(app.exec_())
```

```console
PS> uv run --with PyQt5 example_pyqt.pyw
```

## See Also

- `02-projects.md` - Project creation, running commands, syncing environments
- `04-dependencies.md` - Dependency management and lockfiles
- `06-python-versions.md` - Python version management and discovery
- `10-configuration.md` - Configuration files, tool storage directories
