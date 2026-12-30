# Python Version Management

A Python version is composed of a Python interpreter (i.e. the `python` executable), the standard library, and other supporting files.

## Managed and System Python Installations

Since it is common for a system to have an existing Python installation, uv supports discovering Python versions. However, uv also supports installing Python versions itself. To distinguish between these two types of Python installations, uv refers to Python versions it installs as _managed_ Python installations and all other Python installations as _system_ Python installations.

**Note:** uv does not distinguish between Python versions installed by the operating system vs those installed and managed by other tools. For example, if a Python installation is managed with `pyenv`, it would still be considered a _system_ Python version in uv.

If Python is already installed on your system, uv will detect and use it without configuration. However, uv can also install and manage Python versions. uv automatically installs missing Python versions as needed -- you don't need to install Python to get started.

## Installing Python

To install the latest Python version:

```console
$ uv python install
```

**Note:** Python does not publish official distributable binaries. As such, uv uses distributions from the Astral `python-build-standalone` project. See the Managed Python Distributions section below for more details.

Once Python is installed, it will be used by `uv` commands automatically. uv also adds the installed version to your `PATH`:

```console
$ python3.13
```

uv only installs a _versioned_ executable by default. To install `python` and `python3` executables, include the experimental `--default` option:

```console
$ uv python install --default
```

### Installing a specific version

To install a specific Python version:

```console
$ uv python install 3.12
```

To install the latest patch version:

```console
$ uv python install 3.12
```

To install a version that satisfies constraints:

```console
$ uv python install '>=3.8,<3.10'
```

To install multiple versions:

```console
$ uv python install 3.9 3.10 3.11
```

To install a specific implementation:

```console
$ uv python install pypy
```

To install an alternative Python implementation, e.g., PyPy:

```console
$ uv python install pypy@3.10
```

All the Python version request formats are supported except those that are used for requesting local interpreters such as a file path.

By default `uv python install` will verify that a managed Python version is installed or install the latest version. If a `.python-version` file is present, uv will install the Python version listed in the file. A project that requires multiple Python versions may define a `.python-versions` file. If present, uv will install all the Python versions listed in the file.

**Important:** The available Python versions are frozen for each uv release. To install new Python versions, you may need to upgrade uv.

### Reinstalling Python

To reinstall uv-managed Python versions, use `--reinstall`, e.g.:

```console
$ uv python install --reinstall
```

This will reinstall all previously installed Python versions. Improvements are constantly being added to the Python distributions, so reinstalling may resolve bugs even if the Python version does not change.

### Installing Python executables

uv installs Python executables into your `PATH` by default, e.g., on Unix `uv python install 3.12` will install a Python executable into `~/.local/bin`, e.g., as `python3.12`.

**Tip:** If `~/.local/bin` is not in your `PATH`, you can add it with `uv python update-shell`.

To install `python` and `python3` executables, include the experimental `--default` option:

```console
$ uv python install 3.12 --default
```

When installing Python executables, uv will only overwrite an existing executable if it is managed by uv -- e.g., if `~/.local/bin/python3.12` exists already uv will not overwrite it without the `--force` flag.

uv will update executables that it manages. However, it will prefer the latest patch version of each Python minor version by default. For example:

```console
$ uv python install 3.12.7  # Adds `python3.12` to `~/.local/bin`
$ uv python install 3.12.6  # Does not update `python3.12`
$ uv python install 3.12.8  # Updates `python3.12` to point to 3.12.8
```

## Requesting a Version

A specific Python version can be requested with the `--python` flag in most uv commands. For example, when creating a virtual environment:

```console
$ uv venv --python 3.11.6
```

uv will ensure that Python 3.11.6 is available -- downloading and installing it if necessary -- then create the virtual environment with it.

The following Python version request formats are supported:

- `<version>` (e.g., `3`, `3.12`, `3.12.3`)
- `<version-specifier>` (e.g., `>=3.12,<3.13`)
- `<version><short-variant>` (e.g., `3.13t`, `3.12.0d`)
- `<version>+<variant>` (e.g., `3.13+freethreaded`, `3.12.0+debug`, `3.14+gil`)
- `<implementation>` (e.g., `cpython` or `cp`)
- `<implementation>@<version>` (e.g., `cpython@3.12`)
- `<implementation><version>` (e.g., `cpython3.12` or `cp312`)
- `<implementation><version-specifier>` (e.g., `cpython>=3.12,<3.13`)
- `<implementation>-<version>-<os>-<arch>-<libc>` (e.g., `cpython-3.12.3-macos-aarch64-none`)

Additionally, a specific system Python interpreter can be requested with:

- `<executable-path>` (e.g., `/opt/homebrew/bin/python3`)
- `<executable-name>` (e.g., `mypython3`)
- `<install-dir>` (e.g., `/some/environment/`)

By default, uv will automatically download Python versions if they cannot be found on the system. This behavior can be disabled with the `python-downloads` option.

### Python version files

The `.python-version` file can be used to create a default Python version request. uv searches for a `.python-version` file in the working directory and each of its parents. If none is found, uv will check the user-level configuration directory. Any of the request formats described above can be used, though use of a version number is recommended for interoperability with other tools.

A `.python-version` file can be created in the current directory with the `uv python pin` command.

A global `.python-version` file can be created in the user configuration directory with the `uv python pin --global` command.

Discovery of `.python-version` files can be disabled with `--no-config`.

uv will not search for `.python-version` files beyond project or workspace boundaries (except the user configuration directory).

**A `.python-version` that holds a PATH beats a script's `requires-python`.** For
`uv run --script x.py`, a version number in the file that does not satisfy the script's PEP 723
`requires-python` is passed over, but a path to an interpreter is used anyway: uv prints a warning
(`resolved to Python 3.14.8, which is incompatible with the script's Python requirement`) and runs
the script on it. Measured on uv 0.14.0 with the file in the current directory, in the script's own
directory and in that directory's parent. A launcher that needs its version names it on the
command line, which wins over the file:
`uv run --managed-python --python 3.15 --script x.py`.

## Upgrading Python Versions

**Important:** Upgrades are only supported for uv-managed Python versions. Upgrades are not currently supported for PyPy, GraalPy, and Pyodide.

**Note:** Support for upgrading Python patch versions is in _preview_. This means the behavior is experimental and subject to change.

uv allows transparently upgrading Python versions to the latest patch release, e.g., 3.13.4 to 3.13.5. uv does not allow transparently upgrading across minor Python versions, e.g., 3.12 to 3.13, because changing minor versions can affect dependency resolution.

To upgrade a Python version to the latest supported patch release:

```console
$ uv python upgrade 3.12
```

To upgrade all installed Python versions:

```console
$ uv python upgrade
```

After an upgrade, uv will prefer the new version, but will retain the existing version as it may still be used by virtual environments.

Virtual environments using the Python version will be automatically upgraded to the new patch version.

If a virtual environment was created with an explicitly requested patch version, e.g., `uv venv -p 3.10.8`, it will not be transparently upgraded to a new version.

### Gotcha: `install` does not upgrade, and a venv can be stranded off the alias

Three behaviours here bite together. All measured on uv 0.13.0, offline, against an interpreter
store holding one concrete patch; patch-upgrades are a *preview* feature, so re-check after a uv
upgrade rather than trusting this.

**1. `uv python install <minor>` does NOT move an installed minor to a newer patch.** With 3.14.0
installed and 3.14.5 available, it reports `Installed Python 3.14.0` and keeps the old one. Only
`uv python upgrade <minor>` fetches the newer patch. `upgrade` also installs a minor that is
absent, so for "make sure X.Y is present AND current" run both - `install` covers a version you
have just started supporting, `upgrade` covers the patch:

```console
$ uv python install 3.14    # present? (never upgrades; still WRITES to the install dir)
$ uv python upgrade 3.14    # current? (installs if absent, fetches the newer patch if behind)
```

Both cost under 0.1s when already current, and `upgrade` works offline
(`Python 3.14 is already on the latest supported patch release`). That line means the latest patch
THIS uv knows, not the latest released: an older uv prints it while a newer patch is out (uv 0.13.0
stayed on 3.14.8 with 3.14.11 available). No program renews the patch by itself, so to pick up a
security fix run `uv self update`, then `uv python upgrade 3.14`, then restart the services that
run on it.

`install` creates a temporary file in the install directory even when the version is there, so a
user without write access to a shared `UV_PYTHON_INSTALL_DIR` gets `Permission denied` and exit 2
(uv 0.14.0). In a script such a user runs, ask first and install only on a non-zero exit:

```console
$ UV_PYTHON_DOWNLOADS=never uv python find --quiet --system --no-project --managed-python 3.14
```

Read the exit code (`--quiet` prints no path). Without `--system` an active virtual environment
on that minor answers instead of the install directory.

**2. A bare `uv venv` can strand the venv off the upgrade path.** Transparent patch upgrades work
only through the minor-version directory (`.../cpython-3.14-linux-.../bin`, see below). That
directory is created by `uv python install`/`upgrade` **of the minor**. If a box only ever got a
concrete patch install, the minor dir never exists, a bare `uv venv` binds straight to
`cpython-3.14.0-linux-.../bin`, and **that venv will never be upgraded** - it sits on 3.14.0 while
`uv python list` advertises 3.14.5. Seen on a whole fleet at once. Requesting the MINOR
(`uv venv --python 3.14`) binds to the alias and keeps the venv on the upgrade path.

**3. `pyvenv.cfg` cannot say which patch runs, so never read it to decide "is this venv
current".** For a venv bound to the minor alias, uv writes only the minor into `version_info`. A
venv on the alias made by `python -m venv` or an older uv records the full patch it was created
with, written once, which goes stale when the alias moves:

```console
$ uv venv --python 3.12 .venv     # interpreter 3.12.12, through the minor alias
$ grep version_info .venv/pyvenv.cfg
version_info = 3.12               # <- the minor only, no patch
$ uv python upgrade 3.12          # installs 3.12.15, repoints the alias
$ .venv/bin/python -c 'import sys; print(sys.version_info[:3])'
(3, 12, 15)                       # <- reality: uv already upgraded it
```

Ask the interpreter. Trusting the text makes a tool "fix" a venv that is already correct.

### Gotcha: a recreate deletes the interpreter you named by path

When `uv sync` or `uv venv` may recreate an existing venv, request the interpreter as an
implementation-aware MINOR, never as the venv's own `bin/python`:

| Venv interpreter                                                           | Request    |
|----------------------------------------------------------------------------|------------|
| CPython                                                                    | `X.Y`      |
| PyPy (`sys.implementation.name == "pypy"`)                                 | `pypy@X.Y` |
| Free-threaded CPython (`sysconfig.get_config_var("Py_GIL_DISABLED") == 1`) | `X.Yt`     |

uv recreates a venv it judges stale, for example one whose `pyvenv.cfg` records a full patch
(`version_info = 3.10.20`) after the minor alias has moved to a newer patch. A venv made by an
older uv or by `python -m venv` records the full patch; uv 0.13.0 itself writes the minor
(`version_info = 3.10`), so a venv it just made does not reproduce this. It removes the venv
BEFORE it builds the new one. On CPython 3.10 and older the venv's `sys._base_executable` is the
venv's own `bin/python`, so a `--python <venv>/bin/python` request names the file uv just deleted:

```console
$ uv sync --locked --python "$PWD/.venv/bin/python"
Using CPython 3.10.22 interpreter at: .venv/bin/python
Removed virtual environment at: .venv
Creating virtual environment at: .venv
error: failed to canonicalize path `/path/to/project/.venv/bin/python`: No such file or directory (os error 2)
```

Exit 2, and `.venv` is left an empty directory. On 3.11 and newer `sys._base_executable` points at
the store interpreter, so the same path request survives the recreate. A bare `X.Y` has the opposite
trap: it is answered with uv's default implementation, so `--python 3.11` rebuilds a PyPy venv as
CPython and `--python 3.14` rebuilds a free-threaded venv on the GIL build, both silently, exit 0.
All measured on uv 0.13.0. Derive the request from the venv's interpreter, as in the table, never
from its path.

### Gotcha: `uv run --python X.Y` in a project replaces the project's `.venv`

To try a command on another interpreter, `uv run --python 3.12 ...` inside a project directory does
not make a side environment: it removes the project's `.venv` and recreates it on 3.12 ("Removed
virtual environment at: .venv"). A later plain `uv sync` keeps that interpreter, so the project
stays on 3.12 for every following command, with no `.python-version` written to show it (measured
on uv 0.13.0). Leave the project venv alone instead:

```console
$ uv run --isolated --python 3.11 --with-editable . --with pytest python -m pytest
$ UV_PROJECT_ENVIRONMENT=.venv-311 uv run --python 3.11 python -m pytest   # a second, named venv
```

Both left `.venv` on its interpreter. After an accidental swap, check `.venv/bin/python --version`,
delete `.venv` (it is gitignored) and let `uv sync` or the project's gate rebuild it.

### Gotcha: `uv python find` answers for your CONTEXT, not for uv's store

`uv python find 3.14` looks like "which interpreter would uv use for 3.14". It is not: it resolves
against the current context, so an active `VIRTUAL_ENV` or the cwd's own `.venv` wins.

```console
$ uv python find 3.14
/home/you/venvs/some-ide-venv/bin/python3      # the ambient VIRTUAL_ENV
$ env -u VIRTUAL_ENV uv python find 3.14
/home/you/project/.venv/bin/python3            # now the cwd's venv
```

Neither answer tells you which interpreter `uv venv --python X.Y` would build on. Ask with
`--system`, which skips both venvs:

```console
$ uv python find --system --no-python-downloads --show-version 3.14
3.14.8
```

It printed the version `uv venv --python 3.14` built on in all six cells measured on uv 0.13.0
(`UV_PYTHON_PREFERENCE` unset, `managed` and `system`, each with and without an active
`VIRTUAL_ENV`); drop `--show-version` to get the path. Without `--system` it answered with the cwd's
`.venv` (3.14.4) while `uv venv` built on 3.14.8. `--no-python-downloads` keeps the question from
installing an interpreter to answer it.

Do NOT pick "the newest installed" from `uv python list --only-installed --output-format json`.
uv does not choose the newest: it chooses by `python-preference` (env, `uv.toml`, `[tool.uv]`) and
then by discovery order. Under
`UV_PYTHON_PREFERENCE=system` uv built on the distro 3.14.4 while the listing's newest was 3.14.8,
so a tool that compared an existing venv with the listing rebuilt it on every run. The listing
(with its numeric `version_parts`) answers "what is installed", never "what will uv use".

This is the same family as the ambient-`VIRTUAL_ENV` gotcha in `SKILL.md`: a command that silently
answers for the environment you are standing in rather than the one you asked about.

### Minor version directories

Automatic upgrades for virtual environments are implemented using a directory with the Python minor version, e.g.:

```text
~/.local/share/uv/python/cpython-3.12-macos-aarch64-none
```

which is a symbolic link (on Unix) or junction (on Windows) pointing to a specific patch version:

```console
$ readlink ~/.local/share/uv/python/cpython-3.12-macos-aarch64-none
~/.local/share/uv/python/cpython-3.12.11-macos-aarch64-none
```

If this link is resolved by another tool, e.g., by canonicalizing the Python interpreter path, and used to create a virtual environment, it will not be automatically upgraded.

**Over SSH on Windows the junction can be refused with os error 448 (observed behaviour).** In an
OpenSSH session on a Windows host, which is a network logon, traversing the minor-version junction
to create a venv can fail with:

```text
The path cannot be traversed because it contains an untrusted mount point. (os error 448)
```

The message points at shares or drive mappings, so it sends you checking those, but the mount
point is uv's own minor-version junction. Bypass it by calling the interpreter in the
PATCH-version directory directly. Use `uv python list --only-installed` only to learn the full
patch number: its path column for the newest patch runs THROUGH the junction (measured on Linux,
uv 0.13.0: `cpython-3.14.8-...` listed at `.../cpython-3.14-.../bin/python3.14`). Build the path
yourself from `uv python dir`: `<uv python dir>\cpython-3.14.8-windows-x86_64-none\python.exe`.
Run that `python.exe -m venv <dir>`, then install into the new venv with its own `pip` or with
`uv pip install --python <dir>\Scripts\python.exe ...`.

## Automatic Python Downloads

Python does not need to be explicitly installed to use uv. By default, uv will automatically download Python versions when they are required. For example, the following would download Python 3.12 if it was not installed:

```console
$ uvx python@3.12 -c "print('hello world')"
```

Even if a specific Python version is not requested, uv will download the latest version on demand. For example, if there are no Python versions on your system, the following will install Python before creating a new virtual environment:

```console
$ uv venv
```

**Tip:** Automatic Python downloads can be easily disabled if you want more control over when Python is downloaded. For CI/CD environments, see `14-ci-cd.md`.

### Disabling automatic Python downloads

By default, uv will automatically download Python versions when needed.

The `python-downloads` option can be used to disable this behavior. By default, it is set to `automatic`; set to `manual` to only allow Python downloads during `uv python install`.

**Tip:** The `python-downloads` setting can be set in a persistent configuration file to change the default behavior, or the `--no-python-downloads` flag can be passed to any uv command.

## Using Existing Python Versions

uv will use existing Python installations if present on your system. There is no configuration necessary for this behavior: uv will use the system Python if it satisfies the requirements of the command invocation.

To force uv to use the system Python, provide the `--no-managed-python` flag.

## Viewing Available Python Versions

To list installed and available Python versions:

```console
$ uv python list
```

**A released Python that uv does not offer means your uv is too old: update uv first.** The
versions uv can download (the `<download available>` rows, and what `uv python install` can find)
come from a list built into the uv binary, which is why `uv python list --offline` still shows
them. A uv built before a release cannot see it: it lists at most an earlier pre-release of that
minor, and `uv python install` of the final release finds no matching download (observed: uv
0.11.15 listed only 3.15.0b1 three days after 3.15.0 was released). Clearing the cache,
`--refresh`, `--no-cache` and `--mirror` change none of this, since a mirror replaces only the host
the files come from, not the list of versions. Run `uv self update` (or the package manager's
upgrade when uv was installed another way, see `01-getting-started.md`), then retry
`uv python list` / `uv python install`; suspect the network, the cache or the machine only after
that. A request for the bare minor is worse than a refusal: that old uv INSTALLS the pre-release
and exits 0. Where only a final release will do, name the full version (`3.15.0`), or check that
`python -c 'import sys; print(sys.version_info.releaselevel)'` prints `final`.

To filter the Python versions, provide a request, e.g., to show all Python 3.13 interpreters:

```console
$ uv python list 3.13
```

Or, to show all PyPy interpreters:

```console
$ uv python list pypy
```

By default, downloads for other platforms and old patch versions are hidden.

To view all versions:

```console
$ uv python list --all-versions
```

To view Python versions for other platforms:

```console
$ uv python list --all-platforms
```

To exclude downloads and only show installed Python versions:

```console
$ uv python list --only-installed
```

## Finding a Python Executable

To find a Python executable, use the `uv python find` command:

```console
$ uv python find
```

By default, this will display the path to the first available Python executable.

This interface also supports many request formats, e.g., to find a Python executable that has a version of 3.11 or newer:

```console
$ uv python find '>=3.11'
```

By default, `uv python find` will include Python versions from virtual environments. If a `.venv` directory is found in the working directory or any of the parent directories or the `VIRTUAL_ENV` environment variable is set, it will take precedence over any Python executables on the `PATH`.

To ignore virtual environments, use the `--system` flag:

```console
$ uv python find --system
```

## Discovery of Python Versions

When searching for a Python version, the following locations are checked:

- Managed Python installations in the `UV_PYTHON_INSTALL_DIR`.
- A Python interpreter on the `PATH` as `python`, `python3`, or `python3.x` on macOS and Linux, or `python.exe` on Windows.
- On Windows, the Python interpreters in the Windows registry and Microsoft Store Python interpreters (see `py --list-paths`) that match the requested version.

In some cases, uv allows using a Python version from a virtual environment. In this case, the virtual environment's interpreter will be checked for compatibility with the request before searching for an installation as described above.

When performing discovery, non-executable files will be ignored. Each discovered executable is queried for metadata to ensure it meets the requested Python version. If the query fails, the executable will be skipped. If the executable satisfies the request, it is used without inspecting additional executables.

When searching for a managed Python version, uv will prefer newer versions first. When searching for a system Python version, uv will use the first compatible version -- not the newest version.

If a Python version cannot be found on the system, uv will check for a compatible managed Python version download.

## Project Python Versions

uv will respect Python requirements defined in `requires-python` in the `pyproject.toml` file during project command invocations. For details on configuring `requires-python`, see `03-project-config.md`. The first Python version that is compatible with the requirement will be used, unless a version is otherwise requested, e.g., via a `.python-version` file or the `--python` flag.

## Requiring or Disabling Managed Python Versions

By default, uv will attempt to use Python versions found on the system and only download managed Python versions when necessary. To ignore system Python versions, and only use managed Python versions, use the `--managed-python` flag:

```console
$ uv python list --managed-python
```

Similarly, to ignore managed Python versions and only use system Python versions, use the `--no-managed-python` flag:

```console
$ uv python list --no-managed-python
```

To change uv's default behavior in a configuration file, use the `python-preference` setting. See `10-configuration.md` for details on configuration files.

## Adjusting Python Version Preferences

The `python-preference` setting determines whether to prefer using Python installations that are already present on the system, or those that are downloaded and installed by uv.

By default, the `python-preference` is set to `managed` which prefers managed Python installations over system Python installations. However, system Python installations are still preferred over downloading a managed Python version.

The following alternative options are available:

- `only-managed`: Only use managed Python installations; never use system Python installations. Equivalent to `--managed-python`.
- `system`: Prefer system Python installations over managed Python installations.
- `only-system`: Only use system Python installations; never use managed Python installations. Equivalent to `--no-managed-python`.

**Note:** Automatic Python version downloads can be disabled without changing the preference.

## Python Pre-releases

Python pre-releases will not be selected by default. Python pre-releases will be used if there is no other available installation matching the request. For example, if only a pre-release version is available it will be used but otherwise a stable release version will be used. Similarly, if the path to a pre-release Python executable is provided then no other Python version matches the request and the pre-release version will be used.

If a pre-release Python version is available and matches the request, uv will not download a stable Python version instead.

## Free-threaded Python

uv supports discovering and installing free-threaded Python variants in CPython 3.13+.

For Python 3.13, free-threaded Python versions will not be selected by default. Free-threaded Python versions will only be selected when explicitly requested, e.g., with `3.13t` or `3.13+freethreaded`.

For Python 3.14+, uv will allow use of free-threaded Python 3.14+ interpreters without explicit selection. The GIL-enabled build of Python will still be preferred, e.g., when performing an installation with `uv python install 3.14`. However, e.g., if a free-threaded interpreter comes before a GIL-enabled build on the `PATH`, it will be used.

If both free-threaded and GIL-enabled Python versions are available on the system, and want to require the use of the GIL-enabled variant in a project, you can use the `+gil` variant specifier.

## Debug Python Variants

uv supports discovering and installing debug builds of Python, i.e., with debug assertions enabled.

**Important:** Debug builds of Python are slower and are not appropriate for general use.

Debug builds will be used if there is no other available installation matching the request. For example, if only a debug version is available it will be used but otherwise a stable release version will be used. Similarly, if the path to a debug Python executable is provided then no other Python version matches the request and the debug version will be used.

Debug builds of Python can be explicitly requested with, e.g., `3.13d` or `3.13+debug`.

**Note:** CPython versions installed by uv usually have debug symbols stripped to reduce the distribution size. These debug builds do not have debug symbols stripped, which can be useful when debugging Python processes with a C-level debugger.

## Python Implementation Support

uv supports the CPython, PyPy, Pyodide, and GraalPy Python implementations. If a Python implementation is not supported, uv will fail to discover its interpreter.

The implementations may be requested with either the long or short name:

- CPython: `cpython`, `cp`
- PyPy: `pypy`, `pp`
- GraalPy: `graalpy`, `gp`
- Pyodide: `pyodide`

Implementation name requests are not case-sensitive.

## Managed Python Distributions

uv supports downloading and installing CPython, PyPy, and Pyodide distributions.

### CPython distributions

As Python does not publish official distributable CPython binaries, uv instead uses pre-built distributions from the Astral `python-build-standalone` project. `python-build-standalone` is also used in many other Python projects, like Mise and `bazelbuild/rules_python`.

The uv Python distributions are self-contained, highly-portable, and performant. While Python can be built from source, as in tools like `pyenv`, doing so requires preinstalled system dependencies, and creating optimized, performant builds (e.g., with PGO and LTO enabled) is very slow.

These distributions have some behavior quirks, generally as a consequence of portability; see the `python-build-standalone` quirks documentation for details.

### PyPy distributions

**Note:** PyPy is not actively developed anymore and only supports Python versions up to 3.11.

PyPy distributions are provided by the PyPy project.

### Pyodide distributions

Pyodide distributions are provided by the Pyodide project. Pyodide is a port of CPython for the WebAssembly / Emscripten platform.

## Transparent x86_64 Emulation on aarch64

Both macOS and Windows support running x86_64 binaries on aarch64 through transparent emulation. This is called Rosetta 2 or Windows on ARM (WoA) emulation. It's possible to use x86_64 uv on aarch64, and also possible to use an x86_64 Python interpreter on aarch64. Either uv binary can use either Python interpreter, but a Python interpreter needs packages for its architecture, either all x86_64 or all aarch64.

## Registration in the Windows Registry

On Windows, installation of managed Python versions will register them with the Windows registry as defined by PEP 514.

After installation, the Python versions can be selected with the `py` launcher, e.g.:

```console
$ uv python install 3.13.1
$ py -V:Astral/CPython3.13.1
```

On uninstall, uv will remove the registry entry for the target version as well as any broken registry entries.

**Gotcha: `UV_PYTHON_INSTALL_DIR` does not isolate an install.** `uv python install` still puts
`python3.X` into `~/.local/bin`, and on Windows it overwrites the registry entry of that version
with the new folder, taking it from the installation that had it. For a throwaway or per-app Python
pass `--no-bin --no-registry`; repair a taken entry with `uv python install --reinstall <version>`.

## See Also

- `01-getting-started.md` - Installation and first steps
- `02-projects.md` - Project creation and management
- `03-project-config.md` - pyproject.toml configuration (requires-python)
- `05-resolution.md` - How Python version affects dependency resolution
- `13-docker.md` - Python version management in Docker
- `14-ci-cd.md` - Python versions in CI/CD pipelines
