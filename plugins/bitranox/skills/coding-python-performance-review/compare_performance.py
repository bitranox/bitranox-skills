#!/usr/bin/env python3
"""Interleaved before/after test-suite timing, judged by the arm-separation rule.

BEFORE is the parent commit (HEAD~1), checked out in a temporary detached worktree; AFTER is
the working tree as it is, uncommitted changes included. The suite runs N times per arm,
alternating between the arms and rotating which one goes first each round, and the verdict
says whether AFTER is separated from BEFORE by the generic coding-performance-review step 4
rule. The user's branch, index, working tree and stash are never touched.

Usage: python compare_performance.py [--runs N] [--json] [-- PYTEST_ARGS ...]

  --runs N   runs per arm, at least 3, default 5 (from 5 the faster arm's single slowest run
             is left out before the arms are compared)
  --json     print one JSON envelope {ok, command, data, skipped} on stdout; on failure it
             still prints one, with ok false and the error
  -- ARGS    replaces the default test path and flags in both arms; pass the repo's own
             invocation, for example ``-- -m "not local_only"``: naming no path keeps its
             ``testpaths`` and ``addopts``, which a named ``tests/`` would drop. Without
             ``--`` it times ``pytest tests/ -v``.

Exit codes: 0 AFTER is separated FASTER than BEFORE; 1 it is not (the verdict line says noise
or slower); 2 no valid comparison - not a git repository, no commits, no parent commit, git
missing, the temporary worktree could not be made, a suite run failed in either arm (a failing
suite's timing measures nothing), an arm would import its package from outside its own tree,
or bad arguments.

Cross-platform (Windows/macOS/Linux): pure standard library, invoked by the agent as
`python compare_performance.py`, so it does not depend on bash. Timing uses a monotonic clock;
tests run via `python -m pytest` with the interpreter running this script.

Decisions:
- The old state gets its own worktree instead of a stash and checkout of the user's tree. A
  stash and checkout needed a restore after every run and a recovery report whenever the
  restore failed (a suite that recreated an untracked file, a Ctrl-C); a worktree leaves the
  user's tree alone, and cleaning up is one ``git worktree remove --force`` of the exact path
  this run made (never ``prune``, which can drop other sessions' worktrees).
  Pinned by test_leaves_branch_index_tree_stash_and_worktrees_as_found and
  test_ctrl_c_during_a_before_run_removes_the_temporary_worktree.
- Each arm must import its OWN code. Both arms get their tree's ``src`` (when present) and root
  prepended to PYTHONPATH, and before any timing a probe in each arm resolves every top-level
  package of that tree and refuses (exit 2) when one resolves outside it: an editable install
  made by setuptools puts a finder on sys.meta_path that outranks PYTHONPATH, and the BEFORE
  arm would then time the AFTER code and report a plausible tie. Pinned by
  test_each_arm_imports_the_package_from_its_own_tree and
  test_a_finder_that_points_the_before_arm_at_the_after_code_exits_2.
- Rounds alternate the arms and rotate which goes first (BEFORE,AFTER then AFTER,BEFORE), so
  neither the clock nor a warm-up ramp lands on one arm. Pinned by
  test_rounds_alternate_and_rotate_which_arm_goes_first and
  test_runs_interleave_and_rotate_and_before_runs_the_parent_commit.
- The verdict is one-sided per direction with the generic step 4 rule (``separated``): faster
  when AFTER without its slowest run (from 5 runs) beats every BEFORE run, slower in the mirror
  case, else noise. ``separated`` copies ``assess()`` in profile_with_cache_template.py, which
  is copied into user projects and so cannot be imported here; pinned by test_verdict and
  test_the_separation_rule_matches_the_cache_template.
- Exit 1 covers both noise and slower: the question the script answers is whether the change
  made the suite faster, and the verdict line tells the two apart.
- Rejected: one run per arm, the earlier design. A single all-BEFORE-then-all-AFTER pair is
  confounded with the clock and has no spread to judge against.
"""
import json
import os
import subprocess
import sys
import time

COMMAND = "compare_performance"
DEFAULT_RUNS = 5
MIN_RUNS = 3
LEAVE_ONE_OUT_FROM = 5

# Run inside each arm with that arm's interpreter, environment and cwd: where does each named
# package import from? Printed as JSON, a None origin meaning it does not import at all.
_IMPORT_PROBE = (
    "import importlib.util, json, sys\n"
    "out = {}\n"
    "for name in sys.argv[1:]:\n"
    "    try:\n"
    "        spec = importlib.util.find_spec(name)\n"
    "    except Exception:\n"
    "        spec = None\n"
    "    out[name] = spec.origin if spec is not None else None\n"
    "print(json.dumps(out))\n"
)


class CompareError(Exception):
    """A step failed, so there is no valid before/after comparison."""


def _git(*args, cwd=None):
    # Decisions below read exit codes and refs, never git's messages; LC_ALL=C keeps a
    # localized git from changing anything that is printed or parsed.
    env = {**os.environ, "LC_ALL": "C"}
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env, check=False)
    except OSError as exc:
        # git missing or not executable: no comparison is possible (exit 2), not a traceback.
        raise CompareError(f"git could not be run ({exc}); install git or put it on PATH") from exc


def _rev(ref):
    """The commit sha *ref* names, or None."""
    r = _git("rev-parse", "--verify", "-q", ref)
    return r.stdout.strip() if r.returncode == 0 else None


def separated(fast, slow):
    """True when every *fast* run beats the fastest *slow* run, from LEAVE_ONE_OUT_FROM runs
    with the fast arm's single slowest run left out first.

    Load only ever slows a run, so a stall can hide a real difference only through the fast
    arm's slowest run; compared bare, one stalled run decides the verdict."""
    ordered = sorted(fast)
    slowest_counted = ordered[-2] if len(ordered) >= LEAVE_ONE_OUT_FROM else ordered[-1]
    return slowest_counted < min(slow)


def verdict(before, after):
    """'faster' when AFTER is separated below BEFORE, 'slower' in the mirror case, else 'noise'."""
    if separated(after, before):
        return "faster"
    if separated(before, after):
        return "slower"
    return "noise"


def run_order(runs):
    """The arm of each run: rounds alternate the arms and rotate which one goes first."""
    order = []
    for round_index in range(runs):
        order += ["before", "after"] if round_index % 2 == 0 else ["after", "before"]
    return order


def _pytest_argv(extra=None):
    """Build the pytest argv, only naming a test dir when one exists.

    *extra* (the caller's ``-- ...`` arguments), when given, replaces the path and flags.
    If neither ``tests/`` nor ``test/`` is present, omit the path so pytest discovers tests
    itself (honouring any pyproject testpaths). The cache provider is off so no run leaves a
    .pytest_cache behind in either tree."""
    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]
    if extra is not None:
        return argv + list(extra)
    testdir = next((d for d in ("tests", "test") if os.path.isdir(d)), None)
    if testdir:
        argv.append(testdir)
    argv.append("-v")
    return argv


class Arm:
    """One side of the comparison: the tree its code comes from, where pytest runs, its env."""

    def __init__(self, name, tree, prefix):
        self.name = name
        self.tree = tree
        self.cwd = os.path.join(tree, prefix) if prefix else tree
        paths = [p for p in (os.path.join(tree, "src"), tree) if os.path.isdir(p)]
        inherited = os.environ.get("PYTHONPATH")
        # No bytecode writes: neither tree should gain a __pycache__ from being timed.
        self.env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": os.pathsep.join(paths + ([inherited] if inherited else []))}

    def packages(self):
        """The top-level packages this tree provides: src/<pkg>, else <pkg> at its root."""
        src = os.path.join(self.tree, "src")
        base = src if os.path.isdir(src) else self.tree
        names = []
        for entry in sorted(os.listdir(base)):
            if entry in ("tests", "test") or not entry.isidentifier():
                continue
            if os.path.isfile(os.path.join(base, entry, "__init__.py")):
                names.append(entry)
        return names


def _inside(path, tree):
    real_path, real_tree = os.path.realpath(path), os.path.realpath(tree)
    try:
        return os.path.commonpath([real_path, real_tree]) == real_tree
    except ValueError:  # different drives on Windows
        return False


def _check_imports(arm):
    """Refuse when a package of *arm*'s tree would import from somewhere else."""
    names = arm.packages()
    if not names:
        return
    probe = subprocess.run([sys.executable, "-c", _IMPORT_PROBE, *names], cwd=arm.cwd,
                           env=arm.env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", check=False)
    if probe.returncode != 0:
        raise CompareError(f"the import probe failed in the {arm.name.upper()} arm: "
                           f"{probe.stderr.strip() or 'no message'}")
    origins = json.loads(probe.stdout)
    for name in names:
        origin = origins.get(name)
        if origin and not _inside(origin, arm.tree):
            raise CompareError(
                f"the {arm.name.upper()} arm would import '{name}' from {origin}, not from its "
                f"own tree {arm.tree}, so it would time the wrong code. An editable install's "
                "finder outranks PYTHONPATH; run this from an environment where the package is "
                "not installed (or installed non-editable from neither tree).")


def _time_pytest_ms(arm, extra=None):
    """Run the suite in *arm*; return (elapsed milliseconds, pytest exit code)."""
    cwd = os.getcwd()
    try:
        os.chdir(arm.cwd)  # _pytest_argv looks for tests/ relative to the cwd
        argv = _pytest_argv(extra)
    finally:
        os.chdir(cwd)
    start = time.perf_counter()
    rc = subprocess.run(argv, cwd=arm.cwd, env=arm.env, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, check=False).returncode
    return int((time.perf_counter() - start) * 1000), rc


def _add_worktree(before_sha):
    """A temporary detached worktree at *before_sha*; returns (its path, the dir holding it)."""

    import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used
    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    holder = tempfile.mkdtemp(prefix="compare-perf-")
    path = os.path.join(holder, "before")
    added = _git("worktree", "add", "--detach", "-q", path, before_sha)
    if added.returncode != 0:
        shutil.rmtree(holder, ignore_errors=True)
        raise CompareError(f"git worktree add for the parent commit failed: {added.stderr.strip()}")
    return path, holder


def _remove_worktree(path, holder):
    import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used

    removed = _git("worktree", "remove", "--force", path)
    if removed.returncode != 0:
        print(f"WARNING: could not remove the temporary worktree {path} "
              f"({removed.stderr.strip()}); remove it with: git worktree remove --force {path}",
              file=sys.stderr)
        return
    shutil.rmtree(holder, ignore_errors=True)


def _measure(arms, runs, extra):
    """Run the interleaved rounds; return {arm name: [ms, ...]}."""
    times = {"before": [], "after": []}
    order = run_order(runs)
    for index, name in enumerate(order, start=1):
        arm = arms[name]
        print(f"run {index}/{len(order)}: {name.upper()}", file=sys.stderr)
        elapsed, rc = _time_pytest_ms(arm, extra)
        if rc != 0:
            raise CompareError(f"the test suite failed in the {name.upper()} arm (pytest exit "
                               f"{rc}, run {index}); timings of a failing suite are not a "
                               "comparison")
        times[name].append(elapsed)
    return times


def _compare(runs, extra):
    """Make the BEFORE worktree, check both arms' imports, run the rounds; return the result."""
    if _rev("HEAD^{commit}") is None:
        raise CompareError("Not a git repository, or no commits yet.")
    before_sha = _rev("HEAD~1^{commit}")
    if before_sha is None:
        raise CompareError("HEAD has no parent commit to compare against.")
    top = _git("rev-parse", "--show-toplevel").stdout.strip()
    prefix = _git("rev-parse", "--show-prefix").stdout.strip()
    path, holder = _add_worktree(before_sha)
    try:
        arms = {"before": Arm("before", path, prefix), "after": Arm("after", top, prefix)}
        for arm in arms.values():
            _check_imports(arm)
        times = _measure(arms, runs, extra)
    finally:
        _remove_worktree(path, holder)
    return _result(before_sha, runs, times)


def _result(before_sha, runs, times):
    import statistics  # noqa: PLC0415 - slow to import, so loaded where it is used

    before, after = times["before"], times["after"]
    median_before, median_after = statistics.median(before), statistics.median(after)
    if median_before <= 0:
        raise CompareError("could not measure performance: the BEFORE median is 0 ms")
    return {"before_sha": before_sha, "runs": runs, "before_ms": before, "after_ms": after,
            "median_before_ms": median_before, "median_after_ms": median_after,
            "change_percent": round((median_after - median_before) / median_before * 100, 1),
            "verdict": verdict(before, after)}


_EXPLAIN = {
    "faster": "AFTER is separated from BEFORE: the speedup is above the run-to-run spread.",
    "slower": "AFTER is separated from BEFORE in the wrong direction: the change made it slower.",
    "noise": ("the arms overlap: the difference is within the run-to-run spread, so it is no "
              "evidence either way. More runs (--runs) can separate a small real effect."),
}


def _report(result):
    print(f"BEFORE ({result['before_sha'][:12]}) runs ms: {result['before_ms']}")
    print(f"AFTER (working tree) runs ms: {result['after_ms']}")
    print(f"Median BEFORE {result['median_before_ms']} ms, AFTER {result['median_after_ms']} ms, "
          f"change {result['change_percent']:+}%")
    print(f"Verdict: {result['verdict']} - {_EXPLAIN[result['verdict']]}")


def _utf8_output():
    # Paths and git's stderr can be non-ASCII, which a cp1252 console cannot encode.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except (ValueError, OSError):
            pass


def _parse_args(argv):
    """Return (runs, json wanted, pytest args or None, help wanted)."""
    runs, as_json, extra = DEFAULT_RUNS, False, None
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--":
            extra = args
            break
        if arg in ("-h", "--help"):
            return runs, as_json, extra, True
        if arg == "--json":
            as_json = True
            continue
        if arg == "--runs" or arg.startswith("--runs="):
            value = arg.split("=", 1)[1] if "=" in arg else (args.pop(0) if args else "")
            if not value.isascii() or not value.isdigit() or int(value) < MIN_RUNS:
                raise CompareError(f"--runs needs a whole number of at least {MIN_RUNS}, "
                                   f"got {value!r}")
            runs = int(value)
            continue
        raise CompareError(f"unexpected argument {arg!r}; pass pytest arguments after --")
    return runs, as_json, extra, False


def _envelope(ok, data=None, error=None):
    doc = {"ok": ok, "command": COMMAND, "data": data, "skipped": []}
    if error is not None:
        doc["error"] = error
    return json.dumps(doc)


def main(argv=()):
    _utf8_output()
    as_json = "--json" in argv
    try:
        runs, as_json, extra, wants_help = _parse_args(argv)
        if wants_help:
            print(__doc__)
            return 0
        result = _compare(runs, extra)
    except CompareError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        if as_json:
            print(_envelope(False, error=str(exc)))
        return 2
    except KeyboardInterrupt:
        print("interrupted; the temporary worktree was removed", file=sys.stderr)
        return 130
    if as_json:
        print(_envelope(True, data=result))
    else:
        _report(result)
    return 0 if result["verdict"] == "faster" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
