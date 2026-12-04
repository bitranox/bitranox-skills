# Bundled scripts and hooks

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("Bundled scripts, hooks and their tests").
SKILL.md holds the procedure; this page holds the detail it points at.

### Bundled scripts and hooks: keep them cross-platform

Any script you ship inside a skill or as a hook (a `.sh`, `.py`, `.js`, scripts in
`scripts/`, or a hook command) runs on a user's machine that may be Windows. Author it
so Windows does not silently break it:

- **Write the logic in Python, not bash or `jq`.** A script's or hook's real work belongs in a
  typed, testable language (Python with the standard library is the default); use bash only as a
  thin launcher shim. Bash/`jq` pipelines are hard to unit-test, behave differently across OSes,
  and are the usual source of silent Windows breakage.
- **Line endings: LF only.** Commit a `.gitattributes` that pins `*.sh text eol=lf`
  (and `*.py`/`*.json` for stable hashing). A CRLF `.sh` makes Git Bash on Windows fail
  with "cannot execute: required file not found" or `$'\r': command not found`, and a
  Stop/PreToolUse hook that exits cleanly on failure then disappears with no error.
- **Force UTF-8 in launched interpreters.** A non-UTF-8 Windows locale (e.g. German
  cp1252) corrupts IO. For Python set `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8`
  before exec; read/write files with explicit `encoding="utf-8"`.
- **Do not assume an interpreter name resolves.** On Windows `python3` is usually the
  Microsoft Store stub (exits non-zero in a subprocess), `python` may be Python 2, and
  `py -3` is Windows-only. Launch Python through a small bash shim that probes
  `python3 -> python -> py -3` and converts the script's own path with `cygpath` when present
  (only that path: the script's arguments are its own business).
  The plugin's `hooks/run-python.sh` is the working reference; reuse it. It is strict by default:
  when it cannot run the script (missing file, no Python 3, an unexpected shell) it exits 2, so
  a hook registration must pass `--hook` as the FIRST shim argument, before the script path, to
  get the exit-0 contract below. Copy the exact command form from any entry in the plugin's
  `hooks/hooks.json`; a skill step that launches a script never passes `--hook`. In this plugin a
  new hook is an entry in `hooks/dispatch.json` under its event, with `when` naming the tools it
  runs on, never a new group in hooks.json.
- **Git Bash on Windows.** Write hooks for Git Bash (Git for Windows). `run-python.sh` also
  runs them under Cygwin, best-effort and untested there. WSL reports `Linux` to `uname -s`, so
  nothing can tell it apart from Linux; it runs as Linux and resolves a Linux interpreter. Guard
  `uname -s` and skip loudly to stderr under any other shell.
- **A hook must never wedge a turn.** Every failure path exits 0; degrade silently
  (with a one-line stderr note) rather than erroring. Through `run-python.sh` that holds only with
  `--hook`; a CLI or gate call leaves it off, so a mistyped path there fails loudly.
- **Set the executable bit in git, not the working tree.** A file run directly (`./script`, or a
  hook invoked by path with a `#!` shebang) needs its exec bit recorded in git. A working-tree
  `chmod +x` does NOT persist when `core.fileMode = false`; set it in the index with
  `git update-index --chmod=+x <file>` and verify with `git ls-files -s` (mode `100755`).
  Interpreter-run files with no shebang (a `.py`/`.js` run as `python x.py`) are never `./`-run,
  so they stay `100644`.
- **Match signals to their source.** A gate that scans transcript text for a trigger
  must run intent/correction patterns against the *user* role and self-admission
  patterns against the *assistant* role; matching both over concatenated text fires on
  ordinary assistant phrasing.
- **Do real work in this preference order; drop a level only when the one above cannot do it:**
  1. **A modern, well-maintained library for the job.** Consult the
     **`bitranox:coding-python-use-modern-libraries`** skill and use its pick (httpx2 for HTTP, orjson for
     JSON, rtoml for TOML, ruamel.yaml for YAML, and so on). Do not fall back to dated
     defaults (`urllib`/`requests`, stdlib `json`) when a clearly better library exists.
     Declare deps via `uv` so they land in an isolated, reproducible environment, never the
     user's system Python: a CLI tool via `uvx <tool>`, or a script with PEP-723 inline
     metadata run by `uv run script.py` (uv fetches the deps on run, no prompt).
     - **Libraries on the `bitranox:coding-python-use-modern-libraries` list are pre-approved** - use them and
       let `uv` fetch them; do NOT ask first.
     - For a library NOT on that list, first vet it: trustworthy (reputable maintainer or
       community, not a typo-squat), common (widely adopted), and modern (actively maintained,
       current releases). If it passes, propose adding it to the `bitranox:coding-python-use-modern-libraries`
       list so the curated set grows. Each new entry needs: a proper one-line description of
       what it is for, the older library/libraries it replaces, and why it is better. Then use
       it. If it fails vetting, prefer a curated alternative or stdlib. Either way surface the
       choice to the user (name it, say why, note it is new to the list).
     - `uv` itself is the one prerequisite: if it is not installed, STOP and ask permission to
       install it (explaining what for) rather than installing it silently.
  2. **Standard library when no third-party library is warranted** (small glue, no hot path,
     or the stdlib module is genuinely the best tool: `pathlib`, `dataclasses`, `zoneinfo`,
     `re`, `subprocess`). The goal is the best tool, not the most dependencies.
  3. **An external command (last resort).** Only when neither of the above fits. Shelling out
     is the least portable choice because the program and its flags differ per OS:
     - **It must EXIST on every target OS.** Windows usually has no `grep`, `sed`, `awk`,
       `curl`, `jq`, `timeout`, or `make`. Probe with `shutil.which(prog)` and fail with a
       clear message (or fall back to stdlib) instead of crashing with "file not found".
     - **Its flags must be valid for THAT OS's build.** The same tool name is often a
       different program with different options (GNU vs BSD/macOS `sed`/`date`/`stat`; the
       Windows port of a tool; PowerShell vs `cmd.exe` builtins). Do not assume a Linux flag
       works elsewhere; stick to the common documented subset or branch per platform.
     - **Pass an argv list, never a shell string.** Use `subprocess.run([...])`, not
       `shell=True`. A shell string (pipes, `||`, `$?`, redirects, `case`) is POSIX-only,
       breaks under Windows `cmd.exe`, and is a command-injection risk. Decide success from
       the return code plus an output-file or output-text check in your own code, not shell
       glue. If you must accept a user-supplied command template, parse it once with
       `shlex.split` and substitute placeholders into the list elements (no shell).

### A bundled Python script or hook gets the data-architecture and performance skills

**REQUIRED SUB-SKILLS for Python code:** before you write or edit a bundled Python script, a hook
or a jig, load `bitranox:coding-python-data-architecture` (typed models at the boundaries, enums
for fixed values, no raw dicts passed around) and `bitranox:coding-python-performance-review` (no
per-item I/O in a loop, compiled regexes, bounded memory, measured claims). Apply both to new code
as a whole, and on an edit to an existing script to the code the edit touches. A bash script
follows `bitranox:coding-bash-clean-architecture` and `bitranox:coding-bash-reference` instead.

### A bundled script's decisions go in its docstring, not the skill's ledger

When a bundled script (`skills/<skill>/scripts/*.py`) or a hook settles a choice a later editor
could plausibly undo (a threshold picked from a measurement, an alternative tried and dropped),
record it in a `Decisions:` block in that file's module docstring, each decision naming the test
that pins it (or why no test can). The block's form is in `bitranox:meta-claude-hooks`,
`references/authoring.md`, "Record a decision in the module docstring". Read the block, and the
tests it names, before you change such a file. The skill's decision ledger (Step 0b) holds
decisions about the skill's TEXT only, and a `rule` anchor quotes the skill's Markdown, never
code: a change that touches only a script records nothing in the ledger, and when the change
also edits SKILL.md, its checklist's `Decisions:` line names only the ledger entries.

### Ship tests for every script (and they MUST pass)

A skill that bundles Python scripts MUST also ship a `tests/` directory with pytest tests, and
those tests MUST pass before the skill is considered done. This is not optional.

- **Cover every important/main function** - each script's public/main functions need a test
  with decent coverage (happy path plus the key edge cases), not just an import smoke test.
- **Tests must pass.** Run them (`uv run --with pytest pytest tests/` or the project's runner)
  and confirm green. A skill with failing or missing tests does not ship.
- **Test by behaviour with real inputs:** build a tiny fixture project/data, run the function,
  assert on the actual output (e.g. the analyzer flags the planted case and skips the
  decorated/compiled one). Writing the tests routinely surfaces real bugs (argv ignored,
  order-sensitive regex, wrong thresholds) - fix the script, do not weaken the test.
- **Keep scripts import-safe** so they can be tested: all run-time work behind
  `if __name__ == "__main__":`, never at module top level (a script that executes on import
  cannot be unit-tested and will run side effects when imported).
- **A bundled script must IMPORT in a BARE environment.** The contribution gate (and any plain
  `pytest`) imports your test modules with the interpreter as-is - it does NOT provision a script's
  PEP 723 `dependencies`; only `uv run <script>` does. So a hard top-level `import orjson` collects
  fine under `uv run` yet fails the gate with `ModuleNotFoundError` on a clean runner. Guard every
  third-party import with a stdlib fallback (`try: import orjson ... except ModuleNotFoundError:
  import json as ...`) - keep the fast path, import anywhere. VERIFY in a fresh venv that has ONLY
  pytest, not your deps (`uv venv x && uv pip install --python x pytest && x/bin/python -m pytest`);
  your own machine having the dep installed is exactly what hides this until CI.
- A `tests/conftest.py` that puts the skill dir on `sys.path` lets tests `import <script>` by
  module name.
