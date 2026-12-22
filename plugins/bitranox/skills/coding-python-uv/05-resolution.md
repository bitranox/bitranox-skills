# Dependency Resolution

Resolution is the process of taking a list of requirements and converting them to a list of package versions that fulfill the requirements. Resolution requires recursively searching for compatible versions of packages, ensuring that the requested requirements are fulfilled and that the requirements of the requested packages are compatible.

## Dependencies

Most projects and packages have dependencies. Dependencies are other packages that are necessary in order for the current package to work. A package defines its dependencies as _requirements_, roughly a combination of a package name and acceptable versions. The dependencies defined by the current project are called _direct dependencies_. The dependencies added by each dependency of the current project are called _indirect_ or _transitive dependencies_.

**Note:** See the [dependency specifiers page](https://packaging.python.org/en/latest/specifications/dependency-specifiers/) in the Python Packaging documentation for details about dependencies.

## Basic Examples

To help demonstrate the resolution process, consider the following dependencies:

- The project depends on `foo` and `bar`.
- `foo` has one version, 1.0.0:
  - `foo 1.0.0` depends on `lib>=1.0.0`.
- `bar` has one version, 1.0.0:
  - `bar 1.0.0` depends on `lib>=2.0.0`.
- `lib` has two versions, 1.0.0 and 2.0.0. Both versions have no dependencies.

In this example, the resolver must find a set of package versions which satisfies the project requirements. Since there is only one version of both `foo` and `bar`, those will be used. The resolution must also include the transitive dependencies, so a version of `lib` must be chosen. `foo 1.0.0` allows all available versions of `lib`, but `bar 1.0.0` requires `lib>=2.0.0` so `lib 2.0.0` must be used.

In some resolutions, there may be more than one valid solution. Consider the following dependencies:

- The project depends on `foo` and `bar`.
- `foo` has two versions, 1.0.0 and 2.0.0:
  - `foo 1.0.0` has no dependencies.
  - `foo 2.0.0` depends on `lib==2.0.0`.
- `bar` has two versions, 1.0.0 and 2.0.0:
  - `bar 1.0.0` has no dependencies.
  - `bar 2.0.0` depends on `lib==1.0.0`
- `lib` has two versions, 1.0.0 and 2.0.0. Both versions have no dependencies.

In this example, some version of both `foo` and `bar` must be selected; however, determining which version requires considering the dependencies of each version of `foo` and `bar`. `foo 2.0.0` and `bar 2.0.0` cannot be installed together as they conflict on their required version of `lib`, so the resolver must select either `foo 1.0.0` (along with `bar 2.0.0`) or `bar 1.0.0` (along with `foo 2.0.0`). Both are valid solutions, and different resolution algorithms may yield either result.

## Platform Markers

Markers allow attaching an expression to requirements that indicate when the dependency should be used. For example `bar ; python_version < "3.9"` indicates that `bar` should only be installed on Python 3.8 and earlier.

Markers are used to adjust a package's dependencies based on the current environment or platform. For example, markers can be used to modify dependencies by operating system, CPU architecture, Python version, Python implementation, and more.

**Note:** See the [environment markers](https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers) section in the Python Packaging documentation for more details about markers.

Markers are important for resolution because their values change the required dependencies. Typically, Python package resolvers use the markers of the _current_ platform to determine which dependencies to use since the package is often being _installed_ on the current platform. However, for _locking_ dependencies this is problematic -- the lockfile would only work for developers using the same platform the lockfile was created on. To solve this problem, platform-independent, or "universal" resolvers exist.

uv supports both platform-specific and universal resolution.

## Platform-Specific Resolution

By default, uv's pip interface, i.e., `uv pip compile`, produces a resolution that is platform-specific, like `pip-tools`. There is no way to use platform-specific resolution in the uv's project interface.

uv also supports resolving for specific, alternate platforms and Python versions with the `--python-platform` and `--python-version` options. For example, if using Python 3.12 on macOS, `uv pip compile --python-platform linux --python-version 3.10 requirements.in` can be used to produce a resolution for Python 3.10 on Linux instead. Unlike universal resolution, during platform-specific resolution, the provided `--python-version` is the exact python version to use, not a lower bound.

**Note:** Python's environment markers expose far more information about the current machine than can be expressed by a simple `--python-platform` argument. For example, the `platform_version` marker on macOS includes the time at which the kernel was built, which can (in theory) be encoded in package requirements. uv's resolver makes a best-effort attempt to generate a resolution that is compatible with any machine running on the target `--python-platform`, which should be sufficient for most use cases, but may lose fidelity for complex package and platform combinations.

## Universal Resolution

uv's lockfile (`uv.lock`) is created with a universal resolution and is portable across platforms. For details on lockfile management, see `02-projects.md`. This ensures that dependencies are locked for everyone working on the project, regardless of operating system, architecture, and Python version. The uv lockfile is created and modified by project commands such as `uv lock`, `uv sync`, and `uv add`.

Universal resolution is also available in uv's pip interface, i.e., `uv pip compile`, with the `--universal` flag. The resulting requirements file will contain markers to indicate which platform each dependency is relevant for.

During universal resolution, a package may be listed multiple times with different versions or URLs if different versions are needed for different platforms -- the markers determine which version will be used. A universal resolution is often more constrained than a platform-specific resolution, since we need to take the requirements for all markers into account.

During universal resolution, all required packages must be compatible with the _entire_ range of `requires-python` declared in the `pyproject.toml`. For example, if a project's `requires-python` is `>=3.8`, resolution will fail if all versions of given dependency require Python 3.9 or later, since the dependency lacks a usable version for (e.g.) Python 3.8, the lower bound of the project's supported range. In other words, the project's `requires-python` must be a subset of the `requires-python` of all its dependencies.

When selecting the compatible version for a given dependency, uv will (by default) attempt to choose the latest compatible version for each supported Python version. For example, if a project's `requires-python` is `>=3.8`, and the latest version of a dependency requires Python 3.9 or later, while all prior versions supporting Python 3.8, the resolver will select the latest version for users running Python 3.9 or later, and previous versions for users running Python 3.8.

When evaluating `requires-python` ranges for dependencies, uv only considers lower bounds and ignores upper bounds entirely. For example, `>=3.8, <4` is treated as `>=3.8`. Respecting upper bounds on `requires-python` often leads to formally correct but practically incorrect resolutions, as, e.g., resolvers will backtrack to the first published version that omits the upper bound (see: [`Requires-Python` upper limits](https://discuss.python.org/t/requires-python-upper-limits/12663)).

## Limited Resolution Environments

By default, the universal resolver attempts to solve for all platforms and Python versions.

If your project supports only a limited set of platforms or Python versions, you can constrain the set of solved platforms via the `environments` setting, which accepts a list of [PEP 508 environment markers](https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers). In other words, you can use the `environments` setting to _reduce_ the set of supported platforms.

For example, to constrain the lockfile to macOS and Linux, and avoid solving for Windows:

```toml
[tool.uv]
environments = [
    "sys_platform == 'darwin'",
    "sys_platform == 'linux'",
]
```

Or, to avoid solving for alternative Python implementations:

```toml
[tool.uv]
environments = [
    "implementation_name == 'cpython'"
]
```

Entries in the `environments` setting must be disjoint (i.e., they must not overlap). For example, `sys_platform == 'darwin'` and `sys_platform == 'linux'` are disjoint, but `sys_platform == 'darwin'` and `python_version >= '3.9'` are not, since both could be true at the same time.

## Required Environments

In the Python ecosystem, packages can be published as source distributions, built distributions (wheels), or both; but to install a package, a built distribution is required. If a package lacks a built distribution, or lacks a distribution for the current platform or Python version (built distributions are often platform-specific), uv will attempt to build the package from source, then install the resulting built distribution.

Some packages (like PyTorch) publish built distributions, but omit a source distribution. Such packages are _only_ installable on platforms for which a built distribution is available. For example, if a package publishes built distributions for Linux, but not macOS or Windows, then that package will _only_ be installable on Linux.

Packages that lack source distributions cause problems for universal resolution, since there will typically be at least one platform or Python version for which the package is not installable.

By default, uv requires each such package to include at least one wheel that is compatible with the target Python version. The `required-environments` setting can be used to ensure that the resulting resolution contains wheels for specific platforms, or fails if no such wheels are available. The setting accepts a list of [PEP 508 environment markers](https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers).

While the `environments` setting _limits_ the set of environments that uv will consider when resolving dependencies, `required-environments` _expands_ the set of platforms that uv _must_ support when resolving dependencies.

For example, `environments = ["sys_platform == 'darwin'"]` would limit uv to solving for macOS (and ignoring Linux and Windows). On the other hand, `required-environments = ["sys_platform == 'darwin'"]` would _require_ that any package without a source distribution include a wheel for macOS in order to be installable (and would fail if no such wheel is available).

In practice, `required-environments` can be useful for declaring explicit support for non-latest platforms, since this often requires backtracking past the latest published versions of those packages. For example, to guarantee that any built distribution-only packages includes support for Intel macOS:

```toml
[tool.uv]
required-environments = [
    "sys_platform == 'darwin' and platform_machine == 'x86_64'"
]
```

## Dependency Preferences

If resolution output file exists, i.e., a uv lockfile (`uv.lock`) or a requirements output file (`requirements.txt`), uv will _prefer_ the dependency versions listed there. Similarly, if installing a package into a virtual environment, uv will prefer the already installed version if present. This means that locked or installed versions will not change unless an incompatible version is requested or an upgrade is explicitly requested with `--upgrade`.

## Resolution Strategy

By default, uv tries to use the latest version of each package. For example, `uv pip install flask>=2.0.0` will install the latest version of Flask, e.g., 3.0.0. If `flask>=2.0.0` is a dependency of the project, only `flask` 3.0.0 will be used. This is important, for example, because running tests will not check that the project is actually compatible with its stated lower bound of `flask` 2.0.0.

With `--resolution lowest`, uv will install the lowest possible version for all dependencies, both direct and indirect (transitive). Alternatively, `--resolution lowest-direct` will use the lowest compatible versions for all direct dependencies, while using the latest compatible versions for all other dependencies. uv will always use the latest versions for build dependencies.

For example, given the following `requirements.in` file:

```text
flask>=2.0.0
```

Running `uv pip compile requirements.in` would produce the following `requirements.txt` file:

```text
# This file was autogenerated by uv via the following command:
#    uv pip compile requirements.in
blinker==1.7.0
    # via flask
click==8.1.7
    # via flask
flask==3.0.0
itsdangerous==2.1.2
    # via flask
jinja2==3.1.2
    # via flask
markupsafe==2.1.3
    # via
    #   jinja2
    #   werkzeug
werkzeug==3.0.1
    # via flask
```

However, `uv pip compile --resolution lowest requirements.in` would instead produce:

```text
# This file was autogenerated by uv via the following command:
#    uv pip compile requirements.in --resolution lowest
click==7.1.2
    # via flask
flask==2.0.0
itsdangerous==2.0.0
    # via flask
jinja2==3.0.0
    # via flask
markupsafe==2.0.0
    # via jinja2
werkzeug==2.0.0
    # via flask
```

When publishing libraries, it is recommended to separately run tests with `--resolution lowest` or `--resolution lowest-direct` in continuous integration to ensure compatibility with the declared lower bounds.

## Pre-release Handling

By default, uv will accept pre-release versions during dependency resolution in two cases:

1. If the package is a direct dependency, and its version specifiers include a pre-release specifier (e.g., `flask>=2.0.0rc1`).
1. If _all_ published versions of a package are pre-releases.

If dependency resolution fails due to a transitive pre-release, uv will prompt use of `--prerelease allow` to allow pre-releases for all dependencies.

Alternatively, the transitive dependency can be added as a constraint or direct dependency (i.e. in `requirements.in` or `pyproject.toml`) with a pre-release version specifier (e.g., `flask>=2.0.0rc1`) to opt in to pre-release support for that specific dependency.

Pre-releases are [notoriously difficult](https://pubgrub-rs-guide.netlify.app/limitations/prerelease_versions) to model, and are a frequent source of bugs in other packaging tools. uv's pre-release handling is _intentionally_ limited and requires user opt-in for pre-releases to ensure correctness.

## Multi-Version Resolution

During universal resolution, a package may be listed multiple times with different versions or URLs within the same lockfile, since different versions may be needed for different platforms or Python versions.

**A script that diffs two `uv.lock` files must not key packages by name alone.** A lock with a
`resolution-markers` list at the top (one resolution per Python-version or platform fork) has one
`[[package]]` entry per fork whose version differs, so the same name appears twice or more. A
`{pkg["name"]: pkg["version"] for pkg in lock["package"]}` dict keeps whichever entry it saw last
and raises no error, so the diff silently compares one fork against another and undercounts or
misreports what an upgrade or a cooldown moved. Key the entries by (name, version) and compare the
per-name version SETS before and after; count moves, downgrades included, from those sets.
Comparing only each name's newest version is enough for a "what is the highest version now"
report, but it misses a move in a fork that does not hold the newest version.
Check the count once: the number of `[[package]]` entries exceeds the number of distinct names on
a forked lock, and the diff must report a package you know the change moved.

**A forked lock can flip one line between the two ways of locking.** A from-scratch resolve (no
`uv.lock`, or `uv lock --upgrade`) can write a dependency edge whose marker can never hold
(`marker = "python_version < '0'"`) in one fork, while a plain `uv lock` guided by the existing
lock (after a version bump or another manifest change) omits it. Each form accepts the other's
lock, so tooling that runs both rewrites that line back and forth. Make every automated lock in
a workflow use the same form; `uv lock --dry-run` and `uv lock --upgrade --dry-run` show what each
would write without touching the file. Measured (uv 0.13.0 and 0.13.10): one edge of a build
backend in the `>=3.11` fork cost a relock commit and a second gate on three releases.

The `--fork-strategy` setting can be used to control how uv trades off between (1) minimizing the number of selected versions and (2) selecting the latest-possible version for each platform. The former leads to greater consistency across platforms, while the latter leads to use of newer package versions where possible.

By default (`--fork-strategy requires-python`), uv will optimize for selecting the latest version of each package for each supported Python version, while minimizing the number of selected versions across platforms.

For example, when resolving `numpy` with a Python requirement of `>=3.8`, uv would select the following versions:

```txt
numpy==1.24.4 ; python_version == "3.8"
numpy==2.0.2 ; python_version == "3.9"
numpy==2.2.0 ; python_version >= "3.10"
```

This resolution reflects the fact that NumPy 2.2.0 and later require at least Python 3.10, while earlier versions are compatible with Python 3.8 and 3.9.

Under `--fork-strategy fewest`, uv will instead minimize the number of selected versions for each package, preferring older versions that are compatible with a wider range of supported Python versions or platforms.

For example, when in the scenario above, uv would select `numpy==1.24.4` for all Python versions, rather than upgrading to `numpy==2.0.2` for Python 3.9 and `numpy==2.2.0` for Python 3.10 and later.

## Dependency Constraints

Like pip, uv supports constraint files (`--constraint constraints.txt`) which narrow the set of acceptable versions for the given packages. Constraint files are similar to requirements files, but being listed as a constraint alone will not cause a package to be included to the resolution. Instead, constraints only take effect if a requested package is already pulled in as a direct or transitive dependency. Constraints are useful for reducing the range of available versions for a transitive dependency. They can also be used to keep a resolution in sync with some other set of resolved versions, regardless of which packages are overlapping between the two.

## Dependency Overrides

Dependency overrides allow bypassing unsuccessful or undesirable resolutions by overriding a package's declared dependencies. Overrides are a useful last resort for cases in which you _know_ that a dependency is compatible with a certain version of a package, despite the metadata indicating otherwise.

For example, if a transitive dependency declares the requirement `pydantic>=1.0,<2.0`, but _does_ work with `pydantic>=2.0`, the user can override the declared dependency by including `pydantic>=1.0,<3` in the overrides, thereby allowing the resolver to choose a newer version of `pydantic`.

Concretely, if `pydantic>=1.0,<3` is included as an override, uv will ignore all declared requirements on `pydantic`, replacing them with the override. In the above example, the `pydantic>=1.0,<2.0` requirement would be ignored completely, and would instead be replaced with `pydantic>=1.0,<3`.

While constraints can only _reduce_ the set of acceptable versions for a package, overrides can _expand_ the set of acceptable versions, providing an escape hatch for erroneous upper version bounds. As with constraints, overrides do not add a dependency on the package and only take effect if the package is requested in a direct or transitive dependency.

In a `pyproject.toml`, use `tool.uv.override-dependencies` to define a list of overrides. In the pip-compatible interface (see `09-pip-interface.md`), the `--override` option can be used to pass files with the same format as constraints files.

If multiple overrides are provided for the same package, they must be differentiated with markers. If a package has a dependency with a marker, it is replaced unconditionally when using overrides -- it does not matter if the marker evaluates to true or false.

## Dependency Metadata

During resolution, uv needs to resolve the metadata for each package it encounters, in order to determine its dependencies. This metadata is often available as a static file in the package index; however, for packages that only provide source distributions, the metadata may not be available upfront.

In such cases, uv has to build the package to determine its metadata (e.g., by invoking `setup.py`). This can introduce a performance penalty during resolution. Further, it imposes the requirement that the package can be built on all platforms, which may not be true.

For example, you may have a package that should only be built and installed on Linux, but doesn't build successfully on macOS or Windows. While uv can construct a perfectly valid lockfile for this scenario, doing so would require building the package, which would fail on non-Linux platforms.

The `tool.uv.dependency-metadata` table can be used to provide static metadata for such dependencies upfront, thereby allowing uv to skip the build step and use the provided metadata instead.

For example, to provide metadata for `chumpy` upfront, include its `dependency-metadata` in the `pyproject.toml`:

```toml
[[tool.uv.dependency-metadata]]
name = "chumpy"
version = "0.70"
requires-dist = ["numpy>=1.8.1", "scipy>=0.13.0", "six>=1.11.0"]
```

These declarations are intended for cases in which a package does _not_ declare static metadata upfront, though they are also useful for packages that require disabling build isolation. In such cases, it may be easier to declare the package metadata upfront, rather than creating a custom build environment prior to resolving the package.

For example, past versions of `flash-attn` did not declare static metadata. By declaring metadata for `flash-attn` upfront, uv can resolve `flash-attn` without building the package from source (which itself requires installing `torch`):

```toml
[project]
name = "project"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["flash-attn"]

[tool.uv.sources]
flash-attn = { git = "https://github.com/Dao-AILab/flash-attention", tag = "v2.6.3" }

[[tool.uv.dependency-metadata]]
name = "flash-attn"
version = "2.6.3"
requires-dist = ["torch", "einops"]
```

Like dependency overrides, `tool.uv.dependency-metadata` can also be used for cases in which a package's metadata is incorrect or incomplete, or when a package is not available in the package index. While dependency overrides allow overriding the allowed versions of a package globally, metadata overrides allow overriding the declared metadata of a _specific package_.

**Note:** The `version` field in `tool.uv.dependency-metadata` is optional for registry-based dependencies (when omitted, uv will assume the metadata applies to all versions of the package), but _required_ for direct URL dependencies (like Git dependencies).

Entries in the `tool.uv.dependency-metadata` table follow the [Metadata 2.3](https://packaging.python.org/en/latest/specifications/core-metadata/) specification, though only `name`, `version`, `requires-dist`, `requires-python`, and `provides-extra` are read by uv. The `version` field is also considered optional. If omitted, the metadata will be used for all versions of the specified package.

## Conflicting Dependencies

uv requires that all dependencies declared by a project are compatible with each other and resolves all dependencies together when creating the lockfile. This includes project dependencies, optional dependencies ("extras"), and dependency groups (development dependencies).

If dependencies declared in one extra are not compatible with those in another extra, uv will fail to resolve the requirements of the project with an error. For example, consider two sets of optional dependencies that conflict with one another:

```toml
[project.optional-dependencies]
extra1 = ["numpy==2.1.2"]
extra2 = ["numpy==2.0.0"]
```

If you run `uv lock` with the above dependencies, resolution will fail:

```console
$ uv lock
  x No solution found when resolving dependencies:
  `-> Because myproject[extra2] depends on numpy==2.0.0 and myproject[extra1] depends on numpy==2.1.2, we can conclude that myproject[extra1] and
      myproject[extra2] are incompatible.
      And because your project requires myproject[extra1] and myproject[extra2], we can conclude that your projects's requirements are unsatisfiable.
```

To work around this, uv supports explicit declaration of conflicts. If you specify that `extra1` and `extra2` are conflicting, uv will resolve them separately. Specify conflicts in the `tool.uv` section:

```toml
[tool.uv]
conflicts = [
    [
      { extra = "extra1" },
      { extra = "extra2" },
    ],
]
```

Now, running `uv lock` will succeed. However, now you cannot install both `extra1` and `extra2` at the same time:

```console
$ uv sync --extra extra1 --extra extra2
Resolved 3 packages in 14ms
error: extra `extra1`, extra `extra2` are incompatible with the declared conflicts: {`myproject[extra1]`, `myproject[extra2]`}
```

This error occurs because installing both `extra1` and `extra2` would result in installing two different versions of a package into the same environment.

The above strategy for dealing with conflicting optional dependencies also works with dependency groups:

```toml
[dependency-groups]
group1 = ["numpy==2.1.2"]
group2 = ["numpy==2.0.0"]

[tool.uv]
conflicts = [
    [
      { group = "group1" },
      { group = "group2" },
    ],
]
```

The only difference from conflicting extras is that you need to use the `group` key instead of `extra`.

### Workspace Conflicts

When using a workspace with multiple projects, the same restrictions apply -- uv requires all workspace members to be compatible with each other. Similarly, conflicts can be declared across workspace members.

For example, consider the following workspace:

```toml
# member1/pyproject.toml
[project]
name = "member1"

[project.optional-dependencies]
extra1 = ["numpy==2.1.2"]
```

```toml
# member2/pyproject.toml
[project]
name = "member2"

[project.optional-dependencies]
extra2 = ["numpy==2.0.0"]
```

To declare a conflict between extras in these different workspace members, use the `package` key:

```toml
[tool.uv]
conflicts = [
    [
      { package = "member1", extra = "extra1" },
      { package = "member2", extra = "extra2" },
    ],
]
```

It's also possible for the project dependencies (i.e., `project.dependencies`) of one workspace member to conflict with the extra of another member, for example:

```toml
# member1/pyproject.toml
[project]
name = "member1"
dependencies = ["numpy==2.1.2"]
```

```toml
# member2/pyproject.toml
[project]
name = "member2"

[project.optional-dependencies]
extra2 = ["numpy==2.0.0"]
```

This conflict can also be declared using the `package` key:

```toml
[tool.uv]
conflicts = [
    [
      { package = "member1" },
      { package = "member2", extra = "extra2" },
    ],
]
```

Similarly, it's possible for some workspace members to have conflicting project dependencies:

```toml
# member1/pyproject.toml
[project]
name = "member1"
dependencies = ["numpy==2.1.2"]
```

```toml
# member2/pyproject.toml
[project]
name = "member2"
dependencies = ["numpy==2.0.0"]
```

This conflict can also be declared using the `package` key:

```toml
[tool.uv]
conflicts = [
    [
      { package = "member1" },
      { package = "member2" },
    ],
]
```

These workspace members will not be installable together, e.g., the workspace root cannot define:

```toml
[project]
name = "root"
dependencies = ["member1", "member2"]
```

## Lower Bounds

By default, `uv add` adds lower bounds to dependencies and, when using uv to manage projects, uv will warn if direct dependencies don't have lower bounds.

Lower bounds are not critical in the "happy path", but they are important for cases where there are dependency conflicts. For example, consider a project that requires two packages and those packages have conflicting dependencies. The resolver needs to check all combinations of all versions within the constraints for the two packages -- if all of them conflict, an error is reported because the dependencies are not satisfiable. If there are no lower bounds, the resolver can (and often will) backtrack down to the oldest version of a package. This isn't only problematic because it's slow, the old version of the package often fails to build, or the resolver can end up picking a version that's old enough that it doesn't depend on the conflicting package, but also doesn't work with your code.

Lower bounds are particularly critical when writing a library (see `04-dependencies.md` for dependency management details). It's important to declare the lowest version for each dependency that your library works with, and to validate that the bounds are correct -- testing with `--resolution lowest` or `--resolution lowest-direct`. Otherwise, a user may receive an old, incompatible version of one of your library's dependencies and the library will fail with an unexpected error.

## Reproducible Resolutions

uv supports an `--exclude-newer` option to limit resolution to distributions published before a specific date, allowing reproduction of installations regardless of new package releases. The date may be specified as an [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339.html) timestamp (e.g., `2006-12-02T02:07:43Z`) or a local date in the same format (e.g., `2006-12-02`) in your system's configured time zone.

**Important:** The package index must support the `upload-time` field as specified in [`PEP 700`](https://peps.python.org/pep-0700/). If the field is not present for a given distribution, the distribution will be treated as unavailable unless the package is opted out via `--exclude-newer-package <package>=false`. PyPI provides `upload-time` for all packages.

To ensure reproducibility, messages for unsatisfiable resolutions will not mention that distributions were excluded due to the `--exclude-newer` flag -- newer distributions will be treated as if they do not exist.

**Measured on uv 0.13.0, the error does name the filter:** below the `cause:` line it prints a
`hint:` line, `` `<pkg>` was filtered by `exclude-newer` `` (or by `exclude-newer-package`), with
the cutoff and the publish time of the newest matching release. See "A raised floor that
`uv lock` refuses" under Dependency Cooldowns.

**Note:** The `--exclude-newer` option is only applied to packages that are read from a registry (as opposed to, e.g., Git dependencies). Further, when using the `uv pip` interface, uv will not downgrade previously installed packages unless the `--reinstall` flag is provided, in which case uv will perform a new resolution.

This option is also supported in the `pyproject.toml`, e.g.:

```toml
[tool.uv]
exclude-newer = "2006-12-02T02:07:43Z"
```

When specified in persistent configuration, local date times are not allowed.

Values may also be specified for specific packages, e.g., `--exclude-newer-package setuptools=2006-12-02`, or:

```toml
[tool.uv]
exclude-newer-package = { setuptools = "2006-12-02T02:07:43Z" }
```

The same flag also accepts `<package>=false` to opt a package out of the `--exclude-newer` restriction, e.g., to allow resolving packages from an index that does not publish upload times.

Package-specific values will take precedence over global values.

## Dependency Cooldowns

uv also supports dependency "cooldowns" in which resolution will ignore packages newer than a duration. This is a good way to improve security posture by delaying package updates until the community has had the opportunity to vet new versions of packages.

This feature is available via the `exclude-newer` option and shares the same semantics.

Define a dependency cooldown by specifying a duration instead of an absolute value. Either a "friendly" duration (e.g., `24 hours`, `1 week`, `30 days`) or an ISO 8601 duration (e.g., `PT24H`, `P7D`, `P30D`) can be used.

**Note:** Durations do not respect semantics of the local time zone and are always resolved to a fixed number of seconds assuming that a day is 24 hours (e.g., DST transitions are ignored). Calendar units such as months and years are not allowed since they are inherently inconsistent lengths.

When a duration is used for resolution, a timestamp is calculated relative to the current time. When using a `uv.lock` file, the timestamp is included in the lockfile. uv will not update the lockfile when the current time changes, instead, uv will update the timestamp when a new resolution is performed, e.g., when `--upgrade` or `--refresh` is used.

This option is also supported in the `pyproject.toml`, e.g.:

```toml
[tool.uv]
exclude-newer = "1 week"
```

**A project's cooldown belongs in `pyproject.toml`, never on `uv add` (measured on uv 0.13.0).**
`uv add --exclude-newer "7 days" <pkg>` writes no `exclude-newer` line to `pyproject.toml`. It
records the span only in `uv.lock`, under `[options]` as `exclude-newer-span = "P7D"`, and the next
plain `uv add <other-pkg>` rewrites `uv.lock` without it, exit 0: the cooldown vanishes silently. So
a README that tells contributors to add dependencies with that flag gives the project no standing
cooldown. Set `[tool.uv]` `exclude-newer = "7 days"` in `pyproject.toml` first, then run a plain
`uv add <pkg>`, and verify with `grep exclude-newer pyproject.toml`, never by the exit code. Keep
the flag for one-off `uvx` and `uv tool install`: a tool install stores it in the tool's
`uv-receipt.toml` under `[tool.options]`, and `uv tool upgrade` keeps honouring it.

**A bad `[tool.uv]` value does not fail the lock: uv ignores the whole table (measured on uv
0.13.0).** One value uv cannot parse, in any key, makes `uv lock` print one warning on stderr,
``warning: Failed to parse `pyproject.toml` during settings discovery``, followed by the TOML error,
then drop EVERY `[tool.uv]` setting, the valid ones too, rewrite `uv.lock` and exit 0. A typo such
as `exclude-newer = "7 dayz"`, or an unknown `resolution` variant beside a correct cooldown, leaves
the project with no cooldown and no per-package exceptions. The exit code says nothing, and
`grep exclude-newer pyproject.toml` only proves the line is there, not that uv read it. After any
`[tool.uv]` edit, read stderr for that warning, then check the produced `uv.lock`: it must have an
`[options]` table carrying what you set. A duration cooldown appears as
`exclude-newer-span = "P7D"` beside an `exclude-newer` of `0001-01-01T00:00:00Z`, a placeholder
with no effect (on uv 0.13.0 the lock keeps the span, not the computed timestamp the upstream
paragraph above describes), an absolute one as
`exclude-newer`, and per-package values under `[options.exclude-newer-package]`. No `[options]`
table after setting a cooldown means the table was ignored. `[options]` records only resolution
settings (a `resolution` value shows as `resolution-mode`; `managed`, for example, never appears),
so verify any other `[tool.uv]` key by its own effect; the stderr warning covers every key.

Values may also be specified for specific packages, e.g., `--exclude-newer-package "setuptools=30 days"`, or:

```toml
[tool.uv]
exclude-newer = "1 week"
exclude-newer-package = { setuptools = "30 days" }
```

**A raised floor that `uv lock` refuses under a cooldown has two causes; tell them apart before
changing anything.** After you raise a dependency's floor past the version in `uv.lock`, `uv lock`,
and `uv lock --no-cache` as well, can fail although the new release is on PyPI:

```text
error: No solution found when resolving dependencies
  cause: Because only <pkg><=<N> is available and your project depends on <pkg>>=<new floor>, we can conclude that your project's requirements are unsatisfiable.
```

It reads like a cache fault, and it is not one: clearing the cache changes nothing. `<N>` is the
newest release the resolver may use, which is not necessarily the locked one, so do not read the
number as proof of either cause below.

- **The cooldown hides the release.** On uv 0.13.0 the error then ends with a `hint:` naming the
  filter (`` `<pkg>` was filtered by `exclude-newer` ``, or by `exclude-newer-package` when the
  package's own exemption timestamp predates the release) and the release's publish time. Add or
  fix an exemption for that one package: prefer a timestamp just after the upload, which admits
  only that release (later ones stay excluded until you remove the entry, see below);
  `exclude-newer-package = { <pkg> = false }` exempts the package for good.
- **An exemption only ADMITS a release; it does not move the lock to it.** When the package is
  already locked (a fix release blocked by the cooldown, the vulnerable one still in `uv.lock`), a
  plain `uv lock` after adding the exemption prints "Resolving despite existing lockfile due to
  addition of exclude newer ... for package `<pkg>`", exits 0 and KEEPS the locked version. Run
  `uv lock --upgrade-package <pkg>`, which prints `Updated <pkg> v<old> -> v<new>`, and confirm the
  new version in `uv.lock` before re-running the audit (measured on uv 0.13.0).
- **The lock state, with the exemption already working (no `hint:` names a filter).** The
  control: copy `pyproject.toml` into a scratch directory with no `uv.lock` and run `uv lock`
  there. If it resolves, the exemption works and the lock is the cause: run
  `uv lock --upgrade-package <pkg>`, which re-resolves that one package and keeps the other locked
  versions where it can. This case has been seen in a real project; a minimal project on uv 0.13.0
  re-resolves a raised floor without it, so reach for it once the control has ruled the cooldown
  out.

**Probe a config input's effect on the lock from a fresh lock, not an existing one.** A config
source such as an `exclude-newer-package` table in a system or user `uv.toml` leaves an existing
`uv.lock` byte-identical when the locked versions still satisfy it, while a freshly created lock
records the table (measured on uv 0.13.0), so "the lock did not change" says nothing about that
input. Delete `uv.lock` before each arm, and include a planted control that must change the lock.

When no `hint:` names a filter, run the control and `--upgrade-package` before you loosen the
cooldown or clear the cache. Do not lower the floor to get past either cause (see "A floor younger
than the cooldown" below).

### Exempting your own packages from a cooldown

These traps were measured on uv 0.13.0 with `[tool.uv] exclude-newer = "14 days"` in a project
depending on several of your own libraries that depend on each other. Three of them are SILENT:
`uv lock` (or `uv pip install`) succeeds with an older release of your own package and prints
nothing, which reads as fine while consumers never get the release you just shipped.

- **Exempt the transitive closure of your own packages, not only the direct dependencies.** If
  own package A's newest release requires own package B at a version still inside the cooldown,
  and B is not exempt, `uv lock` locks an OLDER A and exits 0. uv names the filter only when you
  force A with `==` (the `hint:` above). Walk your own packages' requirements from the index,
  following your own names only, and exempt every one reached
  (`exclude-newer-package = { <own-pkg> = false }`).
- **Exempt the project ITSELF too, not only its own dependencies.** `uv pip install <project>` run
  inside the project's directory (a CI job installing the released package to run a notebook or a
  smoke test there) obeys that `pyproject.toml`'s `[tool.uv]`, so with the dependencies exempt
  but the project not, it installs a release of the project OLDER than the cooldown beside
  dependencies at their newest, exits 0, and can crash on the mismatch. List the project's own
  name in `exclude-newer-package` as well.
- **An exempt own library is still held back by its THIRD-PARTY floors.** If its newest release
  raised a third-party floor to a release younger than the cooldown, every cooldown consumer
  silently locks the previous release of your library. Keep the third-party floors of your own
  libraries older than the cooldown, and release your own packages deepest first: the leaf
  libraries, then the libraries depending on them, then the apps, with the index serving each
  layer before you touch the next. In any other order the upper layers resolve to OLDER own
  releases and the lock still succeeds.
- **A floor younger than the cooldown: pin that one release, never lower the floor.** Such a floor
  makes `uv lock` unresolvable. Lowering it drops the fixes the floor was raised for and can go
  below a floor an already-published release of yours declares. Instead admit exactly that release
  with a per-package timestamp one second after its newest file upload, `exclude-newer-package = {
  <pkg> = "<upload time + 1 s>" }`, which admits it and nothing uploaded later. Then check that
  release's own requirements: a dependency it pins with `==` and that was uploaded the same day
  needs a pin of its own. A per-package value REPLACES the default cooldown for that package, so
  remove the entry once the default admits the release, or it holds the package at that release for
  good. In a bmk project bmk writes this pin and removes it once the default admits the release
  (`bitranox:devops-bmk`): declare the floor and leave the pin to it.
- **A failed lock names only ONE blocker per run.** To list them all, run `uv lock` in a scratch
  copy, read the `hint:`, exempt or pin that package, and lock again until it resolves.
- **Verify by the resolved versions, never by a green `uv lock`.** Compare the versions of your own
  packages in `uv.lock` (or `uv tree`) with the newest each has on the index. A run that must use
  an unreleased wheel of your own (`uv tool run --from <local wheel>`) under a cooldown needs the
  same own-package exemptions on its command line (`--exclude-newer-package <own-pkg>=false` for
  each), or it fails to resolve. To prove a wrapper's cooldown is in effect at all, run its exact
  argv once WITHOUT the exemptions: the refusal is the evidence.

Keep `>=` floors, commit `uv.lock` and let the cooldown do the waiting rather than pinning `==`
in `pyproject.toml`: an `==` pin reaches only direct dependencies (the transitive tree still
floats), makes two libraries pinning different versions impossible to install together, and
freezes security fixes until someone bumps it by hand. A relative cooldown is stored in `uv.lock`
as `exclude-newer-span`, so the lock does not go stale day by day and `uv lock --check` stays
clean. `uv pip install` honours `[tool.uv]` only when run inside the project directory; from
another working directory it does not, so set the working directory when a script calls it.

**The cutoff filters each FILE by its upload time, not each release.** A release whose wheels were
uploaded inside the cooldown but whose sdist is older resolves to that sdist, so uv builds the
package from source where it would otherwise have taken a wheel: a build toolchain the host may
lack, a slower install, and code the wheel's own CI never ran. When an install under a cooldown
starts compiling a package it used to install as a wheel, compare the upload times of the
release's files on the index (`https://pypi.org/pypi/<pkg>/<version>/json`, `upload_time_iso_8601`
per file) before blaming the host.

### Updating uv itself under a cooldown

`uv self update` ignores `exclude-newer` (from `uv.toml` or `UV_EXCLUDE_NEWER`) and takes the
newest release. uv is published on PyPI, so ask the resolver for the newest uv the cooldown admits
and pass that version on:

```bash
target=$(printf 'uv\n' | uv pip compile --quiet --no-header --no-annotate \
  --python-version 3.12 - | sed -n 's/^uv==//p')
current=$(uv --version | awk '{print $2}')
# never downgrade: keep a uv that is already at or past the pick
newest=$(printf '%s\n%s\n' "$current" "$target" | sort -V | tail -1)
if [ -n "$target" ] && [ "$newest" != "$current" ]; then
  uv self update "$target"
fi
```

`uv pip compile` run outside a project reads the system and user `uv.toml`, so the pick follows
the host's cooldown. Measured on uv 0.13.0 with `UV_EXCLUDE_NEWER="60 days"`: the compile picked
`uv==0.13.0` while `uv self update --dry-run` under the same setting reported an update to the
newest release. The standalone installer takes a version too:
`https://astral.sh/uv/<version>/install.sh`.

**Is a newer uv out?** The exit code of `uv self update --dry-run` cannot tell: it is 0 both with
and without a newer release, and 2 for a uv the standalone installer did not install. Read its
text (`Would update uv from`, else `You're already on version`), or read the version from
`https://astral.sh/uv/install.ps1`, which holds one line `$app_version = 'X.Y.Z'`.

**On Windows `uv self update` fails when `TEMP` holds a space** (a user name with one): it hands
PowerShell the path of the downloaded installer, which lies there, unquoted. Set `TEMP` and `TMP` to
a folder without a space for that one call. It also starts PowerShell without `-NoProfile`, so an
elevated update runs the account's profile scripts.

## Source Distribution Formats

[PEP 625](https://peps.python.org/pep-0625/) specifies that packages must distribute source distributions as gzip tarball (`.tar.gz`) archives. Prior to this specification, other archive formats, which need to be supported for backward compatibility, were also allowed. uv supports reading and extracting archives in the following formats:

- gzip tarball (`.tar.gz`, `.tgz`)
- bzip2 tarball (`.tar.bz2`, `.tbz`)
- xz tarball (`.tar.xz`, `.txz`)
- zstd tarball (`.tar.zst`)
- lzip tarball (`.tar.lz`)
- lzma tarball (`.tar.lzma`)
- zip (`.zip`)

## Lockfile Versioning

The `uv.lock` file uses a versioned schema. The schema version is included in the `version` field of the lockfile.

Any given version of uv can read and write lockfiles with the same schema version, but will reject lockfiles with a greater schema version. For example, if your uv version supports schema v1, `uv lock` will error if it encounters an existing lockfile with schema v2.

uv versions that support schema v2 _may_ be able to read lockfiles with schema v1 if the schema update was backwards-compatible. However, this is not guaranteed, and uv may exit with an error if it encounters a lockfile with an outdated schema version.

The schema version is considered part of the public API, and so is only bumped in minor releases, as a breaking change. As such, all uv patch versions within a given minor uv release are guaranteed to have full lockfile compatibility. In other words, lockfiles may only be rejected across minor releases.

The `revision` field of the lockfile is used to track backwards compatible changes to the lockfile. For example, adding a new field to distributions. Changes to the revision will not cause older versions of uv to error.

## See Also

- `02-projects.md` - Project creation, locking, and syncing
- `03-project-config.md` - pyproject.toml configuration (conflicts, environments)
- `04-dependencies.md` - Dependency management, groups, and sources
- `09-pip-interface.md` - pip-compatible commands
- `14-ci-cd.md` - CI/CD integration with lockfiles
