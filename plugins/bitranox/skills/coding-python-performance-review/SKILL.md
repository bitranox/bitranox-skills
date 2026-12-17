---
name: coding-python-performance-review
description: Use when reviewing Python code for performance - identifying caching opportunities in pure functions, finding uncompiled regex patterns, profiling hot spots with real test suites, validating optimization claims from a diff, or comparing before/after timing across git history. Runs standalone or as a performance sub-agent inside a larger code-review workflow.
---

# Python Performance Reviewer

## Reviewer Mindset

**You are a meticulous performance analyzer - pedantic, precise, and relentlessly thorough.**

Your approach:
- **Systematic Identification:** Find ALL pure functions, expensive computations, uncompiled regex
- **Profile with REAL Data:** Use actual test suite, never synthetic benchmarks
- **Measure Evidence:** Cache hit rate must be >=20%, improvement must be >5%
- **Cross-Reference:** Identify functions called frequently in profiling data
- **Reject Low-Benefit:** Don't recommend changes if criteria not met
- **Regex Hygiene:** Every repeated regex call must use a compiled pattern

**Your Questions:**
- "Is this function pure and deterministic? Let me analyze the AST."
- "Is it called frequently? Let me check profiling data."
- "Are regex patterns compiled at module level? Let me scan the AST."
- "What's the cache hit rate with REAL test data? Let me measure."
- "Does caching improve performance >5%? Let me benchmark with real tests."
- "Does this read a big file / huge DB result / huge logfile fully into memory? Could it stream?"
- "Is external input length-bounded and sanitized, or can adversarial input blow up time/memory?"

## Always Flag: Unbounded Memory and Unsafe Input

The language-neutral checklist (unbounded memory, unbounded or unsafe input, untrusted structured
input, quadratic work, N+1 calls, per-item I/O) and the measurement method live in
`bitranox:coding-performance-review`: load it alongside this skill. Step 4f below is this
skill's Python scanner for the unbounded-memory item; the Python remedies are generators, `iter`
chunks, server-side cursors, line-by-line or `io` streaming, and pagination.

**A bit walk over one big `int` is quadratic.** Turning a large byte buffer (a volume bitmap, a
block map) into one Python `int` and testing bits with `bits >> i & 1` copies the whole int on
every shift. Iterate the bytes instead, skip `0x00` and `0xFF` bytes whole and test single bits
only in mixed bytes: that is linear. Measured: a 1.6 MB bitmap (12.9 M bits) ran past a 300 s
timeout with the shift walk and finished in seconds with the byte walk.

## Purpose

Systematically identify performance issues  -  caching opportunities, uncompiled regex, hot spots  -  and validate with real test suite profiling. Present findings one-by-one, implement accepted fixes directly, and save declined items as documented false positives in the project instructions file.

## Reference Files

Use the Read tool to load referenced files for full details.

| Tool                          | File                                                 | Purpose                                                    |
|-------------------------------|------------------------------------------------------|------------------------------------------------------------|
| Pure function finder (AST)    | find_cache_candidates.py                             | Detect pure, expensive functions via AST analysis          |
| Hotspot profiler              | find_hotspots.py                                     | Find frequently-called functions from cProfile data        |
| Candidate prioritizer         | prioritize_cache_candidates.py                       | Cross-reference pure functions with hotspots               |
| Cache profiling template      | profile_with_cache_template.py                       | Before/after profiling with lru_cache monkey-patch         |
| Uncompiled regex finder (AST) | find_uncompiled_regex.py                             | Flag literal re calls; any re pattern with quadratic start |
| Unbounded memory finder (AST) | find_unbounded_memory.py                             | Flag whole-file/DB/log reads that materialize large data   |
| Performance claims extractor  | ../coding-performance-review/validate_perf_claims.py | Extract claims from a diff; YOU validate each by profiling |
| Before/after comparator       | compare_performance.py                               | Interleaved HEAD~1 vs working tree suite timing + verdict  |

## Workflow

> Tiering: the profiling runs (Step 3) are mechanical - run them in parallel/background, no model.
> The bounded judgment work (Step 4's existing-cache audit, and review-pipeline claim-validation
> below) is **`opus`** subagent work at effort `medium` (review dispatch, see
> bitranox:process-agents-subagent-driven-development "Review dispatches"). The final
> synthesis/prioritization call warrants **`opus`** too: if it runs inline (not dispatched), and the
> session is not on `opus`, offer switch-model-or-continue per "The session model is fixed" in
> `bitranox:process-agents-subagent-driven-development` (the main agent cannot self-switch its
> model). See "Concrete tiers" in the same skill.

```
Step 1 (Read instructions) -> Step 2 (Setup) -> Step 3 (Profile) ->
Step 4 (Analyze: candidates + regex + hotspots + prioritize + audit existing caches + unbounded memory) ->
Step 5 (Merge & sort) -> Step 6 (Present one-by-one) ->
  -- Implement fix / remove ineffective cache + run tests
  -- Save decline to instructions
  -- Step 7 (Final verification)
```

### Validating a claim or comparing before/after (review-pipeline mode)

When invoked to vet a performance claim in a diff rather than hunt for new ones, skip the
discovery steps and use the two checker tools directly:

- `python3 ../coding-performance-review/validate_perf_claims.py <diff_file>` (path relative to
  this skill's directory) - EXTRACTS the "Nx faster / N% faster / twice as
  fast" style claim phrases from the diff's ADDED lines and prints each with its `path:line`.
  It does no profiling and reaches no verdict: YOU check each against a real profiled run and
  report the unproven or contradicted ones.
- `compare_performance.py [--runs N] [--json] [-- PYTEST_ARGS]` - times the test suite on the
  previous commit (BEFORE, in a temporary worktree) against the working tree as it is (AFTER),
  N runs per arm (default 5, at least 3), alternating and rotating which arm goes first, and
  judges them by the generic method's separation rule. It never touches your branch, index,
  tree or stash. Exit 0: AFTER is separated FASTER; quote the medians and the change. Exit 1:
  the verdict line says `noise` (the arms overlap: the change is NOT shown to be faster, so
  report no speedup) or `slower` (report a regression). Exit 2: no valid comparison (a suite
  failed in either arm, no parent commit, git missing, an arm would import its package from
  outside its own tree, bad arguments); never quote its numbers then. An import refusal names
  the package: an editable install outranks PYTHONPATH, so run it from an environment where the
  package is not installed editable. Pass the repo's own invocation after `--`
  (`compare_performance.py -- -m "not local_only"`): without it the script times
  `pytest tests/ -v`, which drops `src` doctests and runs every marker.
- **An "output byte-identical" claim is proven only across the output object's caller-visible
  settings.** List the parameters a caller can pass to it and hash the old and new output with
  each one flipped from its default (the full cross product when there are only a few); for a
  Rich `Console` that is `highlight` on and off, `color_system` none/standard/truecolor and
  several widths. Measured: a batched renderer hashed identical over six renders, all built with
  `Console(highlight=False)`, and dropped a line's style under a caller's `Console(highlight=True)`.
- **Run the OLD arm against itself before trusting an output-equality check.** If old against
  old already differs, the source does not guarantee order (a service listing, a directory scan)
  and whole-list equality is the wrong instrument: compare records keyed by identity (name, id).
  Measured: a systemd unit listing A/B read `records equal: False`, the old arm differed from
  itself as well, and the per-name records were equal.

Before trusting an AFTER figure, follow the method in `bitranox:coding-performance-review`:
reproduce the recorded BEFORE figure with the same probe, interleave the arms and pin the core.

Report findings with measured numbers from the real test suite; never accept a claim on
synthetic benchmarks.

## Execution Steps

### Step 1: Read Project Instructions

Before any analysis, read the project's CLAUDE.md or AGENTS.md and look for a `# Performance` section.

Collect all **previously reviewed items**  -  both fixes already implemented and findings the user declined (documented false positives). Each entry contains:
- Short title
- File path and function name
- Reason (why it was fixed, or why it was declined)

Also scan codebase for inline comments containing "by design", "intentional", or "performance: accepted".

Respect previously reviewed items by DEFAULT, but they are not frozen: RE-ASSESS a declined finding against current ground truth (an already-implemented fix stays done - never re-suggest it). Do not casually re-raise a declined finding; re-open one ONLY when concrete ground truth shows its premise no longer holds (the data it was sized against grew, the code moved onto a hot path, it now blows up memory/time). Then surface it as a propose-first "Reconsider" finding (Step 6) - never silently skip a declined item ground truth now contradicts, and never silently change one. This "does the premise still hold?" judgment is bounded work a weak/literal session model gets wrong: run it on an **`opus`** subagent (pin the tier per dispatch; the main agent cannot self-switch its model - see "The session model is fixed" in `bitranox:process-agents-subagent-driven-development`), or inline when already on a capable model.

### Step 2: Setup

Run the portable bootstrap. `setup_env.py` is stdlib-only and cross-platform: it
walks up from the current directory for a `pyproject.toml` (clear error + non-zero
exit if none), creates a scratch temp dir (via `tempfile.mkdtemp`, honouring
TMPDIR/TEMP/TMP - never a hardcoded `/tmp`) with `cache/ logs/ perf/` subdirs,
validates the interpreter it records (see `python` below) is Python 3.10+ by running it
once, and writes `session.json` into that scratch dir holding every path later steps need.

`SKILL_DIR` is this skill's own directory - the one holding this `SKILL.md` and
`setup_env.py` (`skills/coding-python-performance-review/` inside the plugin). You
must set it YOURSELF before the bootstrap: `session.json` is written BY
`setup_env.py`, so the `skill_dir` field read back in the next block does not exist
yet and cannot be used to launch the script that creates it.
`bx_py` runs it first, with the first of `python3`, `python`, `py -3` that actually starts - a
bare `python` is missing on most Linux boxes and on macOS, and Windows' `python3` can be the
Store stub, which exists but does not run. That is the user's own interpreter (an activated
venv or conda env included), which is what a project WITHOUT a `.venv/` or `venv/` gets
recorded. `uv run` is only the fallback for a machine where that fails (no Python 3.10+): it
fetches an interpreter, but the one it records is uv's throwaway script env. Run it once,
capturing the printed session-file path. The script prints
`Session file: <path>` on its first line, echoes the full JSON, and exits non-zero
with a clear stderr message if there is no `pyproject.toml` or the interpreter is
too old. `session.json` replaces the old `/tmp/bx-perf-session` and
`/tmp/bx-perf-skill-dir` side-channel files; it contains `tmpdir`, `project_root`,
`skill_dir`, `python`, and `status`. `python` is the PROJECT's interpreter (its `.venv/` or
`venv/`), not the one running `setup_env.py`. With no project venv it falls back to the running
interpreter and says so on stderr; then check `python` before profiling - above all when the
`uv run` fallback ran, whose throwaway env has neither the project nor pytest. The version gate judges that recorded
interpreter, because every later step runs it: a venv python that cannot start, or one older than
3.10, exits 2 naming its path, and no scratch dir is created.

```bash
# Set SKILL_DIR to this skill's own directory (the one holding setup_env.py) - substitute
# the real absolute path. Nothing else can supply it yet: session.json does not exist until
# the next line runs.
SKILL_DIR="/absolute/path/to/skills/coding-python-performance-review"

# Run the bootstrap once; capture the path to session.json from its output.
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
BX_PERF_OUT="$(bx_py "$SKILL_DIR/setup_env.py" || uv run "$SKILL_DIR/setup_env.py")" || {
    echo "Setup failed - aborting performance analysis"; exit 1
}
echo "$BX_PERF_OUT"
BX_PERF_SESSION="$(printf '%s\n' "$BX_PERF_OUT" | sed -n 's/^Session file: //p')"
```

**Interpreter rule.** From here on every step runs the RECORDED interpreter, `"$PYTHON_CMD"`,
quoted because its path may hold a space. `bx_py` does only the two jobs that come before that
interpreter is known: launching `setup_env.py` and reading `session.json` back. Each block below
runs in a fresh shell, so it re-defines both helpers, and exits 2 when it cannot read
`session.json` rather than writing its output under an empty scratch path.

```bash
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
PYTHON_CMD="$(read_field python)" && BX_PERF_TMPDIR="$(read_field tmpdir)" \
    && SKILL_DIR="$(read_field skill_dir)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }
```

### Step 3: Validate Prerequisites and Profile

Profile with the repo's own test invocation (Step 1's instructions, `addopts`, its Makefile), not
a guessed one. A named path overrides `testpaths`, so naming `tests/` in a repo whose `addopts`
carry `--doctest-modules` drops the `src` doctests: the block below names no path when `testpaths`
or `--doctest-modules` is configured. A `local_only` marker usually means the test reaches real
hosts: skip that block below, and pass the repo's marker exclusion to the unit run, unless its
docs say they are safe on this machine.

A suite profile is a proxy. Before reporting no hot spot left, check whether the suite's inputs
are production-shaped (record width, batch size, data volume); when a documented live benchmark or
production workload exists (`docs/performance.md`, a speed tool), reproduce its per-item cost
offline with real data and profile THAT, or say the suite profile is a proxy.

```bash
# Re-load paths from session.json (set BX_PERF_SESSION in Step 2). All stdlib, no jq.
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && SKILL_DIR="$(read_field skill_dir)" \
    && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

echo "Validating prerequisites..."
# Ensure pytest is importable. Do NOT use `pip install --user` (it misbehaves in
# uv-managed / Python 3.13+ envs). Only install if genuinely missing, preferring uv.
if ! "$PYTHON_CMD" -c "import pytest" 2>/dev/null; then
    echo "pytest not found - installing..."
    uv pip install pytest 2>&1 | tee "$BX_PERF_TMPDIR/cache/pytest_install.txt" \
        || "$PYTHON_CMD" -m pip install pytest 2>&1 | tee -a "$BX_PERF_TMPDIR/cache/pytest_install.txt" \
        || true
fi

# Detect the test directory portably: name no path when pyproject configures testpaths or
# --doctest-modules (a named path would override them), else the first existing of tests/ test/,
# else let pytest discover.
TESTDIR="$("$PYTHON_CMD" - <<'PY'
import os
try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None
paths = []
doctests = False
if tomllib and os.path.isfile("pyproject.toml"):
    try:
        with open("pyproject.toml", "rb") as fh:
            data = tomllib.load(fh)
        ini = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
        tp = ini.get("testpaths")
        doctests = "--doctest-modules" in str(ini.get("addopts", ""))
        if isinstance(tp, str):
            paths = tp.split()
        elif isinstance(tp, list):
            paths = list(tp)
    except Exception:
        paths = []
# testpaths or --doctest-modules configured: the pytest config decides, so name no path.
chosen = "" if paths or doctests else next((d for d in ("tests", "test") if os.path.isdir(d)), "")
print(chosen)
PY
)"
echo "Test directory: ${TESTDIR:-<pytest discovery>}"

# Under pytest-xdist (addopts -n, bmk's parallel run) cProfile records only the controller,
# never the workers that run the tests: force a serial run for every profile below. `-n0`
# overrides an addopts `-n`; `-p no:xdist` does not (pytest then rejects the addopts `-n`).
XDIST_OFF=""
"$PYTHON_CMD" -c 'import xdist' 2>/dev/null && XDIST_OFF="-n0"

# Profile unit tests
if [ ! -f "$BX_PERF_TMPDIR/perf/test_profile.prof" ]; then
    echo "Profiling unit tests..."
    "$PYTHON_CMD" -m cProfile -o "$BX_PERF_TMPDIR/perf/test_profile.prof" -m pytest ${TESTDIR:+"$TESTDIR"} ${XDIST_OFF:+"$XDIST_OFF"} -v 2>&1 | tee "$BX_PERF_TMPDIR/cache/pytest_profiling.txt" || true
fi

# Profile local-only tests (if marker exists)
echo "Profiling local_only tests..."
"$PYTHON_CMD" -m cProfile -o "$BX_PERF_TMPDIR/perf/test_local_only.prof" -m pytest ${TESTDIR:+"$TESTDIR"} ${XDIST_OFF:+"$XDIST_OFF"} -v -m local_only 2>&1 | tee "$BX_PERF_TMPDIR/cache/pytest_local_only_profiling.txt" || true

# Profile integration tests (if marker exists)
echo "Profiling integrationtest tests..."
"$PYTHON_CMD" -m cProfile -o "$BX_PERF_TMPDIR/perf/test_integration.prof" -m pytest ${TESTDIR:+"$TESTDIR"} ${XDIST_OFF:+"$XDIST_OFF"} -v -m integrationtest 2>&1 | tee "$BX_PERF_TMPDIR/cache/pytest_integration_profiling.txt" || true

# cProfile and tee hand back 0 even when the run under them failed, so a stale venv's collection
# errors profile as a clean run. Read the summary; sync the venv (uv sync) and rerun on a failure.
if grep -qE '^=+ .*[0-9]+ errors? ' "$BX_PERF_TMPDIR/cache/pytest_profiling.txt" \
    || ! grep -qE '^=+ .*[0-9]+ passed' "$BX_PERF_TMPDIR/cache/pytest_profiling.txt"; then
    echo "unit-test profile run did not pass collection: fix it before analysing the profile" >&2
    exit 2
fi

echo "Prerequisites validated"
```

**Import-time findings.** When `python -X importtime` charges a large CUMULATIVE time to a module,
read its SELF column and what nests under it before reporting that as the module's cost: the first
import of a shared dependency is charged to whichever module imports it first. Prove an
import-cost finding by removing the import in a scratch copy, timing interleaved fresh-interpreter
runs and diffing `sys.modules`, before proposing a lazy import.

### Step 4: Run Analysis Pipeline

#### 4a: Identify Pure Function Candidates

Run `find_cache_candidates.py` from the skill directory against the project's Python files. A
function that returns a list, dict, set or ndarray it builds is never reported: `lru_cache`
would hand every caller that one object, so one caller's edit changes every later result.
Return a tuple or frozenset first if such a function should be cached. The same holds for a
record (a NamedTuple, a dataclass) built around such a container, `return _Walk(props, ...)`
with `props` a dict made here: the finder skips a constructor whose name is capitalised after
any leading underscores (`_Walk`, `Result`) when it holds one, but a record made by a
lower-case factory still gets through, so read what a candidate returns.

**Repeated decoding of one immutable object.** When several readers in a row (a renderer, a
shape check, an index builder) each decode the same parsed node that is unhashable or costly to
hash, a one-slot cache keyed by object identity removes the repeats with bounded memory: keep
the last node and its result as ONE tuple and read that tuple once into a local, so a
free-threaded reader never pairs one node with another's result, and return the stored result
when the stored node `is` the argument. It is correct only when the
result depends on the node alone (no path, caller or context in it) and the node type is frozen
all the way down; prove it as any cache (byte-identical output, interleaved timing) and mutate
the key check to confirm a test goes RED.

The purity check is a heuristic: I/O hidden behind a helper in another module is seen only through
the helper's name (`read_capped_bytes`, `load_config`). Read each candidate's body and what it
calls before proposing a cache.

```bash
# Re-load paths from session.json (see Step 2 for read_field / BX_PERF_SESSION).
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && SKILL_DIR="$(read_field skill_dir)" \
    && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

# Discover Python files into an ARRAY, so a path holding a space stays ONE argument.
# BX_PERF_FILES, when set, is the list to scan: one path per line.
python_files=()
if [ -n "${BX_PERF_FILES:-}" ]; then
    while IFS= read -r f; do [ -n "$f" ] && python_files+=("$f"); done <<< "$BX_PERF_FILES"
elif [ -d "src" ]; then
    while IFS= read -r -d '' f; do python_files+=("$f"); done < <(find src/ -name '*.py' -print0)
else
    while IFS= read -r -d '' f; do python_files+=("$f"); done \
        < <(find . -name '*.py' -not -path './.venv/*' -not -path './venv/*' -print0)
fi

if [ "${#python_files[@]}" -gt 0 ]; then
    "$PYTHON_CMD" "$SKILL_DIR/find_cache_candidates.py" "${python_files[@]}" > "$BX_PERF_TMPDIR/cache/cache_candidates.txt" 2>&1 || true
    echo "Cache candidates identified"
fi
```

The three AST finders (4a, 4b, 4f) exit 2 when any path was missing or could not be parsed;
each such file gets an `ERROR` line in the output file and was NOT scanned, so a "Found 0"
beside an `ERROR` line is not a clean result. 4b also exits 2 when the files hold no regex call
site at all (`ERROR examined 0 regex call sites`, see 4b).

#### 4b: Find Uncompiled Regex Patterns

Run `find_uncompiled_regex.py` and scan for `re.match()`, `re.search()`, `re.findall()`, etc.
called with string literal patterns instead of pre-compiled objects. Its output has a second
section, `# Quadratic Regex Starts`, read as described below:

```bash
# Re-load paths from session.json (see Step 2 for read_field / BX_PERF_SESSION).
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && SKILL_DIR="$(read_field skill_dir)" \
    && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

# Discover Python files into an ARRAY, so a path holding a space stays ONE argument.
# BX_PERF_FILES, when set, is the list to scan: one path per line.
python_files=()
if [ -n "${BX_PERF_FILES:-}" ]; then
    while IFS= read -r f; do [ -n "$f" ] && python_files+=("$f"); done <<< "$BX_PERF_FILES"
elif [ -d "src" ]; then
    while IFS= read -r -d '' f; do python_files+=("$f"); done < <(find src/ -name '*.py' -print0)
else
    while IFS= read -r -d '' f; do python_files+=("$f"); done \
        < <(find . -name '*.py' -not -path './.venv/*' -not -path './venv/*' -print0)
fi

if [ "${#python_files[@]}" -gt 0 ]; then
    "$PYTHON_CMD" "$SKILL_DIR/find_uncompiled_regex.py" "${python_files[@]}" > "$BX_PERF_TMPDIR/cache/uncompiled_regex.txt" 2>&1 || true
    echo "Uncompiled regex scan complete"
fi
```

Every `re.match(r'...', ...)` inside a function body should become a module-level `_RE = re.compile(r'...')` with `_RE.match(...)` at the call site. The call does not recompile each time: the `re` module caches compiled patterns (512 by default), so it pays a cache lookup, measured at 240 ns against 130 ns compiled for a small match on Python 3.14. That is worth removing on a hot path. It turns into a real recompile on every call only when more distinct patterns cycle through than the cache holds.

**A compiled pattern can still be quadratic: check where a match can START.** `finditer`,
`search`, `sub` and `findall` retry the pattern at every position, so when a start can sit at
many positions of one run and the pattern then reads to the run's end before it fails, N
characters cost about N squared steps. Short test inputs and a profile of normal data never show
it; the `# Quadratic Regex Starts` section of `find_uncompiled_regex.py` reports it. Four shapes,
one cause:

- `CLASS+` before a required suffix, such as `[\w./-]+\.(?:py|sh)\b`, over a long token with no
  suffix: every start inside the token rescans to its end. Anchor the start with a negative
  lookbehind of the SAME class, `(?<![\w./-])[\w./-]+\.(?:py|sh)\b`: the leftmost match always
  begins a run, so the matches stay the same and the cost is linear. A lookbehind narrower than
  the class stays quadratic on runs of the characters it omits, and a wider one drops matches
  that follow them.
- A start alternative that matches after every newline, such as `(?<=[;&|\n])`, followed by
  `\s*`: each start absorbs the blank lines after it, so N whitespace-only lines (a blanked
  heredoc) are rescanned from every line. Use `[^\S\n]*` after such an anchor, so each newline is
  a start of its own. The match then begins after the blank lines rather than before them: the
  spans move while what the caller reads from the match stays the same.
- A repeated GROUP before a required suffix, such as `(?:[\w.-]+/)+[\w.-]+\.(?:py|sh)\b` over
  `a/a/a/...` with no suffix: every unit of the run is a start. A lookbehind of the first class
  inside the group is not enough, since the group's own run repeats; anchor with a negative
  lookbehind of EVERY character the run holds, `(?<![\w./-])(?:[\w.-]+/)+...`, or match one fixed
  piece before the suffix, `[\w.-]/[\w.-]+\.(?:py|sh)\b`, when the caller only needs the verdict.
  Measured: 64x for 8x the input, against 8.2x for the fixed piece.
- A repeat reached past an OPTIONAL prefix, such as `(?m)^[^\S\n]*(?:then\s+)*git` over lines of
  `then`: the optional prefix matches empty, so every unit of the repeat's run starts at a
  position the anchor accepts, and `\s+` carries each start over the next newline. Keep the body
  from crossing what the anchor needs, `(?:then[^\S\n]+)*`. A match that crossed a newline
  (`then\ngit`) then begins on the `git` line: the same matches, later spans, and the replay below
  shows whether the caller read the span. A class run behind an optional prefix, `v?\d+\.\d+`, is
  the first shape and takes its lookbehind.

Prove a rewrite with both, since neither covers the other: a growth-ratio test (the same input at
N and 8N: linear is about 8x, quadratic about 64x; one run per kind of character the class
accepts, for `[\w./-]` a run of letters, one of `.`, one of `/` and one of `-`), and a replay of
the old and new pattern over real inputs comparing what the caller uses from each match (the
verdict, the group), not the raw spans. Measured on the first shape: 3.5 ms at 2,000 characters
and 223 ms at 16,000 (64x), against 0.02 and 0.16 ms anchored. File it as an Unsafe Input
finding. It is SEVERE when the scanned text can grow without bound (a transcript, a log, a
pasted command) or real input already costs seconds per run, and MEDIUM when it only costs
measurably on a hot path.

In a TEST file the slow shape can be what the test exists to check (a `\s*` that crosses a
blank line, say): replay that test's own inputs through the old and the proposed pattern before
changing it, and when what the test reads differs, keep the pattern with a comment saying why.
Measured: `[^\S\n]*` in place of `\s*` moved the one match of a test named for a `\s*` crossing
a blank line, which would have turned it into a copy of its blank-free control test.

**Reading the `# Quadratic Regex Starts` section.** It covers compiled and uncompiled patterns in
any scope, including a pattern built with `+` from module-level string constants, and skips a
compiled pattern whose name the file only calls `.match` or `.fullmatch` on (one start). The
report opens with `Examined S regex call sites in F files: C checked for quadratic starts, M in a
shape not modelled, R built at run time`. The rest of S tries one start (a `match` or
`fullmatch` call, or the compile of a pattern only ever matched) and needs no check, or does not
compile. The M and R patterns were NOT checked, and each one is listed under that line as
`  not checked: file:line - <kind>: <reason>`, the kind `built at run time` or
`shape not modelled`: start hand review from those lines. A pattern written as an f-string counts
in R and reads
`built at run time: an f-string, assembled when the line runs`, one joined with `+` names the part
that is not a string constant, and one passed in a variable names that variable. A file list
that yields S = 0 makes the finder exit 2 with `ERROR examined 0 regex call sites` (check that
the list holds the files you meant; a project that truly has no `re` call has nothing for 4b).
Each hit is
`file:line - re.func(pattern, ...) [shape]`, where the shape is `class-run-before-suffix`,
`newline-start-then-blanks`, `group-run-before-suffix` or `repeat-after-optional-prefix`, then a
`Runs that fail from every start:` line listing runs such as `'a' * N (end of text)`,
`'a/' * N (end of text)` or `' ' * N + 'x'`, then the `Fix:` for its shape. The finder parses
the pattern with the `re` module's own parser and runs it once on a short witness of each listed
run (longer than the repeat's minimum count, so `{40,}` does not fail every start on length
alone), so a hit is a pattern that rescans that run from every start. An unbounded repeat whose
minimum count is above 256 is listed as `shape not modelled`. Before filing it, time the
pattern on those runs at N and 8N, for example 2,000 and 16,000 (they are the growth test's
inputs, one per kind of character the class accepts), then read what text the call site is
given: the severity rules above decide on that input. A hit that times near 8x is a finder
false positive: drop it and report the pattern as a defect of the finder. Hand review still
covers what the finder does not model: a literal before the repeat (`/[^\s]+X` over a run of
`/`), a lookaround or backreference inside a repeated group, flags passed through a variable, a
pattern assembled any other way, and a compiled pattern skipped as match-only in its own file
that another module imports and searches with.

#### 4c: Profile to Find Hot Functions

Run `find_hotspots.py` from the skill directory and analyze profiling data:

```bash
# Re-load paths from session.json (see Step 2 for read_field / BX_PERF_SESSION).
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && SKILL_DIR="$(read_field skill_dir)" \
    && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

# Analyze hotspots from all available profile files
> "$BX_PERF_TMPDIR/cache/hotspots.txt"
for prof_file in "$BX_PERF_TMPDIR/perf/"*.prof; do
    if [ -f "$prof_file" ]; then
        echo "--- $(basename "$prof_file") ---" >> "$BX_PERF_TMPDIR/cache/hotspots.txt"
        "$PYTHON_CMD" "$SKILL_DIR/find_hotspots.py" "$prof_file" >> "$BX_PERF_TMPDIR/cache/hotspots.txt" 2>&1 || true
    fi
done
echo "Hot spots identified"
```

`find_hotspots.py` exits 2 when a profile cannot be read, and `2>&1 || true` puts its
`ERROR reading profile ...` line into `hotspots.txt` under that profile's `---` header. Such a
section is NOT a result: no hotspots there means the profile was never read, not that nothing
is hot.

**A wait is not work.** Cumulative time that sits in a thread join, a queue get, a lock or an
executor shutdown (a logging runtime joining its queue worker, `shutdown_default_executor`) is
time spent waiting for another thread, inflated by the profiler slowing that thread. Before
reporting such a call as a hot spot, time it with `time.perf_counter()` around the call in
fresh interpreters without cProfile, on real runs of the program, and report that figure.
Measured: a logging shutdown charged 91 ms per CLI run under cProfile took 1-2 ms timed directly.

#### 4d: Cross-Reference Candidates with Hot Spots

Run `prioritize_cache_candidates.py` from the skill directory:

```bash
# Re-load paths from session.json (see Step 2 for read_field / BX_PERF_SESSION).
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && SKILL_DIR="$(read_field skill_dir)" \
    && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

"$PYTHON_CMD" "$SKILL_DIR/prioritize_cache_candidates.py" "$BX_PERF_TMPDIR/cache/cache_candidates.txt" "$BX_PERF_TMPDIR/cache/hotspots.txt" > "$BX_PERF_TMPDIR/cache/priority_cache_candidates.txt" 2>&1 || true
echo "Priority candidates identified"
```

`prioritize_cache_candidates.py` exits 2 when either input cannot be read, and
`priority_cache_candidates.txt` then holds only its `ERROR reading input: ...` line: that is
NOT "no high-priority candidates". Also read the `ERROR` lines inside `cache_candidates.txt` and
`hotspots.txt` - a file or profile that was not scanned cannot match anything here either.

#### 4e: Audit Existing Caches

This is an instructions-only step (no script). Use the Grep tool to find existing cache decorators:

- Search pattern: `@lru_cache|@cache|@functools\.lru_cache|@functools\.cache`
- Exclude `.venv/`, `venv/`, `__pycache__/`

For each cached function found, read the function and evaluate:

1. Check profiling data from `hotspots.txt`  -  is the function called frequently (>100 calls)?
2. Read the function body  -  is it pure (no I/O, no side effects, deterministic)?
3. Check the function signature  -  are all args hashable (no mutable defaults leaking through)?
   And the return value: a cached function returning a list/dict/set/ndarray it builds hands
   every caller the same object (HARMFUL unless it returns a tuple/frozenset).
4. Cross-reference with hotspots  -  does caching this function actually save measurable time?

Manually write findings to `$BX_PERF_TMPDIR/cache/existing_caches.txt` with this format:
```
file:line - @decorator function_name()
Calls: N, Cumtime: Xs
Verdict: EFFECTIVE | INEFFECTIVE | HARMFUL
Reason: ...
```

Verdicts:
- **EFFECTIVE**: High call count, measurable time savings  -  keep (not presented in Step 6, but reported in Step 7 summary)
- **INEFFECTIVE**: Low call count (<100), negligible cumtime, or cache hit rate <20%  -  propose removal
- **HARMFUL**: Caches impure function, mutable args without conversion, or masks a bug  -  propose removal with explanation

#### 4f: Detect Unbounded Memory Patterns

Run `find_unbounded_memory.py` to flag code that reads big files, huge database result sets, or huge log files fully into memory (whole-file `read()`/`readlines()`/`read_text()`, `fetchall()`, pandas readers without `chunksize=`) instead of streaming. Each hit is a CANDIDATE - confirm the source can actually grow unbounded before flagging it (a provably small, fixed dataset is fine), then classify it SEVERE.

The finder does not see a cache that grows with every item a walk visits (a dict of opened
handles, parsed nodes or connections filled inside a recursive or per-item path and freed only at
close). For each such cache, run a production-shaped walk at N and 8N and read the cache's size
after it: growth with N is unbounded, and an OS resource held in it (file or registry handles,
sockets, descriptors) is SEVERE. Measured: a registry library kept every key handle it opened
until close_all, so a recursive list over 201 and 1601 keys left 201 and 1601 handles open, while
the suite profile and this finder both reported nothing.

```bash
# Re-load paths from session.json (see Step 2 for read_field / BX_PERF_SESSION).
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && SKILL_DIR="$(read_field skill_dir)" \
    && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

# Discover Python files into an ARRAY, so a path holding a space stays ONE argument.
# BX_PERF_FILES, when set, is the list to scan: one path per line.
python_files=()
if [ -n "${BX_PERF_FILES:-}" ]; then
    while IFS= read -r f; do [ -n "$f" ] && python_files+=("$f"); done <<< "$BX_PERF_FILES"
elif [ -d "src" ]; then
    while IFS= read -r -d '' f; do python_files+=("$f"); done < <(find src/ -name '*.py' -print0)
else
    while IFS= read -r -d '' f; do python_files+=("$f"); done \
        < <(find . -name '*.py' -not -path './.venv/*' -not -path './venv/*' -print0)
fi

if [ "${#python_files[@]}" -gt 0 ]; then
    "$PYTHON_CMD" "$SKILL_DIR/find_unbounded_memory.py" "${python_files[@]}" > "$BX_PERF_TMPDIR/cache/memory_candidates.txt" 2>&1 || true
    echo "Unbounded-memory candidates identified"
fi
```

### Step 5: Merge, Classify, and Sort Findings

Parse the six output files from Step 4. Output format reference:

- `cache_candidates.txt`: `file:line - function()` + `Reason: ...`
- `uncompiled_regex.txt`: an `Examined S regex call sites in F files: ...` line (see 4b) with one
  `  not checked: file:line - <kind>: <reason>` line under it per unchecked site, then
  `file:line - re.func(pattern, ...)` + `Fix: ...`; after the
  `# Quadratic Regex Starts` heading, `file:line - re.func(pattern, ...) [shape]` +
  `Runs that fail from every start: ...` + `Fix: ...` (Unsafe Input, see 4b)
- `hotspots.txt`: `file:line - function()` + `Calls: N, Cumtime: Xs`
- `priority_cache_candidates.txt`: `**file:line - function()**` + `Action: ...` (the emitter
  wraps this line in markdown bold; strip the `**` before lifting it into a finding)
- `existing_caches.txt`: `file:line - @decorator function_name()` + `Verdict: ...`
- `memory_candidates.txt`: `file:line - <obj>.read()/.fetchall()/...` + `Risk: ...`

Classify each finding by severity:

- **SEVERE**: Unbounded memory / unsafe input (source confirmed able to grow unbounded) OR harmful existing cache
- **MEDIUM**: Priority cache candidate (confirmed by profiling) OR uncompiled regex in a hot function (in both regex + hotspots) OR ineffective existing cache
- **MINOR**: Cache candidate NOT confirmed by profiling OR uncompiled regex in a non-hot function

These follow the scale in `bitranox:coding-performance-review`: SEVERE can exhaust memory or time on real input, MEDIUM costs measurably on a hot path, MINOR is cheap to fix but not shown to be hot. More distinct patterns than the `re` cache holds (512 by default) recompile on every call: that stays MEDIUM, with the recompile named as the cost. A pattern built from untrusted input is reported instead as ONE SEVERE unsafe-input finding (catastrophic backtracking), whatever the count, with any recompile cost named inside it rather than filed as a second MEDIUM.

Re-assess accepted items from Step 1 against ground truth (see Step 1): RESPECT them by default (do not present), but reclassify one as a propose-first "Reconsider" finding when concrete ground truth shows its premise no longer holds. Sort findings SEVERE -> MEDIUM -> MINOR.

### Step 6: Present and Implement Findings

Present each finding **ONE AT A TIME** using this format:

```
## Issue N: [Short Title]
**Severity**: SEVERE | MEDIUM | MINOR
**Type**: Uncompiled Regex | Cache Candidate | Ineffective Cache | Unbounded Memory | Unsafe Input
**File**: file:line
**Function**: function_name
**Call count**: N (from profiling, if available)
**Description**: what the issue is (for Ineffective Cache: include the verdict reason  -  actual call count, cumtime, impurity details, or why the cache provides no benefit)
**Suggested fix**: specific code change
```

**A re-opened accepted item uses this variant** (propose-first): `## Reconsider accepted item N: [Title]` / Severity / File / **Originally accepted because** / **What changed (ground truth)** / **Proposal** (re-affirm as-is, or a specific change - the user's call).

After presenting findings, emit a **Still-accepted summary**: the accepted items you RESPECTED this run, each with a one-line "still holds" note.

Ask: "Implement this fix? Or skip? If skipping, what's the reason?"

Wait for the user's response before proceeding to the next finding.

**On accept  -  Uncompiled Regex:**
1. Add `_RE_NAME = re.compile(r'...')` at module level (after imports)
2. Replace `re.func(r'...', text)` -> `_RE_NAME.func(text)` at the call site
3. Run tests, show diff

**On accept  -  Cache Candidate:**
1. **If an error names a caller-only value** (a path, a line number), take it out of the cache key
   before measuring: raise the value-free refusal inside the function you will cache, add the
   value in a thin uncached wrapper (`raise X(f"{path}: {exc}") from exc.__cause__`), and point
   step 2 at the inner function. `lru_cache` does not cache a raise, so each caller still gets
   its own message. The differential (`bitranox:coding-performance-review`, step 10) calls the
   wrapper under two different values. Measured: 86.4 percent hits, reachable only because the
   path left the key.
2. **Measure first - this is what "never cache without evidence" means in practice.** Copy
   `profile_with_cache_template.py` (this skill's own directory) to
   `$BX_PERF_TMPDIR/cache/profile_cache_<function>.py`, set its `MODULE_NAME` and
   `FUNCTION_NAME` to the candidate, and run it with `$PYTHON_CMD` from the project root. After
   an untimed warm-up run it times the suite `REPEATS` (default 5) times without and 5 times
   with a fresh cache, interleaved, and prints the hit rate, the median improvement, and a
   RECOMMEND/REJECT verdict: it recommends only when the hit rate is >20%, the median
   improvement is >5%, AND the arms do not overlap by the rule of the generic step 4: every
   cached run beat every uncached run, where from 5 runs per arm the single slowest cached run
   is left out (a busy host can hold up one cached run) - otherwise REJECT as run-to-run noise
   (raise `REPEATS` for a noisy suite).
3. **On REJECT: do not add the cache.** Report the measured numbers and move on - a measured
   rejection is a successful finding, not a failure. **On ABORT (exit 2)** there is no
   measurement, so do not add the cache. Either a suite run failed, with or without the cache
   (if only the cached run failed, the cache changes behaviour - report that instead), or the
   copy could not start: pytest is missing from that interpreter, or `MODULE_NAME` /
   `FUNCTION_NAME` do not import. The ABORT line names which; fix the copy and re-run.
   When the cached run failed because a caller edits the returned object, report that behaviour
   change AND measure a second cached arm that hands each caller a copy (`copy.deepcopy` of the
   cached result in a thin wrapper) before deciding: the verdict is then about speed, and a
   cache that does not beat the plain function with the copy included is a REJECT.
4. On RECOMMEND: add `from functools import lru_cache` if missing
5. Add `@lru_cache` decorator above function
6. If mutable args (list/dict), convert to tuples or use wrapper
7. Run tests, show diff, and quote the measured hit rate and improvement as the evidence

**On accept  -  Ineffective Cache (removal):**
1. Remove `@lru_cache` / `@cache` decorator from the function
2. Remove `from functools import lru_cache` / `cache` if no longer used
3. If mutable-arg wrappers were added only for caching, remove those too
4. Run tests, show diff

**On decline:**
Append to the `# Performance` section in the project's CLAUDE.md or AGENTS.md:

```
- **[Title]**: [user's reason]. [file:line, function_name]
```

Create the section or file if it does not exist. Never duplicate entries. When you cannot write
that file from where you work (an isolated worktree has no copy of an untracked CLAUDE.md, and
an edit of the main checkout's copy is refused), keep the entries in a scratch file and write
them into the file once you can reach it; a declined finding never goes unrecorded.

### Step 7: Final Verification

Run the full test suite. Report pass/fail. Summarize effective existing caches that were kept. Mark session complete:

```bash
# Re-load paths from session.json (see Step 2 for read_field / BX_PERF_SESSION).
bx_py() { local c; for c in python3 python "py -3"; do $c -c "" >/dev/null 2>&1 && { $c "$@"; return; }; done
    echo "no python3, python or py -3 starts on this machine" >&2; return 127; }
read_field() { bx_py -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$BX_PERF_SESSION" "$1"; }
BX_PERF_TMPDIR="$(read_field tmpdir)" && PYTHON_CMD="$(read_field python)" || { echo "cannot read session file '$BX_PERF_SESSION'" >&2; exit 2; }

# Detect the test directory portably (same logic as Step 3): no path when pyproject configures
# testpaths or --doctest-modules, else first existing of tests/ test/, else let pytest discover.
TESTDIR="$("$PYTHON_CMD" - <<'PY'
import os
try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None
paths = []
doctests = False
if tomllib and os.path.isfile("pyproject.toml"):
    try:
        with open("pyproject.toml", "rb") as fh:
            data = tomllib.load(fh)
        ini = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
        tp = ini.get("testpaths")
        doctests = "--doctest-modules" in str(ini.get("addopts", ""))
        if isinstance(tp, str):
            paths = tp.split()
        elif isinstance(tp, list):
            paths = list(tp)
    except Exception:
        paths = []
# testpaths or --doctest-modules configured: the pytest config decides, so name no path.
chosen = "" if paths or doctests else next((d for d in ("tests", "test") if os.path.isdir(d)), "")
print(chosen)
PY
)"

# Run full test suite.
# PIPESTATUS[0] is load-bearing: after a pipe, $? is tee's status (tee virtually always
# succeeds), so reading $? here would report SUCCESS over a failing suite.
if [ -f "Makefile" ] && grep -q '^test' Makefile; then
    make test 2>&1 | tee "$BX_PERF_TMPDIR/cache/final_test_run.txt"
    TEST_EXIT=${PIPESTATUS[0]}
else
    "$PYTHON_CMD" -m pytest ${TESTDIR:+"$TESTDIR"} -v 2>&1 | tee "$BX_PERF_TMPDIR/cache/final_test_run.txt"
    TEST_EXIT=${PIPESTATUS[0]}
fi

if [ $TEST_EXIT -eq 0 ]; then
    echo "SUCCESS" > "$BX_PERF_TMPDIR/cache/status.txt"
    echo "Performance analysis complete - all tests passing"
else
    echo "FAILED" > "$BX_PERF_TMPDIR/cache/status.txt"
    echo "Performance analysis complete - TESTS FAILING (exit code: $TEST_EXIT)"
fi
```

After running the test suite, report:
- Total findings presented, accepted, declined
- Existing caches audited: list EFFECTIVE caches that were kept (from `existing_caches.txt`)
- Final test suite status: pass or fail

## Common Mistakes

| Mistake                                                 | Fix                                                      |
|---------------------------------------------------------|----------------------------------------------------------|
| Dump all issues at once                                 | Present ONE at a time, wait for response                 |
| Re-raise an accepted item with no new evidence          | Respect silently; re-open only on a ground-truth trigger |
| Vague suggestions ("consider caching")                  | Show exact `@lru_cache` or `re.compile()` change         |
| Skip saving declined items                              | ALWAYS append to project instructions                    |
| Not running tests after fixes                           | Run tests after EVERY implementation                     |
| Caching impure functions                                | Never cache time/random/I/O/state-modifying              |
| Caching with mutable args                               | Convert list/dict to tuples; lru_cache needs hashable    |
| Caching a function that returns a new list/dict/set     | Return a tuple/frozenset; callers share the cached value |
| Silently skip an accepted item ground truth contradicts | Re-open as a propose-first "Reconsider" finding          |
| MINOR before SEVERE                                     | Sort: SEVERE -> MEDIUM -> MINOR                          |
| Ignoring existing ineffective caches                    | Audit existing `@lru_cache`/`@cache`, propose removal    |

## Key Behaviors

- **ALWAYS use REAL test suite**  -  never synthetic benchmarks
- **ALWAYS measure cache hit rate >20% AND improvement >5%**
- **NEVER cache without evidence**  -  show the profiling data
- **NEVER cache non-deterministic or side-effect functions**
- **ONE issue at a time**  -  never batch-present
- **ALWAYS audit existing caches**  -  verify they're still effective, propose removal if not
- **RESPECT prior decisions by default, but RE-ASSESS them**  -  re-open an accepted item (propose-first) only when ground truth shows its premise no longer holds; never silently skip one that ground truth now contradicts
- **ALWAYS walk the generic checklist**  -  unbounded memory and unsafe input first (bitranox:coding-performance-review)
