# devops-bmk: test markers, parallel pytest, Codecov

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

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

bmk runs pytest in **this project's own `.venv`** (`references/venv.md`), which it syncs with the
project's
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

**A `scope="session"` fixture runs once per xdist WORKER, not once per run.** An expensive one (a
download, a `git clone`, a compiled build) runs up to `<workers>` times at once under `make test`,
and the copies race each other. Do not reach for `xdist_group` to make it run once: with the pair
above it sends the whole suite to one process. Use pytest-xdist's own pattern: under xdist (the
`worker_id` fixture is not `"master"`) put the result in `tmp_path_factory.getbasetemp().parent`,
the run's directory every worker shares, and guard build-then-publish with a file lock
(`filelock`), so the first worker builds and the others reuse it; with `worker_id == "master"` (no
xdist) just build, since that parent is then shared by EVERY run and would serve a stale result.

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
