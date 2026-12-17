# /// script
# requires-python = ">=3.12"
# ///
"""Break the code on purpose, run ONE test arm, and report whether the arm noticed - then restore.

A mutation battery is the only way to know a test asserts anything. Hand-rolling one is where it
goes wrong, and it went wrong the same three ways often enough to be worth a tool:

* **The verdict came from a grep of the log.** A `with pytest.raises(KernelError):` SOURCE line is
  echoed in the traceback, so grepping the output for `KernelError` finds it and concludes the
  exception was raised - while the summary line one row down says `DID NOT RAISE`. This reads the
  SHORT TEST SUMMARY, which carries the exception pytest actually caught, never the traceback body.
* **The arm failed somewhere else.** A test can fail on a boot precondition, a fixture, or an
  earlier assertion, which looks exactly as red as the assertion you meant to test. The reported
  reason is the summary line, so you can see WHICH assertion failed rather than only that one did.
  A kill whose every failing test died on a raised exception or an ERROR line (setup, teardown,
  collection) and on no assertion prints `KILLED BY ERROR` (`"killed_by": "error"` in the JSON;
  `"assertion"` or `"unknown"` otherwise): the mutation broke something, but the test never
  reached the check it exists for. Narrow the mutation until an assertion fails, or fix the TEST,
  which is often the likelier cause: an input it means to be ignored is garbage, so the mutant
  that stops ignoring it raises on it (give it a valid value), or it indexes a field only one
  outcome carries before asserting the exit code (a `KeyError`; assert the code first).
* **One mutation was not enough.** Layered validation absorbs a single-layer break: a short field
  zero-fills and a later check catches it anyway, so the arm stays green and reads as a weak test.
  `--mutate` repeats, and every mutation is applied together as ONE arm.
* **The arm was "the committed version of the whole file".** Proving a test pins an uncommitted
  fix means running it against the file as it was before the fix, and the hand-rolled way - copy
  the file aside, `git show HEAD:<file> > <file>`, run, copy back - is where parallel agents
  restored a sibling's copy over their own work and reported success. `--revert FILE REV`
  (repeatable, combinable with `--mutate` in one arm) replaces the whole file with its text at REV
  as a checkout would write it, and is restored like any mutation. Refused with nothing written: a
  file outside a git work tree or absent at REV, a REV that is not a commit, and a work tree
  already identical to REV (an arm that changes nothing would SURVIVE vacuously). The report names
  each revert's REV and its resolved sha, so "killed against HEAD" stays meaningful after HEAD
  moves. Mutation anchors are checked against the text as the reverts leave it.
  `.venv/bin/python scripts/mutation_arm.py --revert src/x.py HEAD --test tests/t.py::test_y`

Restoring is from a COPY taken before the first edit, never `git checkout -- <file>`, which
restores from HEAD and so discards any uncommitted work in that file. The restore runs whatever
happens, and the bytes are compared afterwards - a failed restore is reported loudly, because it
is the one outcome worse than a wrong verdict.

* **The tool itself was killed from outside.** A caller's own timeout (a tool cap around a
  `--battery` run) killed mutation_arm, the `finally` never ran, and a mutation stayed in a source
  about to be committed. So SIGTERM, SIGHUP, SIGINT (and SIGBREAK on Windows) stop the arm's
  process tree and restore before the process ends, which then exits 128 + the signal number with
  a stderr line saying whether every source is back (no envelope, as for a Ctrl-C). For the kill
  nothing can catch (SIGKILL), the copies are an ON-DISK journal (see `_arm_journal.py`; under
  `MUTATION_ARM_STATE_DIR`, else the per-user state dir), written before the first edit: every
  start first restores a file that still holds exactly a dead run's mutant (a `RESTORED` line on
  stderr), and refuses, with nothing written, to mutate a file that holds anything else since
  (its original's copy is named), or one a still-running mutation_arm is mutating right now.

* **The arm's bytecode outlived the arm.** CPython validates a `.pyc` against the source's
  mtime SECOND and SIZE, so a length-preserving mutation applied in the same second the file was
  last edited leaves a cached mutant that the RESTORED source does not invalidate: the next run
  executes bytecode no source file contains, while grep and `inspect.getsource` agree the code is
  correct. That agreement is the trap - it reads as confirmation and sends you looking at fixtures
  and test isolation. Every arm therefore runs with bytecode writing OFF and purges the cache for
  each mutated source both before and after, so neither a stale read nor a leftover mutant is
  possible; a cache that cannot be removed REFUSES the arm rather than risking it.

* **The arm SPUN instead of failing.** A mutation can make a test loop forever rather than go
  red, when the test's only exit is the behaviour being mutated. Unbounded, that hangs this tool
  and the whole battery behind it. `--timeout` bounds
  the arm and reports the hang as its own verdict, never as `killed`. The restore still runs when
  the timeout fires: the copy is taken before the first edit and put back in a `finally`. pytest
  runs on after a first failure, so a TIMEOUT can hide a kill: the arm's tests that had already
  FAILED by then are named (`failed_before_timeout`), and the bound must exceed the longest wait
  of ANY test the arm runs, not only the one meant to catch it. The kill takes the arm's process
  tree only, so a container, work dir or temp build it started can outlive it: check before a
  re-run.

WHICH INTERPRETER RUNS THE ARM decides whether the verdict means anything: the arm is
`<runner> -m pytest`, and a runner without pytest or the project's dependencies fails every arm for
an environment reason. It is chosen, and named in the report as `runner` / `runner_source`, as:
`--python PATH` when given; `--with DEP` (repeatable) for `uv run --no-project --with pytest
--with DEP ... python -m pytest`; else `.venv/bin/python` (`.venv\\Scripts\\python.exe` on Windows)
under the current directory when it exists; else the interpreter running this tool - which under
`uv run scripts/mutation_arm.py` has neither pytest nor the project. An arm whose pytest exits 1
without naming a failure is reported INCONCLUSIVE, never KILLED, so that mistake shows as a column
of exit-2 arms rather than a battery of perfect tests. When pytest's output says which module was
missing (`No module named pytest`), the INCONCLUSIVE reason names it and the retry (`--with DEP`
for each dependency, or `--python`).

A NON-pytest arm (`cargo test -p crate`, `make check`) is `--cmd COMMAND`, split without a shell and
run as it is, in place of `--test`: exit 0 is SURVIVED, a non-zero exit KILLED with its last output
line as the reason, and a mutant that did not build (`error[E...]`, `could not compile`, `make:
***`) or a command that could not run (126/127) INCONCLUSIVE - an unbuildable mutant is not a test
noticing it. The command's own summary is not parsed, so read the reason before believing a kill.
Leading `NAME=value` tokens (`--cmd "CARGO_TARGET_DIR=/x cargo test"`) are the environment of the
baseline and every arm, as a shell reads them for one command; nothing in them is expanded.
`--battery` with `--cmd` needs no `tests` in the spec. An arm that exited 0 having run ZERO tests
(every cargo `test result` line `0 passed; 0 failed`, or pytest's `no tests ran`) is INCONCLUSIVE,
never SURVIVED: `--revert` of a file that also holds the new test (a Rust `#[cfg(test)]` module)
reverts the test away too, so prove such a test with `--mutate` on the production line.
A killed or inconclusive `--cmd` arm prints the end of its output (`output_tail` in `--json`), and `--log-dir DIR` keeps each arm's whole output,
since the reason alone is one line and cannot tell a failed check from a crash. Every restore writes the original bytes back
with a FRESH mtime: restoring the original mtime made it older than the build made from the
mutant, so cargo and make reused the MUTANT build for the restored source.
  `mutation_arm.py --mutate src/lib.rs old.txt new.txt --cmd "cargo test -p crate" --timeout 600`
  `.venv/bin/python scripts/mutation_arm.py --mutate src/x.py old.txt new.txt --test tests/t.py::test_y --timeout 90`
  `... --mutate a.py o1.txt n1.txt --mutate b.py o2.txt n2.txt --test tests/t.py::test_y`
  add `--json` for the `{ok, command, data, skipped}` envelope; "ok" is false exactly when the
  exit code is 2, and a refusal prints one too (`"data": {}` and an `"error"`)

A BATTERY runs many labelled arms in one go, so it is not hand-rolled per session (it was, four
times in one session, each copy re-deriving the cache purge, the summary parse and the restore):
  `.venv/bin/python scripts/mutation_arm.py --battery arms.json [--timeout 90] [--json]`
where arms.json is `{"tests": [NODEID, ...], "arms": [{"label": L, "file": F, "old": TEXT,
"new": TEXT}, ...]}` (an arm may carry `"mutations": [{file, old, new}, ...]` to apply several
together, and its own `"tests"`). Every anchor is checked before anything is written; the tests
must pass UNMUTATED first - the top-level ones AND every test any arm names, since an arm's own
test that is red on its own would read KILLED (a red baseline refuses the battery, since then
every arm reads KILLED);
each arm is applied, run, and restored in turn, reporting WHICH tests caught it (`caught_by`); and
the baseline is run again at the end to prove the restores left a green tree. Exit 0 every arm
killed, 1 some arm survived (the finding), 2 any arm inconclusive, timed out or in error, a red
baseline at either end, a failed restore, or a refused spec.

A FULL-SUITE ARM, or any arm that must not touch the real tree, runs inside a SCRATCH COPY: every
path the tool takes (`--mutate FILE`, `--revert FILE`, node ids, the `.venv` lookup) is relative to
the directory it is started from, so extract a copy (`git archive HEAD | tar -x -C DIR`, or copy
the tree), `cd DIR`, and start the tool there with `--python PATH` naming an interpreter that has
the project's dependencies. The mutation and its restore happen in the copy; the real tree is
never written, which also lets several arms run in parallel copies without racing on one file.

ONE node id per `--test` (repeat it for several; they run together as one arm) and per entry of a
spec's `tests` list. pytest reads a value as ONE path, so `--test "tests/a.py tests/b.py"` failed
`file or directory not found`, which read like a missing file, and a spec whose `tests` was one
string of paths and pytest options made the baseline exit 4. A value holding several
space-separated paths, or a pytest option, is refused before anything is written, unless it names
a path that exists (a directory with a space in its name) or the space sits inside a parametrize
id's brackets. A pytest that exits 4 (a usage error: a missing path, a bad option) is reported as
that, never as a red baseline or a failing test, and exit 5 as having collected nothing.

`--log-dir` never overwrites a log: each arm's file is named after its index and its label (the
node ids for a single arm), and a name already taken gets a `-2`, `-3` suffix, so separate runs
sharing one directory keep every arm's log. The text report prints the path it wrote.

Sources and anchor files are UTF-8 (an anchor file's BOM is ignored); a CRLF source keeps its
CRLF while mutated, and an LF anchor file matches it.

Exit codes: 0 = KILLED (the arm noticed the mutation), 1 = SURVIVED (it did not - the finding),
2 = INCONCLUSIVE, TIMEOUT, ERROR (a source that could not be written, or an arm that could not
be started), a failed restore, cached bytecode that survived the purge AFTER the arm (the arm ran
and was restored; the verdict is still reported, and the leftover files are named), a usage
error (an absent anchor, a file that is not UTF-8, a test that never ran, a pytest that exited 1
without reporting a failure, an arm still running at --timeout, a runner that does not exist), a
sibling anchor_edit.py that cannot be imported, or an internal error - never Python's traceback
exit 1, which would read as SURVIVED. A stop signal exits 128 + its number (143 for SIGTERM, 130
for Ctrl-C) once the sources are restored, and 2 is also a refusal to touch a file a killed run's
journal still holds.

Decisions:
- A kill on an error stays KILLED (exit 0) and is MARKED, not turned INCONCLUSIVE: a mutation that
  makes code raise is often a real kill (a None reaching an attribute access), and exit 2 would
  turn every such battery red. The marker carries the doubt; the reader narrows the mutation.
  Pinned by test_a_mutation_that_only_raises_is_marked_killed_by_error.
- Any failing test that failed on an assertion makes the arm an "assertion" kill: one test that
  reached its check is the evidence the arm owes. Pinned by
  test_killed_by_tells_an_assertion_from_an_error.
- A refused battery arm prints the expected spec shape and the keys it does not read: a spec
  copying --mutate's FILE form (`"mutate": [[file, old, new]]`) otherwise learned only "lacks
  file, old, new". Pinned by
  test_a_battery_arm_written_like_the_mutate_flag_is_refused_with_the_shape.
- Leading `NAME=value` tokens of a `--cmd` are taken as variables rather than refused with "export
  it first": that is how a shell user writes the command, and a cargo arm in a worktree needs its
  own CARGO_TARGET_DIR. Only leading tokens count, as in a shell, and the program is looked up on
  the PATH they set. Pinned by test_leading_assignments_in_cmd_reach_the_arm_as_environment,
  test_leading_assignments_in_cmd_reach_the_battery_baseline and
  test_split_env_assignments_takes_only_the_leading_name_value_tokens.
"""
from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from enum import Enum
from pathlib import Path
from types import FrameType
from typing import Any, NoReturn

from _arm_journal import Journal, Recovery, recover
from _cli_envelope import (EXIT_ERROR, EXIT_NO, EXIT_YES, EnvelopeArgumentParser, emit,
                           envelope_for_exit, guarded, render)


class Verdict(str, Enum):
    """What one arm earned. The values are the strings the JSON report and the text output carry.

    A `str, Enum`: the f-string of a member is `Verdict.NAME`, not its value, so text output
    takes `.value` (or a str method such as `.upper()`).
    """

    KILLED = "killed"
    SURVIVED = "survived"
    INCONCLUSIVE = "inconclusive"
    TIMEOUT = "timeout"
    ERROR = "error"


# Every verdict named, so a member added later without an exit code fails the pin test instead
# of falling through to a default.
_EXIT_BY_VERDICT = {
    Verdict.KILLED: EXIT_YES, Verdict.SURVIVED: EXIT_NO, Verdict.INCONCLUSIVE: EXIT_ERROR,
    Verdict.TIMEOUT: EXIT_ERROR, Verdict.ERROR: EXIT_ERROR,
}

# The sibling that finds and replaces anchors. A failed import is held, never raised: its
# traceback exits 1, which is this tool's SURVIVED - so main() refuses with 2 instead, and the
# stand-ins below make every anchor operation refuse the same way.
try:
    from anchor_edit import AnchorError, replace_exact, require_unique
    _ANCHOR_IMPORT_ERROR: ImportError | None = None
except ImportError as _exc:
    _ANCHOR_IMPORT_ERROR = _exc

    class AnchorError(ValueError):  # type: ignore[no-redef]
        """Stand-in raised by every anchor operation when anchor_edit could not be imported."""

    def require_unique(*_args, **_kwargs):  # type: ignore[no-redef]
        raise AnchorError(f"anchor_edit could not be imported: {_ANCHOR_IMPORT_ERROR}")

    def replace_exact(*_args, **_kwargs):  # type: ignore[no-redef]
        raise AnchorError(f"anchor_edit could not be imported: {_ANCHOR_IMPORT_ERROR}")

#: How this tool must be launched, read by hooks/toolbox-nudge.py from the source without importing
#: it: the arm is `<this interpreter> -m pytest`, so only the PROJECT's interpreter (which has
#: pytest and the project) gives a verdict - under `uv run` every arm is INCONCLUSIVE.
LAUNCH_WITH = "project-python"

_SUMMARY_HEADER = "short test summary info"

#: The project interpreter looked for under the current directory when no runner is named.
VENV_PYTHON = Path(".venv") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


class RunnerError(ValueError):
    """The runner the caller asked for cannot be used; refused before anything is written."""


def resolve_runner(python=None, with_deps=(), *, cwd=None, which=shutil.which):
    """`(argv prefix, source)` of the interpreter that runs the arm as `<prefix> <nodeids>`.

    Order: an explicit `--python`, then `--with` deps through uv, then the project's
    `.venv` under `cwd`, then the interpreter running this tool. `which` is the PATH-lookup
    seam. A named interpreter that cannot be found is refused here, before any mutation: launched
    after the mutation it would surface as an arm that could not start.
    """
    if python:
        if which(python) is None and not Path(python).is_file():
            raise RunnerError(f"--python {python}: no such interpreter")
        return [python, "-m", "pytest"], "--python"
    if with_deps:
        uv = which("uv")
        if uv is None:
            raise RunnerError("--with needs uv on PATH (it runs uv run --no-project --with ...)")
        argv = [uv, "run", "--no-project", "--with", "pytest"]
        for dep in with_deps:
            argv += ["--with", dep]
        return argv + ["python", "-m", "pytest"], "--with"
    venv = Path(os.getcwd() if cwd is None else cwd) / VENV_PYTHON
    if venv.is_file():
        return [str(venv), "-m", "pytest"], "cwd .venv"
    return [sys.executable, "-m", "pytest"], "this interpreter"


def _windows_argv(command: str) -> list[str]:
    """Windows argv via CommandLineToArgvW, the C runtime's own command-line parser.

    `shlex.split(posix=False)` kept the quote characters inside each token, so `"my crate"`
    reached the program WITH its quotes and a quoted program path was not found at all. The real
    parser splits the string exactly as the program it names reads its own command line. Plain
    ctypes types rather than `ctypes.wintypes`, which does not import everywhere.
    """
    if sys.platform != "win32" or not command.strip():
        # CommandLineToArgvW("") returns the CURRENT executable's path, never an empty list.
        return []
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    count = ctypes.c_int(0)
    argv = shell32.CommandLineToArgvW(command, ctypes.byref(count))
    if not argv:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return [str(argv[i]) for i in range(count.value)]
    finally:
        kernel32.LocalFree(ctypes.cast(argv, ctypes.c_void_p))


def split_command(command: str) -> list[str]:
    """Split a `--cmd` string into argv by the platform's own rules: shlex on POSIX,
    CommandLineToArgvW on Windows (the approach gate.py's split_command takes)."""
    if os.name != "nt":
        return shlex.split(command)
    return _windows_argv(command)


#: A shell variable assignment: a NAME of letters, digits and underscores not starting with a digit.
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def split_env_assignments(argv):
    """`(env, rest)`: the leading `NAME=value` tokens of `argv` as a dict, and the argv after them.

    A shell reads `CARGO_TARGET_DIR=/x cargo test` as a variable for that one command, and that is
    how a `--cmd` gets written (a cargo arm in a worktree needs its own CARGO_TARGET_DIR). Split
    without a shell, the assignment was taken for the program and refused as "no such program".
    Only LEADING tokens count, as in a shell: `cargo test X=1` passes `X=1` to cargo. Nothing is
    expanded: `$HOME` in a value stays those five characters.
    """
    env = {}
    tokens = list(argv)
    while tokens and _ASSIGNMENT.match(tokens[0]):
        name, _, value = tokens.pop(0).partition("=")
        env[name] = value
    return env, tokens


def command_runner(command, *, which=shutil.which):
    """`(argv, "--cmd")` for a non-pytest arm command (`cargo test -p x`), split without a shell.

    Leading `NAME=value` tokens stay in argv and become the arm's environment when it runs
    (:func:`split_env_assignments`); the program after them is looked up on the PATH the arm will
    see. Refused when there is no program or it cannot be found, before any mutation, for the
    reason given in :func:`resolve_runner`.
    """
    argv = split_command(command)
    if not argv:
        raise RunnerError("--cmd is empty")
    env, program = split_env_assignments(argv)
    if not program:
        raise RunnerError(f"--cmd {command}: no program after the variable assignments")
    path = env.get("PATH", os.environ.get("PATH"))
    if which(program[0], path=path) is None and not Path(program[0]).is_file():
        raise RunnerError(f"--cmd {program[0]}: no such program")
    return argv, "--cmd"


#: What a build tool prints when the MUTANT did not compile: an unbuildable mutant, which no test
#: had the chance to notice, so it is never scored KILLED.
# Only a COMPILER's own words: cargo also ends a failing test run with a bare `error: test
# failed`, and make ends ANY failed recipe with `make: ***`, so those mean a test caught the mutant.
_DID_NOT_BUILD = re.compile(r"^error\[E\d+\]: |could not compile|compilation terminated|"
                            r":\d+:\d+: (?:fatal )?error: ", re.MULTILINE)
_NO_MODULE = re.compile(r"No module named '?([\w.]+)'?")
#: cargo's per-binary summary; an arm whose every one reads 0 passed and 0 failed ran no test.
_CARGO_RESULT = re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed", re.MULTILINE)
#: pytest's summary when it collected nothing (exit 5).
_PYTEST_NO_TESTS = re.compile(r"\bno tests ran\b")
#: A pytest -vv progress line for a test that already failed, as it is printed while the run goes
#: on: ``tests/t.py::test_x FAILED   [ 50%]``. Read from a TIMED-OUT arm's partial output.
_PROGRESS_FAILED = re.compile(r"^(\S.*?::\S.*?) (?:FAILED|ERROR)(?:\s+\[\s*\d+%\])?\s*$",
                              re.MULTILINE)

#: How much of an arm's output a report carries. The whole output goes to --log-dir; a report is
#: read in a terminal or a JSON envelope, where a test log of megabytes is not wanted.
OUTPUT_TAIL_LINES = 20
_OUTPUT_TAIL_CHARS = 8000


def output_tail(output: str) -> str:
    """The last lines of an arm's output, bounded in lines and in characters. PURE."""
    return "\n".join(output[-_OUTPUT_TAIL_CHARS:].splitlines()[-OUTPUT_TAIL_LINES:])


def _write_log(log_path, output):
    """Save an arm's whole output; the path written, or None when it could not be.

    Reported, never raised: by now the arm has run and been restored, and its verdict is worth
    more than its log.
    """
    if log_path is None:
        return None
    try:
        Path(log_path).write_text(output, encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"mutation_arm: could not write the arm's log {log_path}: {exc}", file=sys.stderr)
        return None
    return str(log_path)


def command_verdict(returncode: int | None, output: str) -> tuple[Verdict, str | None]:
    """(verdict, reason) of a ``--cmd`` arm, judged on its exit status. PURE.

    0 survived; 126/127 (could not be executed) and a mutant that did not build are inconclusive;
    any other non-zero exit is killed, with the last output line as the reason. A command's own
    summary is not parsed, so read the reason before believing a kill.
    """
    if returncode is None:
        return Verdict.TIMEOUT, TIMEOUT_NOTE
    tail = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "")
    zero = ran_zero_tests(returncode, output)
    if zero is not None:
        return Verdict.INCONCLUSIVE, zero
    if returncode == 0:
        return Verdict.SURVIVED, None
    if returncode in (126, 127):
        return Verdict.INCONCLUSIVE, f"exit {returncode}: the command could not run ({tail})"
    built = _DID_NOT_BUILD.search(output)
    if built:
        return (Verdict.INCONCLUSIVE,
                f"exit {returncode}: the mutant did not build ({built.group(0).strip()})")
    return Verdict.KILLED, f"exit {returncode}: {tail}"


def ran_zero_tests(returncode: int, output: str) -> str | None:
    """Why a ``--cmd`` arm that exited 0 (or pytest's 5) ran no test at all, else None. PURE.

    Measured: `--revert` of a Rust file whose `#[cfg(test)]` module holds the new test reverted
    the test away with the fix, cargo printed `0 passed; 0 failed; N filtered out` and exited 0,
    and the arm read SURVIVED - "the test does not catch it" - for a test that did.
    """
    results = _CARGO_RESULT.findall(output)
    if returncode == 0 and results and all(p == "0" and f == "0" for p, f in results):
        return ("the command ran zero tests (every cargo 'test result' line reads 0 passed; "
                "0 failed): the arm proves nothing. A test living in the same file as the code "
                "is removed by --revert of that file; --mutate the production line instead")
    if returncode in (0, 5) and _PYTEST_NO_TESTS.search(output):
        return "the command ran zero tests (pytest: no tests ran): the arm proves nothing"
    return None


def failed_before_timeout(output: str) -> list[str]:
    """The node ids a timed-out pytest arm had already reported FAILED or ERROR. PURE.

    pytest runs on after the first failure, so an arm whose mutation a fast test already failed
    still read TIMEOUT while another test's wait ran out the clock; measured, a rerun at three
    times the timeout read KILLED. The `-vv` progress lines carry each result as it happens.
    """
    return list(dict.fromkeys(_PROGRESS_FAILED.findall(output or "")))


def runner_hint(output: str, runner) -> str | None:
    """Why a pytest arm that never ran did not run, and the retry; None when it cannot be told.

    Measured: in a repo of PEP 723 scripts the project's .venv had no pytest, every arm read
    INCONCLUSIVE, and the verdict - honest - did not say the fix, so each use cost a round.
    """
    missing = _NO_MODULE.search(output or "")
    if missing is None:
        return None
    return (f"the runner {runner[0]} cannot import {missing.group(1)} (No module named "
            f"{missing.group(1)}): rerun with --with DEP for each dependency the tests import "
            f"(it runs uv run --no-project --with pytest --with DEP ...), or --python naming an "
            f"interpreter that has pytest and the project")


def failure_reason(output: str) -> str | None:
    """The reason pytest recorded for the first failure, or None when nothing failed.

    Read from the SHORT TEST SUMMARY, which pytest builds from the exception it actually caught.
    The traceback body is not consulted at all: it contains the test's own source, so a
    `pytest.raises(X)` line makes a grep for X report that X was raised when the run says the
    opposite.
    """
    # Split on newlines only: splitlines() also cuts at form feed and U+2028, which an assertion
    # message can carry, and that would truncate the reason mid-sentence.
    lines = [line.rstrip("\r") for line in output.split("\n")]
    start = next((i for i, line in enumerate(lines) if _SUMMARY_HEADER in line), None)
    if start is None:
        return None
    for line in lines[start + 1:]:
        if not line.startswith(("FAILED ", "ERROR ")):
            continue
        rest = line.split(" ", 1)[1]
        return _reason_after_nodeid(rest) or line.strip()
    return None


#: A summary reason that is an exception name (`KeyError: 'x'`, `pkg.CustomException: boom`),
#: rather than an assertion pytest reports.
_EXCEPTION_REASON = re.compile(
    r"[A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Iteration|Group)\b")
#: The reasons pytest gives a failed check: a bare `assert`, an AssertionError, `pytest.fail` and
#: `pytest.raises` that saw nothing (`Failed: DID NOT RAISE`).
_ASSERTION_REASONS = ("assert ", "AssertionError", "Failed:")


def killed_by(output: str) -> str | None:
    """How the arm's tests failed: "assertion", "error", "unknown", or None when none failed. PURE.

    "assertion" when any FAILED summary line names a check that failed, "error" when every one
    names a raised exception or is an ERROR line (setup, teardown, collection), "unknown" when a
    reason fits neither. A kill on an error proves the mutation broke SOMETHING, not that the test
    reached the assertion it is meant to pin: a mutation that made a setup step raise
    PermissionError read as a kill while the mode assertion never ran.
    """
    lines = [line.rstrip("\r") for line in output.split("\n")]
    start = next((i for i, line in enumerate(lines) if _SUMMARY_HEADER in line), None)
    if start is None:
        return None
    kinds = []
    for line in lines[start + 1:]:
        if not line.startswith(("FAILED ", "ERROR ")):
            continue
        reason = _reason_after_nodeid(line.split(" ", 1)[1])
        if line.startswith("ERROR "):
            kinds.append("error")
        elif reason.startswith(_ASSERTION_REASONS):
            kinds.append("assertion")
        elif _EXCEPTION_REASON.match(reason):
            kinds.append("error")
        else:
            kinds.append("unknown")
    if not kinds:
        return None
    for kind in ("assertion", "unknown"):
        if kind in kinds:
            return kind
    return "error"


def _verdict_label(report) -> str:
    """The verdict as printed: a kill on an error alone reads KILLED BY ERROR."""
    label = report["verdict"].upper()
    if report["verdict"] == Verdict.KILLED and report.get("killed_by") == "error":
        label += " BY ERROR"
    return label


_BY_ERROR_NOTE = ("every caught test failed on an error, not an assertion. Either narrow the "
                  "mutation until the assertion the test exists for fails, or fix the TEST: an "
                  "input it means to be IGNORED must be valid (garbage makes the mutant that stops "
                  "ignoring it raise before the assertion), and the exit code or ok flag is "
                  "asserted on its own line BEFORE indexing a field only one outcome carries")
_KEYERROR_NOTE = ("a KeyError means the mutant's output lacks a key the test indexes before its "
                  "assertion (the mutation changed the outcome's shape): assert the exit code or "
                  "ok flag on its own line first, so the mutation fails an assertion")


def by_error_note(report) -> str:
    """The note under a KILLED BY ERROR arm, naming the KeyError case when that is the reason."""
    if str(report.get("failure") or "").startswith("KeyError"):
        return f"{_BY_ERROR_NOTE}. Here: {_KEYERROR_NOTE}"
    return _BY_ERROR_NOTE


#: Said for every timed-out arm: the kill takes the arm's process tree, never what it started
#: outside it. Measured: a timed-out arm left a running docker build container and a work dir,
#: and a re-run would have raced them.
TIMEOUT_NOTE = ("the arm was killed at the timeout; anything it started outside its process tree "
                "(a container, a work dir, a temp build) may still be there - check and stop it "
                "before re-running")


def failed_nodeids(output: str) -> list[str]:
    """Every node id the SHORT TEST SUMMARY reports as FAILED or ERROR, in order, de-duplicated.

    This is "which test caught the mutation". Read from the summary for the same reason as
    `failure_reason`: the traceback body echoes test source and proves nothing.
    """
    lines = [line.rstrip("\r") for line in output.split("\n")]
    start = next((i for i, line in enumerate(lines) if _SUMMARY_HEADER in line), None)
    if start is None:
        return []
    found: list[str] = []
    for line in lines[start + 1:]:
        if not line.startswith(("FAILED ", "ERROR ")):
            continue
        rest = line.split(" ", 1)[1]
        reason = _reason_after_nodeid(rest)
        cut = rest.rfind(" - " + reason) if reason else -1
        nodeid = (rest[:cut] if cut != -1 else rest).strip()
        if nodeid and nodeid not in found:
            found.append(nodeid)
    return found


def _reason_after_nodeid(rest: str) -> str:
    """The text after `<nodeid> - `.

    A parametrize id may itself contain ` - ` and brackets (`test_x[a - b]`, `test_x[a[1] - b]`),
    so the id's end is found by walking its brackets to the one that closes the first: a search
    for the first `] - ` stops at a NESTED bracket and hands part of the id back as the reason.
    An id whose brackets do not balance falls back to that search.
    """
    balanced = _reason_after_balanced_id(rest)
    if balanced is not None:
        return balanced
    search_from = 0
    bracket, first_sep = rest.find("["), rest.find(" - ")
    if bracket != -1 and (first_sep == -1 or bracket < first_sep):
        close = rest.find("] - ", bracket)
        if close != -1:
            search_from = close + 1
    _, sep, reason = rest[search_from:].partition(" - ")
    return reason.strip() if sep else ""


def _reason_after_balanced_id(rest: str) -> str | None:
    """The reason after a `path::name[...]` id whose brackets balance, else None.

    The name part after `::` is Python identifiers joined by `::`, so the first `[` after the
    first `::` opens the parametrize id. The id ends where that bracket closes, and a well-formed
    line continues with ` - ` there; anything else is left to the caller's fallback.
    """
    names = rest.find("::")
    bracket = rest.find("[", names) if names != -1 else -1
    if bracket == -1 or " " in rest[names:bracket]:
        return None
    depth = 0
    for index in range(bracket, len(rest)):
        depth += {"[": 1, "]": -1}.get(rest[index], 0)
        if depth == 0:
            before, sep, reason = rest[index + 1:].partition(" - ")
            if sep and not before:
                return reason.strip()
            return None
    return None


def node_id_problem(nodeid: str, *, exists=os.path.exists) -> str | None:
    """Why ``nodeid`` is not ONE pytest node id, or None when it is. Never raises.

    A space alone is no evidence: a parametrize id may hold one inside its brackets, and a
    directory may carry one in its name, so a value whose path part exists is always accepted.
    """
    if not nodeid.strip():
        return "an empty node id"
    if nodeid.lstrip().startswith("-"):
        return (f"{nodeid!r} is a pytest option, not a node id: this tool runs pytest with its own "
                f"flags, so drop it")
    if exists(nodeid.split("::", 1)[0]):
        return None
    tokens = re.sub(r"\[[^\]]*\]", "", nodeid).split()
    if len(tokens) < 2:
        return None
    if any(token.startswith("-") for token in tokens[1:]):
        return (f"{nodeid!r} carries pytest options: give node ids only, since this tool runs "
                f"pytest with its own flags")
    return (f"{nodeid!r} holds {len(tokens)} space-separated paths, which pytest reads as ONE "
            f"path ('file or directory not found'): repeat --test once per node id, or list each "
            f"as its own entry of the spec's tests")


def check_node_ids(nodeids, what: str) -> list[str]:
    """``nodeids`` unchanged when every one is a single node id; ValueError naming the first that
    is not."""
    for nodeid in nodeids:
        problem = node_id_problem(nodeid)
        if problem is not None:
            raise ValueError(f"{what}: {problem}")
    return list(nodeids)


#: pytest's own exit codes for "did not run the tests asked for", as distinct from tests failing.
_PYTEST_DID_NOT_RUN = {4: "pytest usage error (exit 4): it refused its arguments - check the "
                          "tests list (a missing path, an option given as a node id)",
                       5: "pytest collected nothing (exit 5): no test matched the tests list"}


def did_not_run_reason(returncode: int | None, output: str) -> str | None:
    """The reason for a pytest exit that means the tests never ran (4, 5), else None. PURE.

    pytest's own ``ERROR:`` line is appended, since it names the path or option it refused.
    """
    reason = _PYTEST_DID_NOT_RUN.get(returncode)
    if reason is None:
        return None
    said = next((line.strip() for line in output.splitlines() if line.startswith("ERROR:")), "")
    return f"{reason}; pytest: {said}" if said else reason


def verdict_for(returncode: int | None, output: str | None = None) -> Verdict:
    """What a pytest exit code means for a mutation arm.

    5 is the one that matters: pytest collected NOTHING, so the arm never ran. Folding that into
    "passed" would report an untested line as a covered one, which is the exact false all-clear a
    mutation battery exists to prevent.

    1 is KILLED only when pytest's summary names a failure. An interpreter with no pytest exits 1
    too (`No module named pytest`), and so does a runner that dies before collecting; scoring
    that as the arm noticing reported every arm of a battery as a perfect test that never ran.
    When `output` is given, an exit 1 without a FAILED/ERROR summary line is INCONCLUSIVE.

    `None` means the arm was KILLED at the timeout, which is its own verdict and not a failure to
    notice: a mutation can make a test loop forever rather than fail, when the test's only exit is
    the behaviour being mutated. Reporting that as "killed" would credit the arm with catching
    something it never reached.
    """
    if returncode is None:
        return Verdict.TIMEOUT
    if returncode == 1 and output is not None and failure_reason(output) is None:
        return Verdict.INCONCLUSIVE
    return {0: Verdict.SURVIVED, 1: Verdict.KILLED}.get(returncode, Verdict.INCONCLUSIVE)


def exit_code_for(verdict: Verdict | str) -> int:
    """0 killed, 1 survived, 2 for a verdict that leaves the answer unknown.

    Raises:
        ValueError: `verdict` is no Verdict value; a misspelt one must not pass for unknown.
    """
    return _EXIT_BY_VERDICT[Verdict(verdict)]


def bytecode_caches(path):
    """Every cached-bytecode file that could be served for `path`.

    Globbed on the SOURCE file's real stem, so it covers every interpreter tag and optimisation
    level rather than only the one running now, and it finds a hyphenated name: a hook module
    loaded from `ci-watch-nudge.py` caches as `ci-watch-nudge.cpython-314.pyc`, which a search by
    the underscored import alias misses while reading as "no stale cache present".
    """
    if path.suffix != ".py":
        return []
    # PYTHONPYCACHEPREFIX relocates the cache and drops the __pycache__ component entirely, so the
    # sibling directory alone is not the whole answer; cache_from_source resolves whichever layout
    # is in force, and both are swept because the ambient setting need not match the arm's.
    directories = {
        path.parent / "__pycache__",
        Path(importlib.util.cache_from_source(str(path.resolve()))).parent,
    }
    found = []
    for directory in sorted(directories):
        found.extend(sorted(directory.glob(f"{path.stem}.*.pyc")))
    return found


def remove_bytecode(paths):
    """Remove the cached bytecode for each source; return (removed, remaining). Never raises.

    `remaining` is read from the resulting state rather than from the unlink calls: a cache left
    behind by a read-only directory or a permission error is still there whatever unlink said.
    """
    removed = []
    for path in paths:
        for cache in bytecode_caches(path):
            try:
                cache.unlink()
            except OSError:
                continue
            removed.append(str(cache))
    remaining = [str(cache) for path in paths for cache in bytecode_caches(path)]
    return removed, remaining


def purge_bytecode(paths):
    """Remove the cached bytecode for each source, then REFUSE if any survived.

    For the purge BEFORE the arm: an arm that may be running bytecode nobody wrote is worth
    refusing outright. The purge after the arm must not raise - by then the mutation was applied
    and restored, and refusing would misreport that - so it uses remove_bytecode and reports.
    """
    removed, remaining = remove_bytecode(paths)
    if remaining:
        raise AnchorError(
            "cached bytecode survived removal, the arm could run it: " + ", ".join(remaining))
    return removed


def _read_source(path: Path) -> str:
    """The source exactly as stored - newline="" keeps CRLF, so writing it back keeps it too."""
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_source(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _read_anchor(path_arg, crlf: bool) -> str:
    """An anchor file, BOM dropped (Notepad writes one) and line endings matched to the source."""
    text = Path(path_arg).read_text(encoding="utf-8-sig")
    return text.replace("\n", "\r\n") if crlf else text


def _match_endings(text: str, crlf: bool) -> str:
    """An inline anchor text with its line endings matched to the source's."""
    lf = text.replace("\r\n", "\n")
    return lf.replace("\n", "\r\n") if crlf else lf


def _plan(specs, load, after=None):
    """Validate every anchor BEFORE writing anything, returning (path, old, new) triples.

    All or nothing: one absent or ambiguous anchor refuses the whole arm. A partly-applied arm
    would run the tests against a state nobody described. Each anchor is checked against the text
    as the EARLIER mutations to the same file leave it, which is the text the arm will edit -
    checking against the original accepted a chain that then failed half-way through writing.
    `load(spec, crlf)` turns an anchor spec (a file path or an inline text) into the text.
    `after` maps a resolved path to the text a --revert leaves it holding, for the same reason.
    """
    planned = []
    texts: dict[Path, str] = dict(after or {})
    for path_arg, old_spec, new_spec in specs:
        path = Path(path_arg)
        if not path.is_file():
            raise AnchorError(f"not a file: {path}")
        key = path.resolve()
        if key not in texts:
            texts[key] = _read_source(path)
        crlf = "\r\n" in texts[key]
        old, new = load(old_spec, crlf), load(new_spec, crlf)
        require_unique(texts[key], old, label=f"anchor for {path}")
        texts[key] = replace_exact(texts[key], old, new)
        planned.append((path, old, new))
    return planned


def plan_mutations(specs, *, after=None):
    """`_plan` for `--mutate FILE OLD_FILE NEW_FILE` triples, whose anchors live in files."""
    return _plan(specs, _read_anchor, after)


class RevertError(ValueError):
    """A --revert that cannot mean anything; refused before anything is written."""


def _git(args, cwd) -> subprocess.CompletedProcess:
    # LC_ALL=C: nothing here parses git's messages, but a refusal quoting one should not switch
    # language with the host's locale.
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                          env={**os.environ, "LC_ALL": "C"})


def resolve_revert(path_arg, rev):
    """(path, the file's text at REV as a checkout would write it, REV's 40-character sha).

    `git cat-file --filters` applies the eol and smudge conversion a checkout does, so a CRLF
    work tree gets CRLF text back rather than the LF blob. Refused: a path outside a git work
    tree, a REV that is not a commit, a file absent at REV, and a work tree already identical to
    REV - that arm would change nothing, so its SURVIVED would be vacuous.
    """
    path = Path(path_arg)
    if not path.is_file():
        raise RevertError(f"not a file: {path}")
    real = path.resolve()
    top = _git(["rev-parse", "--show-toplevel"], real.parent)
    if top.returncode != 0:
        raise RevertError(f"{path} is not inside a git work tree")
    sha = _git(["rev-parse", "--verify", "-q", f"{rev}^{{commit}}"], real.parent)
    if sha.returncode != 0:
        raise RevertError(f"{rev!r} does not resolve to a commit")
    sha_text = sha.stdout.decode("ascii").strip()
    rel = real.relative_to(Path(top.stdout.decode("utf-8").strip()).resolve()).as_posix()
    blob = _git(["cat-file", "--filters", f"{sha_text}:{rel}"], real.parent)
    if blob.returncode != 0:
        raise RevertError(f"{path} does not exist at {rev}")
    text = blob.stdout.decode("utf-8")
    if text == _read_source(path):
        raise RevertError(f"{path} already matches {rev}: the arm would change nothing")
    return path, text, sha_text


def plan_reverts(specs):
    """Whole-file entries (path, None, text at REV) for run_arm, and one report dict per revert.

    `old` is None for a whole-file replacement: the file's current text as an anchor would be
    unique by construction, but an empty file would make it the empty string, which matches
    everywhere."""
    planned, reports, seen = [], [], set()
    for path_arg, rev in specs:
        path, text, sha = resolve_revert(path_arg, rev)
        if path.resolve() in seen:
            raise RevertError(f"{path} is reverted twice in one arm")
        seen.add(path.resolve())
        planned.append((path, None, text))
        reports.append({"path": str(path_arg), "rev": rev, "sha": sha})
    return planned, reports


def plan_text_mutations(specs):
    """`_plan` for (file, old text, new text) triples, as a battery spec carries them."""
    return _plan(specs, _match_endings)


#: Journals this process wrote and has not yet seen restored; what an interrupt reports on.
_LIVE_JOURNALS: list[Journal] = []

#: Signals that stop this tool from outside. Each is turned into ArmInterrupted, so the arm's
#: `finally` kills the arm's process tree and restores the sources before the process ends.
_STOP_SIGNALS: tuple[int, ...] = tuple(
    int(getattr(signal, name)) for name in ("SIGTERM", "SIGHUP", "SIGINT", "SIGBREAK")
    if hasattr(signal, name))


class ArmInterrupted(BaseException):
    """A stop signal arrived. A BaseException, so no `except Exception` or `except OSError` on
    the way out can swallow it and carry on with a mutated source."""

    def __init__(self, signum: int) -> None:
        super().__init__(signum)
        self.signum = signum


def _on_stop_signal(signum: int, _frame: FrameType | None) -> NoReturn:
    # A second signal while the restore runs would cut it half-way: ignore every stop signal from
    # here on; the process ends as soon as the restore is done.
    for sig in _STOP_SIGNALS:
        signal.signal(sig, signal.SIG_IGN)
    raise ArmInterrupted(signum)


@contextmanager
def _restore_on_stop_signals() -> Generator[None]:
    """Install the stop handlers for the duration of a run; the previous ones afterwards."""
    previous: dict[int, Any] = {}
    try:
        for sig in _STOP_SIGNALS:
            try:
                previous[sig] = signal.signal(sig, _on_stop_signal)
            except (ValueError, OSError):   # not the main thread, or not settable here
                continue
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _interrupted(signum: int) -> int:
    """What a stop signal ends with: a line saying whether the sources are back, 128 + signum.

    No envelope under --json, as for a Ctrl-C: nothing was answered."""
    name = signal.Signals(signum).name
    if _LIVE_JOURNALS:
        paths = ", ".join(entry["path"] for j in _LIVE_JOURNALS for entry in j.entries)
        print(f"mutation_arm: stopped by {name}; RESTORE FAILED for {paths} - the originals are "
              f"kept in {', '.join(str(j.directory) for j in _LIVE_JOURNALS)}, and the next "
              f"mutation_arm start restores them", file=sys.stderr)
    else:
        print(f"mutation_arm: stopped by {name}; every mutated source was restored",
              file=sys.stderr)
    return 128 + signum


def _report_recovery(recovery: Recovery) -> None:
    for path in recovery.restored:
        print(f"mutation_arm: RESTORED {path} - an earlier run was killed with its mutation on "
              f"disk; its journal held the original", file=sys.stderr)
    for conflict in recovery.conflicts:
        print(f"mutation_arm: WARNING {conflict.path} holds neither its original nor the mutation "
              f"a killed run (pid {conflict.pid}) left in it; its original is {conflict.original}",
              file=sys.stderr)
    for directory in recovery.unreadable:
        print(f"mutation_arm: WARNING unreadable restore journal {directory} - inspect it by hand",
              file=sys.stderr)


def _blocked(recovery: Recovery, paths: Iterable[str], *, as_json: bool) -> int | None:
    """Refuse, before anything is written, a plan touching a file a journal leaves unsafe."""
    lines = recovery.blocking(paths)
    if not lines:
        return None
    return _refuse("refused, nothing written - " + "; ".join(lines), as_json=as_json)


def _mutant_texts(planned: list[tuple[Path, str | None, str]]) -> dict[Path, str]:
    """Each source's full mutated text by resolved path, computed BEFORE anything is written.

    The journal records the exact bytes each file will hold, and writing each file once leaves no
    half-applied state between two mutations to the same file that a kill could freeze."""
    texts: dict[Path, str] = {}
    for path, old, new in planned:
        key = Path(path).resolve()
        current = texts[key] if key in texts else _read_source(key)
        texts[key] = new if old is None else replace_exact(current, old, new)
    return texts


def run_arm(planned, nodeid, *, runner=None, timeout=None, command=False, log_path=None):
    """Apply every mutation, run the arm, restore from copies taken first. Returns a report.

    `timeout` bounds the arm in SECONDS. Without one a mutation that makes the test spin hangs
    this tool instead of being reported, and a battery of arms stops dead on the first such
    mutation - measured 2026-09-02, where killing the hung run by hand also skipped the restore
    and left a mutated file on disk. The restore is in a `finally`, so a killed arm still
    restores. `nodeid` is one node id or a list of them; `caught_by` names those that failed.
    With `command`, `runner` is the whole arm (a `--cmd` such as `cargo test`), run as it is,
    and judged by :func:`command_verdict` instead of pytest's summary. `log_path` receives the
    arm's whole output.
    """
    runner = runner or [sys.executable, "-m", "pytest"]
    # Before anything is written: a cache predating the mutation can be served IN PLACE of it when
    # the mutation preserves the file's size and lands in the same second, which reports a test as
    # SURVIVED though the mutant never ran.
    purged = purge_bytecode([path for path, _, _ in planned])
    mutants = _mutant_texts(planned)
    # The originals go to an ON-DISK journal before the first write, not a temp dir: a kill this
    # process cannot catch (SIGKILL, a caller's tree kill) skips every finally, and only a record
    # the next start can find puts the source back. See _arm_journal.
    journal = Journal.create({path: text.encode("utf-8") for path, text in mutants.items()})
    _LIVE_JOURNALS.append(journal)
    saved = {Path(entry["path"]): journal.original(entry) for entry in journal.entries}
    returncode, output, error = None, "", None
    try:
        try:
            for path, text in mutants.items():
                _write_source(path, text)
        except OSError as exc:
            # An unwritable source must not escape as a traceback: its exit 1 reads as
            # SURVIVED. The restore below still runs for whatever was already written.
            error = f"could not apply the mutation: {exc}"
        else:
            try:
                returncode, output = (_run_command(runner, timeout) if command
                                      else _run_pytest(runner, nodeid, timeout))
            except OSError as exc:
                # The mutation is ON DISK by now, so this must not escape to main(), whose
                # handler says the arm was refused before mutating.
                error = f"could not start the arm: {exc}"
    finally:
        # Also on a signal turned into ArmInterrupted: that is how a caller's kill restores.
        restored = _restore(saved)
        if restored:
            # Kept on a failed restore, so the next start retries it from the same copies.
            journal.discard()
            _LIVE_JOURNALS.remove(journal)
        # Belt and braces: the flag above stops this arm writing bytecode, but a caller
        # supplying its own runner can put the writing back. Reported, never raised: the
        # arm has run and been restored, and a raise here reached main() as "refused
        # before mutating" and dropped the verdict the arm earned.
        removed, left = remove_bytecode(list(saved))
        purged += removed
    if error:
        verdict, reason = Verdict.ERROR, error
    elif command:
        verdict, reason = command_verdict(returncode, output)
    else:
        verdict = verdict_for(returncode, output)
        reason = did_not_run_reason(returncode, output or "") or failure_reason(output) or (
            runner_hint(output, runner) if verdict == Verdict.INCONCLUSIVE else None)
    already_failed = failed_before_timeout(output) if verdict == Verdict.TIMEOUT and not command \
        else []
    if verdict == Verdict.TIMEOUT and not command:
        reason = TIMEOUT_NOTE
        if already_failed:
            reason = (f"{', '.join(already_failed)} had already FAILED before the timeout, so the "
                      f"arm is likely KILLED: rerun with a --timeout above the longest wait of "
                      f"ANY test the arm runs, or --test only the test meant to catch it; "
                      f"{TIMEOUT_NOTE}")
    return {
        "mutations": [{"path": str(p)} for p, _, _ in planned],
        "test": nodeid,
        "pytest_returncode": returncode,
        "timeout_s": timeout,
        "verdict": verdict,
        "failure": reason,
        "caught_by": [] if error or command else failed_nodeids(output),
        "failed_before_timeout": already_failed,
        "killed_by": (killed_by(output or "") if verdict == Verdict.KILLED and not command
                      else None),
        "output_tail": output_tail(output or ""),
        "log": _write_log(log_path, output or ""),
        "restored": restored,
        "bytecode_purged": purged,
        "bytecode_left": left,
    }


def _run_pytest(runner, nodeid, timeout):
    """(returncode, merged output) of the arm; returncode None when it hit the timeout.

    `-vv`, not `-q`: below that verbosity pytest trims each summary line to the terminal width
    and drops the message entirely when the node id alone fills it, and a captured child sees a
    narrow default width. Widening COLUMNS instead would reach the tests themselves, whose
    rendering can depend on it.
    """
    nodeids = [nodeid] if isinstance(nodeid, str) else list(nodeid)
    return _run_bounded([*runner, *nodeids, "-vv", "--no-header", "-rfE", "--tb=no",
                         "-p", "no:cacheprovider"], timeout)


def _run_command(argv, timeout):
    """(returncode, merged output) of a ``--cmd`` arm; returncode None at the timeout.

    Its leading `NAME=value` tokens are the arm's environment, so the baseline and every arm of a
    battery run under the same variables.
    """
    env, program = split_env_assignments(argv)
    return _run_bounded(program, timeout, env=env)


#: Seconds to collect a killed tree's output. A grandchild that escaped the kill can still hold
#: the pipes; past this the output is given up rather than the restore waited on.
_DRAIN_S = 10


def _run_bounded(argv, timeout, env=None):
    """(returncode, merged output) of `argv`; returncode None when it hit `timeout`.

    The arm runs as a process TREE (cargo, uv and pytest start children), and killing only the
    direct child left the rest running on the mutant. On Windows it was worse: a grandchild kept
    the inherited pipes open, so collecting the output hung until it exited and the mutated
    source stayed on disk the whole time. So the whole tree is killed: its own process group on
    POSIX, `taskkill /T` on Windows. Any interruption (Ctrl-C included) kills the tree too, since
    a child in its own session no longer receives the terminal's SIGINT. `env` holds variables
    set for this run only, on top of the real environment.
    """
    proc = subprocess.Popen(
        argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace", start_new_session=os.name != "nt",
        # Merged onto the real environment, never a fresh dict: on Windows a child without
        # SystemRoot loses Winsock and dies with EMPTY output.
        env={**os.environ, **(env or {}), "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        return None, _drain(proc)
    except BaseException:
        _kill_tree(proc)
        raise
    return proc.returncode, out + err


def _kill_tree(proc) -> None:
    """Kill `proc` and every process it started; never raises."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           timeout=30, check=False)
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _drain(proc) -> str:
    """Whatever the killed tree managed to emit, or a note when its pipes stay held."""
    try:
        out, err = proc.communicate(timeout=_DRAIN_S)
    except subprocess.TimeoutExpired:
        return f"(output not collected: the pipes were still held {_DRAIN_S}s after the kill)\n"
    return (out or "") + (err or "")


def _restore(saved) -> bool:
    """Put every saved copy back; True only when every file now matches its copy byte for byte.

    A file that already matches is left alone, so a source that could never be written (and so
    was never changed) is not reported as a failed restore. The content goes back with a FRESH
    mtime, never the original one: copy2 put the old mtime back, older than the build made from
    the mutant, so cargo and make reused the MUTANT build for the restored source. A copy that cannot be written back is
    reported as False rather than raised: raising here would replace the verdict with a
    traceback and skip the loud RESTORE FAILED that this outcome needs.
    """
    restored = True
    for path, copy in saved.items():
        try:
            if path.read_bytes() != copy.read_bytes():
                shutil.copyfile(copy, path)
                os.utime(path)
            restored = restored and path.read_bytes() == copy.read_bytes()
        except OSError:
            restored = False
    return restored


#: The --battery file's layout, shown by --help: it lived only in the module docstring, and a
#: session writing its first spec had to grep the source for it.
BATTERY_SPEC_HELP = """\
--battery SPEC.json layout:
  {"tests": ["tests/t.py::test_a", ...],
   "arms": [{"label": "L", "file": "src/x.py", "old": "TEXT", "new": "TEXT"},
            {"label": "L2", "mutations": [{"file": F, "old": O, "new": N}, ...],
             "tests": ["tests/t.py::test_b"]}]}
  "tests" (top level) runs for every arm without its own; an arm's own "tests" replaces it for
  that arm. The baseline runs every listed test unmutated, first and last. A bare list of arms
  is accepted too (then --test names the tests). With --cmd the spec needs no "tests"."""


def _parse(argv):
    ap = EnvelopeArgumentParser(
        envelope_command="mutation_arm",
        description="Mutate by exact anchor, run one test arm (or a battery of labelled arms), "
                    "restore from a copy taken first.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=BATTERY_SPEC_HELP)
    ap.add_argument("--mutate", nargs=3, action="append", metavar=("FILE", "OLD_FILE", "NEW_FILE"),
                    help="repeatable; every mutation is applied together as ONE arm")
    ap.add_argument("--revert", nargs=2, action="append", metavar=("FILE", "REV"),
                    help="repeatable; replace FILE with its text at REV for the arm (applied "
                         "before any --mutate), restored like a mutation")
    ap.add_argument("--test", action="append", default=None, metavar="NODEID",
                    help="ONE pytest node id to run (repeatable: every one runs in the same arm; "
                         "required with --mutate; with --battery it replaces the spec's tests). "
                         "A value holding several space-separated paths is refused")
    ap.add_argument("--battery", default=None, metavar="SPEC.json",
                    help="run every labelled arm in this JSON spec, baseline green first and last")
    ap.add_argument("--timeout", type=float, default=None, metavar="SECONDS",
                    help="bound each arm; a mutation can make a test SPIN rather than fail")
    ap.add_argument("--log-dir", default=None, metavar="DIR",
                    help="keep each arm's whole output in a file under DIR (created if missing)")
    runner = ap.add_mutually_exclusive_group()
    runner.add_argument("--python", default=None, metavar="PATH",
                        help="interpreter that runs the arm as PATH -m pytest "
                             "[default: ./.venv's python, else this interpreter]")
    runner.add_argument("--with", dest="with_deps", action="append", default=[], metavar="DEP",
                        help="run the arm under uv run --no-project --with pytest --with DEP "
                             "(repeatable), for a project with no venv of its own")
    runner.add_argument("--cmd", default=None, metavar="COMMAND",
                        help="a NON-pytest arm, e.g. \"cargo test -p crate\", split without a shell "
                             "and run as it is: exit 0 survived, a failure killed, a mutant that "
                             "does not build (or a command that cannot run) inconclusive. Leading "
                             "NAME=value tokens set the arm's environment. Replaces "
                             "--test; with --battery the spec needs no tests")
    ap.add_argument("--json", action="store_true", help="machine-readable envelope")
    return ap.parse_args(argv)


@guarded("mutation_arm")
def main(argv=None) -> int:
    """Run one arm or a battery. An uncaught exception exits 2 (with the envelope under --json),
    never Python's traceback exit 1, which is this tool's SURVIVED."""
    args = _parse(argv)
    _tolerate_unencodable_output()

    if _ANCHOR_IMPORT_ERROR is not None:
        return _refuse(f"cannot import the sibling anchor_edit.py: {_ANCHOR_IMPORT_ERROR}",
                       as_json=args.json)
    if args.battery and args.mutate:
        return _refuse("--battery and --mutate are separate modes; give one", as_json=args.json)
    if args.battery and args.revert:
        return _refuse("--battery and --revert are separate modes; give one", as_json=args.json)
    try:
        runner, source = (command_runner(args.cmd) if args.cmd is not None
                          else resolve_runner(args.python, args.with_deps))
    except RunnerError as exc:
        return _refuse(f"refused, nothing written - {exc}", as_json=args.json)
    if not args.json:
        print(f"mutation_arm: runner {' '.join(runner)} ({source})", file=sys.stderr)
    # Before any source is read: a file an earlier killed run left mutated would otherwise be
    # planned against, copied as this run's "original", and restored to the MUTANT.
    recovery = recover()
    _report_recovery(recovery)
    with _restore_on_stop_signals():
        try:
            if args.battery:
                return _main_battery(args, runner, source, recovery)
            return _main_single(args, runner, source, recovery)
        except ArmInterrupted as exc:
            return _interrupted(exc.signum)


def _main_single(args, runner, source, recovery: Recovery | None = None) -> int:
    if not args.mutate and not args.revert:
        return _refuse("no --mutate or --revert given", as_json=args.json)
    command = args.cmd is not None
    if command and args.test:
        return _refuse("--test names a pytest node; with --cmd the command itself is the arm: drop --test",
                       as_json=args.json)
    if not args.test and not command:
        return _refuse("--test is required with --mutate or --revert", as_json=args.json)
    try:
        tests = None if command else check_node_ids(args.test, "--test")
    except ValueError as exc:
        return _refuse(f"refused, nothing written - {exc}", as_json=args.json)
    shown = args.cmd if command else " ".join(tests)
    targets = [m[0] for m in args.mutate or []] + [r[0] for r in args.revert or []]
    refused = _blocked(recovery or Recovery(), targets, as_json=args.json)
    if refused is not None:
        return refused

    try:
        reverted, reverts = plan_reverts(args.revert or [])
        after = {path.resolve(): text for path, _, text in reverted}
        planned = reverted + plan_mutations(args.mutate or [], after=after)
    except UnicodeDecodeError as exc:
        return _refuse(f"refused, nothing written - a source, anchor file or reverted text is "
                       f"not UTF-8 ({exc.reason} at byte {exc.start})", as_json=args.json)
    except (AnchorError, RevertError, OSError) as exc:
        return _refuse(f"refused, nothing written - {exc}", as_json=args.json)

    try:
        report = run_arm(planned, args.cmd if command else
                         (tests[0] if len(tests) == 1 else tests), runner=runner,
                         timeout=args.timeout, command=command,
                         log_path=_arm_log_path(args.log_dir, 0, "cmd" if command else shown))
    except (AnchorError, OSError) as exc:
        return _refuse(f"refused before mutating - {exc}", as_json=args.json)
    report["runner"], report["runner_source"] = runner, source
    report["reverts"] = reverts

    _warn_restore(report)
    if args.json:
        print(json_envelope(report))
    else:
        for item in reverts:
            print(f"reverted {item['path']} to {item['rev']} ({item['sha']})")
        print(f"{_verdict_label(report)}: {shown}")
        if report["failure"]:
            print(f"  reason: {report['failure']}")
        if report.get("killed_by") == "error":
            print(f"  note: {by_error_note(report)}")
        if report["log"]:
            print(f"  log: {report['log']}")
        _print_output_tail(report)
        _explain_unfinished(report, runner)
    return outcome_code(report)


def _arm_log_path(log_dir, index, label):
    """Where this arm's output goes, the directory created; None without --log-dir.

    Index-prefixed: two labels can differ only in characters the slug replaces. A name already
    taken gets the first free ``-N`` suffix and is claimed with an exclusive create, so separate
    runs sharing one directory - each starting at index 0 - never overwrite each other's log.
    """
    if log_dir is None:
        return None
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    stem = f"{index:02d}-{re.sub(r'[^A-Za-z0-9._-]', '_', label)[:80]}"
    for suffix in ("", *(f"-{n}" for n in range(2, 10_000))):
        candidate = Path(log_dir) / f"{stem}{suffix}.log"
        try:
            with candidate.open("x", encoding="utf-8"):
                return candidate
        except FileExistsError:
            continue
    raise OSError(f"no free log name for {stem!r} in {log_dir}")


def _print_output_tail(arm, indent="  ") -> None:
    """The end of the output of an arm no pytest summary explains: what the one-line reason cannot
    say. A pytest arm that killed names its failing test instead, and a survivor has nothing to
    explain."""
    if arm.get("output_tail") and not arm.get("caught_by") and arm["verdict"] != Verdict.SURVIVED:
        print(f"{indent}output:")
        for line in arm["output_tail"].splitlines():
            print(f"{indent}  {line}")


def _warn_restore(report) -> None:
    if not report["restored"]:
        print("mutation_arm: RESTORE FAILED - the files on disk are NOT the originals",
              file=sys.stderr)
    if report["bytecode_left"]:
        print("mutation_arm: the arm ran and the sources were restored, but cached bytecode "
              "survived removal and a later run could execute it instead of the source - delete "
              "it before the next run: " + ", ".join(report["bytecode_left"]), file=sys.stderr)


def _explain_unfinished(report, runner) -> None:
    if report["verdict"] == Verdict.INCONCLUSIVE:
        print(f"  pytest exit {report['pytest_returncode']} - the arm did not run",
              file=sys.stderr)
        if report["pytest_returncode"] in _PYTEST_DID_NOT_RUN:
            print(f"  {_PYTEST_DID_NOT_RUN[report['pytest_returncode']]}", file=sys.stderr)
        if report["pytest_returncode"] == 1:
            print("  no FAILED/ERROR line in pytest's summary: does "
                  f"{runner[0]} have pytest and the project? Name the project's interpreter "
                  "with --python.", file=sys.stderr)
    if report["verdict"] == Verdict.TIMEOUT:
        print(f"  killed at {report['timeout_s']}s - the arm did not finish, so this says "
              "nothing about whether it would have noticed; the mutation may make it SPIN",
              file=sys.stderr)


def outcome_code(report) -> int:
    """The exit code a finished arm earns: its verdict's, unless the restore or the purge failed.

    The one place the code is decided, so the envelope's "ok" and the process exit cannot disagree.
    """
    if not report["restored"] or report["bytecode_left"]:
        return EXIT_ERROR
    return exit_code_for(report["verdict"])


def json_envelope(report) -> str:
    """The --json envelope. "ok" is false exactly when the exit code is 2 (an error): SURVIVED
    exits 1 as the FINDING, so it is still ok. Derived from outcome_code, never set on its own -
    a literal true here reported every inconclusive, timed-out and unrestored arm as ok."""
    return render(envelope_for_exit(outcome_code(report), "mutation_arm", report))


def _refuse(message: str, *, as_json: bool) -> int:
    """Report a refusal (exit 2) on stderr, and on stdout too as an envelope under --json:
    a caller parsing stdout would otherwise read an empty string, which fails as a JSON error
    rather than as the refusal it was."""
    print(f"mutation_arm: {message}", file=sys.stderr)
    if as_json:
        emit(EXIT_ERROR, "mutation_arm", error=message)
    return EXIT_ERROR


# ---- battery --------------------------------------------------------------------------------


class BatteryError(ValueError):
    """A battery spec that cannot be run as written; refused before anything is written."""


def _str_list(value, what: str) -> list[str]:
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, list) or not items or not all(
            isinstance(item, str) and item.strip() for item in items):
        raise BatteryError(f"{what} must be a node id or a non-empty list of them")
    try:
        return check_node_ids(items, what)
    except ValueError as exc:
        raise BatteryError(str(exc)) from None


#: Printed with a refused arm: the spec form differs from --mutate, whose OLD and NEW are FILES.
_ARM_SHAPE = (' - write each mutation as {"file": PATH, "old": TEXT, "new": TEXT} with the old and '
              'new text inline (not paths to anchor files, unlike --mutate), on the arm beside '
              '"label" or as a list in "mutations": [{"file": ..., "old": ..., "new": ...}]')
_ARM_KEYS = {"label", "file", "old", "new", "mutations", "tests"}


def _unknown_arm_keys(arm: dict) -> str:
    unknown = sorted(key for key in arm if key not in _ARM_KEYS)
    return f" (keys this arm has that a spec does not read: {unknown})" if unknown else ""


def _arm_mutations(arm: dict, label: str) -> list[tuple[str, str, str]]:
    raw = arm.get("mutations")
    if raw is None:
        raw = [{key: arm[key] for key in ("file", "old", "new") if key in arm}]
    if not isinstance(raw, list) or not raw:
        raise BatteryError(f"arm {label!r}: mutations must be a non-empty list")
    out = []
    for mutation in raw:
        if not isinstance(mutation, dict):
            raise BatteryError(f"arm {label!r}: a mutation must be an object")
        missing = [key for key in ("file", "old", "new")
                   if not isinstance(mutation.get(key), str)]
        if missing:
            raise BatteryError(f"arm {label!r}: a mutation lacks {', '.join(missing)}"
                               + _ARM_SHAPE + _unknown_arm_keys(arm))
        out.append((mutation["file"], mutation["old"], mutation["new"]))
    return out


def load_battery(path, override_tests=None, *, need_tests=True):
    """`(tests, [(label, [(file, old, new)], arm_tests or None)])` from a battery spec file.

    The spec is `{"tests": [...], "arms": [...]}` or a bare list of arms (then `--test` names the
    tests). Labels must be unique: the report is read BY label, and two arms sharing one would
    make a surviving arm read as its killed twin.
    """
    try:
        spec = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise BatteryError(f"cannot read --battery {path}: {exc}") from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise BatteryError(f"--battery {path} is not JSON: {exc}") from exc
    arms_raw = spec if isinstance(spec, list) else spec.get("arms") if isinstance(spec, dict) else None
    if not isinstance(arms_raw, list) or not arms_raw:
        raise BatteryError("the battery has no arms (want {\"tests\": [...], \"arms\": [...]})")
    tests_raw = override_tests or (spec.get("tests") if isinstance(spec, dict) else None)
    tests = _str_list(tests_raw, "tests") if tests_raw else []
    arms, seen = [], set()
    for arm in arms_raw:
        if not isinstance(arm, dict) or not isinstance(arm.get("label"), str) or not arm["label"]:
            raise BatteryError("every arm needs a non-empty string \"label\"")
        label = arm["label"]
        if label in seen:
            raise BatteryError(f"duplicate arm label {label!r}")
        seen.add(label)
        arm_tests = _str_list(arm["tests"], f"arm {label!r} tests") if "tests" in arm else None
        arms.append((label, _arm_mutations(arm, label), arm_tests))
    if need_tests and not tests:
        tests = _tests_from_arms(arms)
    return tests, arms


def _tests_from_arms(arms):
    """The baseline's tests when only the arms name any: every arm's, each once, in order."""
    for label, _, arm_tests in arms:
        if not arm_tests:
            raise BatteryError(f"the battery names no tests for arm {label!r}: give \"tests\" "
                               "in the spec, on that arm, or --test")
    return list(dict.fromkeys(test for _, _, arm_tests in arms for test in arm_tests))


def _baseline(runner, tests, timeout, command=False) -> dict:
    """The tests run UNMUTATED. Green only on exit 0: 5 (nothing collected) is not green."""
    try:
        returncode, output = (_run_command(runner, timeout) if command
                              else _run_pytest(runner, tests, timeout))
    except OSError as exc:
        return {"green": False, "pytest_returncode": None, "failure": f"could not start: {exc}"}
    if returncode == 0:
        failure = None
    elif command:
        failure = command_verdict(returncode, output)[1] or f"exit {returncode}"
    else:
        failure = (did_not_run_reason(returncode, output) or failure_reason(output)
                   or runner_hint(output, runner) or f"pytest exit {returncode}")
    return {"green": returncode == 0, "pytest_returncode": returncode, "failure": failure}


def run_battery(arms, tests, *, runner, timeout=None, command=False, log_dir=None) -> dict:
    """Baseline, then every arm in turn (each restored before the next), then the baseline again.

    `arms` holds (label, planned, arm_tests) with every anchor already validated. A red baseline
    runs no arm at all: every arm would then read KILLED by a failure that predates it. A failed
    restore stops the battery - the next arm would mutate a file that is not the original.
    """
    purge_bytecode([path for _, planned, _ in arms for path, _, _ in planned])
    # Every test ANY arm runs, unmutated: an arm's own tests outside the top-level list were never
    # run green, so one already red on its own read KILLED beside a GREEN baseline (measured).
    checked = list(dict.fromkeys([*tests, *(t for _, _, own in arms for t in own or [])]))
    result = {"tests": checked, "baseline": _baseline(runner, checked, timeout, command),
              "arms": [], "final_baseline": None}
    if not result["baseline"]["green"]:
        return result
    for index, (label, planned, arm_tests) in enumerate(arms):
        try:
            report = run_arm(planned, arm_tests or tests, runner=runner, timeout=timeout,
                             command=command, log_path=_arm_log_path(log_dir, index, label))
        except (AnchorError, OSError) as exc:
            report = {"verdict": Verdict.ERROR, "failure": f"refused before mutating - {exc}",
                      "caught_by": [], "killed_by": None, "restored": True,
                      "bytecode_left": []}
        result["arms"].append({"label": label, **report})
        if not report["restored"]:
            break
    result["final_baseline"] = _baseline(runner, checked, timeout, command)
    return result


def battery_code(result) -> int:
    """0 every arm killed, 1 some arm survived, 2 anything that leaves the answer unknown.

    2 wins over 1: a battery with an inconclusive arm has not measured that arm, so its survivors
    are a partial answer at best.
    """
    if not result["baseline"]["green"] or not (result["final_baseline"] or {}).get("green"):
        return EXIT_ERROR
    codes = [outcome_code(arm) for arm in result["arms"]]
    if EXIT_ERROR in codes:
        return EXIT_ERROR
    return EXIT_NO if EXIT_NO in codes else EXIT_YES


def _main_battery(args, runner, source, recovery: Recovery | None = None) -> int:
    try:
        command = args.cmd is not None
        if command and args.test:
            raise BatteryError("--test names a pytest node; with --cmd the command itself is the arm: drop --test")
        tests, arms_spec = load_battery(args.battery, args.test or None,
                                        need_tests=not command)
        targets = [file for _, mutations, _ in arms_spec for file, _, _ in mutations]
        refused = _blocked(recovery or Recovery(), targets, as_json=args.json)
        if refused is not None:
            return refused
        arms = []
        for label, mutations, arm_tests in arms_spec:
            try:
                arms.append((label, plan_text_mutations(mutations), arm_tests))
            except (AnchorError, OSError, UnicodeDecodeError) as exc:
                raise BatteryError(f"arm {label!r}: {exc}") from exc
    except BatteryError as exc:
        return _refuse(f"refused, nothing written - {exc}", as_json=args.json)

    try:
        result = run_battery(arms, tests, runner=runner, timeout=args.timeout, command=command,
                             log_dir=args.log_dir)
    except (AnchorError, OSError) as exc:
        return _refuse(f"refused before mutating - {exc}", as_json=args.json)
    result.update(mode="battery", runner=runner, runner_source=source)
    code = battery_code(result)
    for arm in result["arms"]:
        _warn_restore(arm)
    if not result["baseline"]["green"] and not command and \
            result["baseline"]["pytest_returncode"] in _PYTEST_DID_NOT_RUN:
        print(f"mutation_arm: the baseline did not run ({result['baseline']['failure']}); no arm "
              f"was run - this is not a red baseline", file=sys.stderr)
    elif not result["baseline"]["green"]:
        print(f"mutation_arm: the baseline is RED before any mutation "
              f"({result['baseline']['failure']}); no arm was run", file=sys.stderr)
    elif not (result["final_baseline"] or {}).get("green"):
        print("mutation_arm: the baseline is RED after the battery - check the sources",
              file=sys.stderr)
    if args.json:
        print(render(envelope_for_exit(code, "mutation_arm", result)))
    else:
        _print_battery(result)
    return code


def _print_battery(result) -> None:
    print(f"baseline: {'GREEN' if result['baseline']['green'] else 'RED'}")
    for arm in result["arms"]:
        line = f"{_verdict_label(arm):<12} {arm['label']}"
        if arm["caught_by"]:
            line += "  caught by: " + ", ".join(arm["caught_by"])
        elif arm["verdict"] != Verdict.SURVIVED and arm.get("failure"):
            line += f"  ({arm['failure']})"
        print(line)
        if arm.get("killed_by") == "error":
            print(f"    note: {by_error_note(arm)}")
        _print_output_tail(arm, indent="    ")
    if result["final_baseline"] is not None:
        print(f"final baseline: {'GREEN' if result['final_baseline']['green'] else 'RED'}")


def _tolerate_unencodable_output() -> None:
    """A cp1252 console must not crash the report: that traceback exits 1, which reads SURVIVED."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors="backslashreplace")
        except (ValueError, OSError):
            continue


if __name__ == "__main__":
    sys.exit(main())
