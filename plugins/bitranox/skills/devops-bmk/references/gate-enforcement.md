# devops-bmk: gate enforcement

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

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
