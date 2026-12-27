# /// script
# requires-python = ">=3.14"
# ///
"""Run quality gates, keep their REAL exit status, and only then run a follow-up action.

Why: the recurring footgun is `<gate> 2>&1 | grep summary && git push`. A pipeline exits with
its LAST element's status, so grep/head/tail succeed even when the gate failed - the `&&`
fires and a red state gets pushed. Writing `echo "RC=$?"` after a pipe records the same wrong
status. Hit three times in one session (twice unnoticed, once caught by the PreToolUse guard),
which is why this exists: the guard blocks the wrong form but does not supply the right one.

Each gate runs via subprocess with NO shell and NO pipe, so `returncode` is the gate's own.
Output goes to a log AS IT ARRIVES (stdout and stderr merged, in the order the gate wrote them),
so a watcher polling the log sees a running gate move; summary lines and the test count are read
from the same stream line by line, never from a pipe that could mask the status, and the output
is never held in memory whole.

A gate is given either as one quoted string (`--gate "<cmd ...>"`, or a lone positional), which
is split into argv by the platform's own rules, or after `--`, where the tokens are ALREADY real
argv and are taken verbatim - a `name=` prefix is only read on the quoted form.

Quote that string with DOUBLE quotes, on every platform. Splitting is shlex on POSIX and
CommandLineToArgvW on Windows, and a Windows command line has no single-quoting at all: a single
quote arrives as an ordinary character glued to the argument, which then splits at its spaces
anyway. So `--gate 'pytest -q'` is ONE gate on POSIX and two broken arguments on Windows.

A gate is labeled by the `--name` written AFTER it (or a single-word `name=command` prefix);
written order is the pairing, so a name can never land on a gate the user did not name. A
lone positional gate (`-- <cmd ...>`) may be labeled by a single `--name` too, since there is
then only one gate to label. Any other placement, and an empty label, is a usage error (exit 2),
never a gate result. An unnamed gate is labeled by its whole command, never by argv[0].

Two ways a correct exit status still proves nothing, both closed here:

  * A SHARED log. The default used to be one fixed `<tempdir>/gate.log`. Gates APPEND, so two
    runs at once (parallel agents, two worktrees, a CI matrix cell) wrote into one file and each
    read the other's lines back - measured 2026-07-29, a PASS was read beside a different
    worktree's log. The default is now a fresh per-invocation file; `--log` still pins an
    explicit path, which is what a caller who wants to read the log afterwards should use.
  * A filter that matched NOTHING. `pytest -k <typo>` and `cargo test <prefix no test starts
    with>` run zero tests and exit 0, so the status says green about work that never happened.
    Each gate's output is now read for the count the runner itself reports, that count is
    printed, and a recognised count of ZERO fails the gate whatever it exited. Recognised:
    pytest, cargo/libtest, unittest (`Ran 0 tests`) and go test (every package line
    `[no tests to run]`). A gate that is not one of those reports no count and is judged on its
    status alone - so a zero run of any OTHER runner still passes.

A malformed invocation - an empty gate (`--gate ""` or `-- ""`), an unclosed quote, a bad
--summary regex, or a --name whose nearest preceding gate is the positional one beside a --gate
(which gate it labels is ambiguous) - is a usage error, exit 2, never a traceback. On Windows a bare `npm`/`yarn`/`pnpm` (a `.cmd` shim) that
CreateProcess cannot find is retried through PATHEXT instead of reading as rc=127.

Gates run WITHOUT a shell, so `cd sub && pytest` or `FOO=1 pytest` is not a gate. Say it with
options instead: `--cwd DIR` and `--env K=V` (repeatable) apply to every gate and to `--then`;
`--gate-cwd DIR` and `--gate-env K=V` written AFTER a --gate apply to that gate only and override
the global ones. An env value is ADDED to the inherited environment, never a replacement for it.
A missing directory or a malformed K=V is a usage error, exit 2. `--gate-env K=@path` reads the
value from that file (trailing newlines dropped, as `$(cat path)` would; `K=@@x` is the literal
`@x`), which is how a commit message reaches `make push` with no shell anywhere.

For the same reason a quoted gate string holding a command substitution (`$(...)` or a backtick)
is a usage error, exit 2, naming the token: no shell would expand it, so the program would get the
characters - measured, `make push MSG="$(cat msgfile)"` as a gate pushed a commit titled with the
unexpanded text. Tokens after a word naming a shell (`bash -c '...'`) are that shell's script and
are allowed; tokens after `--` are real argv and are taken verbatim, as always.

A bare shell operator as its own word (`&&`, `||`, `|`, `;`) in a quoted gate is refused the same
way: one command per --gate, repeated in run order. A quoted or escaped one (`";"`, or the `\\;`
that `find -exec` ends with) is an ordinary argument and passes. And a positional written WITHOUT
`--` beside a --gate is accepted only when it is one token holding a space (a quoted command):
`--gate make test` reaches argparse as `--gate make` plus a stray `test`, and running both as gates
turned a missing quote into a green that never ran the suite.

The report on stdout prints each gate's line INDENTED by two spaces (`  [PASS] <cmd> (rc=0)`), so a
caller must match it unanchored; the closing `ALL GATES PASSED` / `GATE RED - follow-up NOT run`
line is not indented. The same report is then appended to the log, after the gates' output, so a
watcher polling the log sees the verdict too: a log ending at a gate's last output line read
exactly like a run still going. Each run in the log starts with `##### gate run <time> #####`
followed by `cwd: <dir>` and `repo: <work tree top level>` (a gate with its own --gate-cwd names
it under its `=== gate:` line), because several sessions gating the same command left logs that
differed in nothing else. A run appended to a log that already held one names its header's line
number in the closing report; that report never quotes the header text, so a grep for the header
matches the run headers and nothing the gate itself wrote (a gated command that prints the marker
text can still add a match of its own). When the earlier log cannot be read (a write-only file),
the line number is left out and the report says the run starts at its own header.

A `--then` follow-up is logged after that report: `=== then: <cmd> ===`, its stdout and stderr as
they arrive, then `=== then: rc=N ===`, so a push that failed can be read afterwards. The caller
still gets both streams live, each on its own. On a terminal the follow-up keeps the terminal and
the log holds only the command and its code. A process the follow-up leaves running does not hold
the runner, and must redirect its own output: the pipe it inherited closes when the runner exits.

A log that does not exist yet is created readable by its owner only; an existing one keeps its
mode. The log holds the command lines and their output as they are, so keep secrets off the
command line. Rejected: masking tokens and URLs in it. A pattern list misses some secrets while the
reader takes the log for clean, and it changes the output the log exists to keep.

A gate can REWRITE the tree it checks (bmk's `make test` runs `ruff format` and `ruff --fix`, and
re-locks), so a green run certifies the rewritten tree, not the commit about to be pushed.
Measured: ALL GATES PASSED, the push went out without the two files the gate had fixed, and CI
failed on ruff. So `git status` of each work tree the gates run in is read before and after, and
every path dirty after the run and not in that same state before it is named on a
`[CHANGED BY GATE]` line above the verdict (the log file itself excluded). A path the run made
clean (a gate that commits) is not named.

Each gate gets `--timeout MINUTES` (default 60, 0 for no limit). At the limit the gate and the
processes below it are killed and it is a FAIL whose line says `timed out after N min` (rc=124, the
code `timeout(1)` uses); the gates after it still run, `--then` does not. It covers the time its
OUTPUT stays open too: a process the gate left behind can hold that pipe after the gate exited. A
process whose own parent has already ended is not found by the kill and may live on; the run ends
without it. `--then` has no limit.

Exit codes: 0 every gate passed (or, with --then, the follow-up's own code); a red run exits the
single failing gate's OWN code where that is unambiguous (a taxonomy code such as 2 survives),
else 1; 2 when the runner itself could not do its job - a gate that could not be STARTED (not
found, not executable; a gate that ran and exited 127 keeps its 127), a log it cannot write, a
usage error, or a crash. Note the overlap: a gate's own 2 passes through as 2 too, and the report
lines say which it was.

Run (plain python3, NOT uv run: this jig declares no dependencies, and uv run puts its own
ephemeral interpreter on the environment the CHILD gates inherit - measured, a gate shelling
out to `python3 -m pytest` then died with `No module named pytest` and reported a false RED):
  python3 scripts/gate.py --log ~/logs/gate.log -- pytest -q
  python3 scripts/gate.py --log ~/logs/gate.log --summary "passed" \\
      --gate "pytest -q" --name "unit tests" \\
      --gate "ruff check src" \\
      --then "git push origin HEAD"
  python3 scripts/gate.py --cwd sub/project --env PYTHONUTF8=1 --gate "python3 -m pytest -q"

Decisions:
    A gate has a time limit BY DEFAULT, 60 minutes (user decision 2026-12-23). Why: a gate that
    hung on its first read of stdin ran for ten hours, because a background job that never ends
    sends no completion notice, and the written rule to arm a deadline beside each gate had been
    skipped before. Reopen if healthy gates are ended by it. Pinned by
    test_the_option_is_minutes_with_an_hour_as_the_default.
    - Rejected: a process group of its own for each gate, killed as a group. The hook server ends
      a gate by killing the group the gate runs in, and Ctrl-C reaches only the foreground group;
      hooks/process_tree.py finds the descendants without one.
"""

# Run with plain python3, never `uv run`: the command this jig runs inherits the launcher's
# environment, and under uv run a child `python3` resolves to uv's throwaway build env, where
# pytest and the project's packages are missing - a false RED. toolbox-nudge reads this.
LAUNCH_WITH = "python3"

import argparse
import codecs
import io
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO

from _cli_envelope import run_guarded

sys.path.append(str(Path(__file__).resolve().parents[3] / "hooks"))

from process_tree import end_tree  # noqa: E402 - the hooks dir must be on sys.path first


_NAME_WIDTH = 56                                                # keeps one report line readable

# NOT "/tmp": on Windows that string is DRIVE-RELATIVE, not absolute - Path turns it into
# `\tmp`, so the log silently lands on whichever drive happens to be current and the
# "log: ..." line printed at the end names a path the user cannot open.
def default_log_path() -> str:
    """A FRESH log file for THIS invocation - deliberately never a shared, fixed name.

    The old default was the one constant path `<tempdir>/gate.log`. Gates append to it, so two
    runs at the same time interleave into a single file and each one greps the other's output
    back out: measured 2026-07-29, a PASS was read beside another worktree's log. Nothing in the
    report shows it, because the `log:` line names the same path either way - the wrong answer
    is indistinguishable from the right one, which is the exact failure this tool exists to
    prevent, arriving through the log instead of through a pipe.

    mkstemp rather than an f-string on the pid: it creates the file ATOMICALLY under a name
    nothing else holds, so two runs cannot be handed the same path even when they share a pid
    namespace (containers) or a pid has been recycled. The pid stays in the PREFIX because it is
    what a human greps for when several of these are lying around in the temp dir.

    No `dir=`, so mkstemp resolves the temp dir through tempfile.gettempdir() at CALL time and
    TMPDIR set by the caller is honoured. A module constant computed at import would freeze
    whatever was set when the module was first loaded, which is the same "decided once, shared
    by everyone after" shape as the fixed log name being removed here.
    """

    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    fd, path = tempfile.mkstemp(prefix=f"gate-{os.getpid()}-", suffix=".log")
    os.close(fd)                                    # only the NAME is wanted; run_gates reopens it
    return path


def _open_log(path) -> TextIO:
    """Open the log for appending; a log that does not exist yet is created readable by its owner.

    It holds whatever the gates and the follow-up print. The mode goes to the call that creates the
    file, so it is never readable by others even for a moment. An existing file keeps its mode.
    """
    return open(path, "a", encoding="utf-8",
                opener=lambda name, flags: os.open(name, flags, 0o600))


# What a test runner says it RAN. Kept as module constants so the shapes are readable together
# and a new runner is one line rather than a rewrite of the matcher.
# `[^\S\n]*`, not `\s*`: a line start must not absorb the blank lines after it, or every one of
# a long blank run rescans the rest of the run.
_CARGO_RUNNING = re.compile(r"^[^\S\n]*running (\d+) tests?\b", re.MULTILINE)
_PYTEST_SELECTED = re.compile(r"^.*?\b(\d+) selected\b", re.MULTILINE)
_PYTEST_COLLECTED = re.compile(r"^.*?\bcollected (\d+) items?\b", re.MULTILINE)
_PYTEST_NO_TESTS = re.compile(r"^.*\bno tests ran\b", re.MULTILINE)
_UNITTEST_RAN = re.compile(r"^Ran (\d+) tests? in\b", re.MULTILINE)
_GO_OK_LINE = re.compile(r"^ok\s+\S+.*$", re.MULTILINE)
_GO_NOTHING_RUN = "[no tests to run]"
_GO_WARNING = re.compile(r"^testing: warning: no tests to run\b", re.MULTILINE)


def observed_test_count(text: str) -> int | None:
    r"""How many tests the gate's OWN output says it ran, or None if it is not a test run.

    The rules are applied line by line (see `_TestCounter`), so a gate's output can be counted as
    it streams past without being kept.

    None and 0 are DIFFERENT answers and must stay so. None means "this gate is not a test
    runner" - `ruff check`, `git status`, a build - and it goes on being judged by its exit
    status alone. 0 means "a test runner ran and nothing was there to run", which is the state
    this function exists to catch. Defaulting an unrecognised gate to 0 would fail every lint
    gate in every caller's pipeline, so the recogniser has to be able to say "not applicable".

    That is also why the shapes below are narrow rather than a generic "(\d+) (passed|errors)"
    sweep: a linter printing `Found 0 errors.` is a GREEN run, and a matcher loose enough to
    read a count out of it turns the tool's own success line into a red gate.

    cargo/libtest prints one `running N tests` line per test BINARY, so those SUM - a workspace
    whose lib tests ran and whose integration binary matched nothing has still run tests.

    pytest is read in the order that survives DESELECTION, because deselection is precisely the
    zero-match case: `collected 300 items / 300 deselected / 0 selected` is a filter that hit
    nothing, and its `collected` number is 300, so reading `collected` alone reports the empty
    run as a 300-test pass. The SELECTED count wins wherever pytest prints one. `no tests ran`
    is pytest's own wording for the same state under `-q`, where it prints no counts at all.

    Known limit, deliberately left: a `-q` run that DID run tests prints only `5 passed`, which
    is not matched here, so it reports None and is judged on its status. That is the safe
    direction - the dangerous state (zero) is still caught by `no tests ran`, and widening the
    match to the summary line is what would produce the false red described above.

    unittest (and Django's runner) print `Ran N tests in ...`, which SUMS like cargo; before
    Python 3.12 a zero run exited 0, so `Ran 0 tests` is the only evidence of it.

    `go test` prints no count at all in its default mode, only one `ok <pkg> <time>` line per
    package, suffixed `[no tests to run]` when the -run filter matched nothing THERE. So it is a
    zero only when EVERY package line carries that suffix: one package that ran tests beside one
    that matched nothing has still run tests, and its count is simply unknown (None). A bare test
    binary prints just `testing: warning: no tests to run`, which is a zero.
    """
    counter = _TestCounter()
    for line in text.split("\n"):
        counter.feed(line)
    return counter.count()


class _TestCounter:
    """`observed_test_count` gathered one line at a time, holding counts and never the output."""

    def __init__(self) -> None:
        self.cargo: int | None = None
        self.selected: int | None = None
        self.collected: int | None = None
        self.no_tests = False
        self.ran: int | None = None
        self.go_packages = 0
        self.go_all_nothing = True
        self.go_warning = False

    def feed(self, line: str) -> None:
        """Count one output line, given without its newline."""
        self.cargo = _summed(self.cargo, _CARGO_RUNNING.findall(line))
        selected = _PYTEST_SELECTED.findall(line)
        if selected:
            self.selected = int(selected[-1])
        self.collected = _summed(self.collected, _PYTEST_COLLECTED.findall(line))
        self.no_tests = self.no_tests or bool(_PYTEST_NO_TESTS.search(line))
        self.ran = _summed(self.ran, _UNITTEST_RAN.findall(line))
        for package in _GO_OK_LINE.findall(line):
            self.go_packages += 1
            self.go_all_nothing = self.go_all_nothing and _GO_NOTHING_RUN in package
        self.go_warning = self.go_warning or bool(_GO_WARNING.search(line))

    def count(self) -> int | None:
        """The verdict, by the precedence `observed_test_count` documents."""
        for found in (self.cargo, self.selected, self.collected):
            if found is not None:
                return found
        if self.no_tests:
            return 0
        if self.ran is not None:
            return self.ran
        return self._go_count()

    def _go_count(self) -> int | None:
        """0 when go test demonstrably ran nothing anywhere, else None (see observed_test_count)."""
        if self.go_packages:
            return 0 if self.go_all_nothing else None
        return 0 if self.go_warning else None


def _summed(total: int | None, numbers: list[str]) -> int | None:
    """`total` plus `numbers`; None while nothing has been seen, so "absent" stays apart from 0."""
    if not numbers:
        return total
    return (total or 0) + sum(int(n) for n in numbers)


class _OutputScan:
    """What one gate's output says - summary lines and its test count - read as it streams.

    Pieces arrive as the log receives them; a line is judged once its newline arrives (or at the
    end). Only its first `_MATCH_HEAD` characters are kept for that, so one huge line costs a
    bounded amount: every count and summary a runner prints sits in a short line, and the log
    still receives every character."""

    def __init__(self, pattern: re.Pattern[str] | None) -> None:
        self.pattern = pattern
        self.summary_lines: list[str] = []
        self.counter = _TestCounter()
        self._head: list[str] = []
        self._held = 0

    def feed(self, piece: str) -> None:
        body = piece[:-1] if piece.endswith("\n") else piece
        if self._held < _MATCH_HEAD:
            kept = body[:_MATCH_HEAD - self._held]
            self._head.append(kept)
            self._held += len(kept)
        if piece.endswith("\n"):
            self._end_line()

    def finish(self) -> None:
        """Judge a last line that had no newline."""
        if self._head:
            self._end_line()

    def _end_line(self) -> None:
        line = "".join(self._head)
        self._head, self._held = [], 0
        self.counter.feed(line)
        if self.pattern is not None and self.pattern.search(line):
            self.summary_lines.append(line.rstrip("\r"))


def _windows_argv(command):
    r"""Windows argv via CommandLineToArgvW - the C runtime's OWN command-line parser.

    This is the function every Windows program uses to read its own command line, so a command
    string is split here exactly as the program it names would split it. ctypes is stdlib, which
    matters: a hook runs on a bare interpreter with no venv and no third-party import available.

    `ctypes.wintypes` does not import on POSIX at all, so the import has to be function-local.
    """
    if not command.strip():
        # CommandLineToArgvW("") does NOT return an empty list - it returns the path of the
        # CURRENT executable, so an empty spec would silently become a gate on python itself.
        return []
    import ctypes                       # noqa: PLC0415 - Windows-only; wintypes cannot import on POSIX
    from ctypes import wintypes         # noqa: PLC0415 - same

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    count = ctypes.c_int(0)
    argv = shell32.CommandLineToArgvW(command, ctypes.byref(count))
    if not argv:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        kernel32.LocalFree(argv)


def split_command(spec: str) -> list[str]:
    r"""Split one quoted command string into argv, by the platform's own rules.

    POSIX: shlex. Windows: CommandLineToArgvW, so the string is split exactly as the program it
    names would split it.

    shlex's POSIX mode was the bug. It treats a backslash as an ESCAPE, so on Windows it
    destroyed every path in a command: `C:\Program Files\Py\python.exe` became `C:Program` +
    `FilesPypython.exe`, and the caller then ran a binary that does not exist. Approximating the
    rules with shlex-minus-escape-processing fixed the common shapes but still mis-read the C
    runtime's own `"a\"b"` quoting, so the real parser is called instead: it removes the class of
    problem rather than the instances of it.

    Kept identical in gate.py, diffbehave.py and hooks/harness_checks.py; ci_triage.py imports
    this one.
    """
    if os.name != "nt":
        return shlex.split(spec)
    return _windows_argv(spec)


def derived_name(argv: list[str]) -> str:
    """The label for a gate nobody named: the COMMAND ITSELF, truncated.

    Deliberately not argv[0] - see gate_spec for why that produced reports like "[PASS] env".
    Both routes into a gate (a single --gate/positional string and `-- <cmd ...>`) derive their
    name here, so the same command cannot be labeled two different ways depending on how it was
    written. The two routes differ only in SPLITTING: a quoted string goes through
    split_command (shlex on POSIX, CommandLineToArgvW on Windows), while
    tokens after `--` are taken verbatim (the shell already split them, and re-splitting a lone
    one tore a path with a space in half - see main).
    """
    return " ".join(argv)[:_NAME_WIDTH]


def gate_spec(spec: str):
    """Turn one --gate string into (display name, argv).

    `name=command` sets the name explicitly, but only when the head reads like an actual
    label: a single word, no leading '-', no '/'. A real invocation was `env -u VIRTUAL_ENV
    BMK_PYTHON_CMD=/path/.venv/bin/python make test` - that command carries a genuine
    assignment (`BMK_PYTHON_CMD=...`) of its own, and partitioning on that first '=' gives a
    head of "env -u VIRTUAL_ENV BMK_PYTHON_CMD": non-empty, no leading '-', no '/', so an
    earlier version of this guard accepted it as the label and ran "/path/.venv/bin/python
    make test" as the gate - the interpreter tried to open a file literally named "make" and
    died, reported as a genuine-looking FAIL for what was really a parsing mistake (exactly
    the misattribution this tool exists to prevent). A real label is one word ("unit",
    "lint"); a multi-word head is the START of a command, never a name, so any whitespace in
    the head disqualifies it and the whole spec is kept as the command.

    Otherwise the name is the COMMAND ITSELF, truncated - deliberately not argv[0], which is a
    wrapper (env/uv/timeout/sudo) far more often than it is the thing under test and produced
    reports like "[PASS] env". Skipping wrappers cleverly was tried and misfired (`env -u X uv
    run pytest` came out as "run --extra dev"), so this shows the command verbatim: longer,
    but it never lies.
    """
    name = ""
    if "=" in spec:
        head, _, tail = spec.partition("=")
        head = head.strip()
        # a label is a single word - never split `--flag=value`, a path, or a multi-word
        # command prefix that merely happens to contain its own '=' assignment further along
        if head and not head.startswith("-") and "/" not in head and not any(c.isspace() for c in head):
            name, spec = head, tail
    argv = split_command(spec)
    if not argv:
        raise ValueError(f"empty gate: {spec!r}")
    token = shell_syntax_token(argv)
    if token is not None:
        raise ValueError(
            f"gate {spec!r} holds shell syntax in {token!r}, but a gate runs without a shell, so "
            "the program would receive it literally (a `make push MSG=\"$(cat f)\"` gate once "
            "pushed a commit titled with the unexpanded text). Put the value in a file and pass "
            "it as --gate-env K=@file, or put the command in a script; for real shell expansion "
            "name the shell: --gate \"bash -c '...'\"; to pass the characters literally, give "
            "the gate after --")
    operator = shell_operator_token(argv, written=written_words(spec))
    if operator is not None:
        raise ValueError(
            f"gate {spec!r} holds the shell operator {operator!r}, but a gate runs without a "
            "shell, so the operator and everything after it would reach the first program as "
            "ARGUMENTS (`--gate \"true && false\"` passed; a chained cargo gate failed on its "
            "own option parsing; a script given `< /dev/null` waited on the real stdin for "
            "ever). Give one command per --gate, repeated in the order to run; for a real "
            "pipeline or redirection name the shell: --gate \"bash -c '...'\"")
    return (name[:_NAME_WIDTH] if name else derived_name(argv)), argv


_SHELL_SUBSTITUTIONS = ("$(", "`")
"""What a shell would have EXPANDED in a quoted gate string. A bare `$VAR` is left alone: it is
far commoner as literal text (a regex, a make variable) than as a forgotten expansion."""

_POSIX_SHELLS = frozenset({"sh", "bash", "dash", "zsh", "ksh", "mksh", "fish"})
_WINDOWS_SHELLS = frozenset({"pwsh", "powershell", "cmd"})
_SHELL_OPTIONS_WITH_A_VALUE = frozenset({"--rcfile", "--init-file"})


def _reads_command_text(options: list[str]) -> bool:
    """True when the words after a POSIX shell's name hold `-c` before any script file."""
    words = iter(options)
    for word in words:
        if word in ("--", "-") or word[:1] not in ("-", "+"):
            return False
        if word in _SHELL_OPTIONS_WITH_A_VALUE:
            next(words, None)
        elif not word.startswith("--"):
            if word[0] == "-" and "c" in word:
                return True
            if word[-1] in "oO":  # `-o pipefail`, `-euo pipefail`: the next word is its value
                next(words, None)
    return False


def _outside_a_shell(argv: list[str]) -> list[str]:
    """The words of ``argv`` that no shell reads: all of them, or those before a shell given text.

    `bash -c '...'` hands the shell text, so everything from the shell's name on is its own.
    `bash run.sh ...` runs a script FILE: the words after it are plain arguments, and a `<` among
    them redirects nothing. Windows shells take text without an option, so they own what follows.
    """
    for index, token in enumerate(argv):
        word = os.path.basename(token).lower().removesuffix(".exe")
        if word in _WINDOWS_SHELLS:
            return argv[:index]
        if word in _POSIX_SHELLS and _reads_command_text(argv[index + 1:]):
            return argv[:index]
    return argv


def shell_syntax_token(argv: list[str]) -> str | None:
    """The first argv token holding a command substitution no shell will expand, else None.

    A gate runs with NO shell, so `$(cat msgfile)` or a backticked command in it reaches the
    program as those characters. That passes silently whenever the program accepts any text,
    which is exactly the dangerous case: measured, `make push MSG="$(cat msgfile)"` given as a
    --gate went green and pushed a public commit whose subject was the literal `$(cat ...)`.

    Tokens after a shell given text (`bash -c '...'`, `env -u X sh -c '...'`) are that
    shell's own script and ARE expanded - by it - so they are not reported: that form is the
    documented way to ask for shell syntax in a gate. See :func:`_outside_a_shell`.

    Examples:
        >>> shell_syntax_token(["make", "push", "MSG=$(cat f)"])
        'MSG=$(cat f)'
        >>> shell_syntax_token(["bash", "-c", "echo $(date)"]) is None
        True
    """
    for token in _outside_a_shell(argv):
        if any(marker in token for marker in _SHELL_SUBSTITUTIONS):
            return token
    return None


_SHELL_OPERATORS = frozenset({"&&", "||", "|", ";", "&"})
"""Whole argv tokens that only a shell gives meaning to. Only WHOLE tokens: `a|b` inside a regex
argument and `x;y` inside a value are ordinary text."""

_REDIRECTION = re.compile(r"[0-9]*[<>]|&>")
"""How a word that redirects BEGINS (`<`, `>out`, `2>&1`, `&>log`). `pytest>=8` and `a->b` begin
with text, so they are arguments here."""


def written_words(spec: str) -> frozenset[str] | None:
    r"""Each word of ``spec`` exactly as WRITTEN, quotes and escapes included; None if unsplittable.

    Splitting erases the one fact the operator check needs: `\;` (what `find -exec` takes), `";"`
    and a bare `;` all become the argv token `;`, and only the bare one is a chain. So the words
    are read again with the same quoting rules as :func:`split_command`, each kept as the slice of
    ``spec`` it came from. A word equal to an operator therefore had no quote or escape around it.
    On Windows only `"` quotes and a backslash is not an escape, as for CommandLineToArgvW.

    Examples:
        >>> sorted(written_words('rm {} \\; "&&"'))
        ['"&&"', '\\;', 'rm', '{}']
    """
    lexer = shlex.shlex(spec, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    if os.name == "nt":
        lexer.quotes, lexer.escape = '"', ""
    words: set[str] = set()
    try:
        while True:
            start = lexer.instream.tell()
            if lexer.get_token() is None:
                return frozenset(words)
            words.add(spec[start:lexer.instream.tell()].strip())
    except ValueError:
        # Only reachable where these rules approximate the real splitter (a Windows `\"`): no
        # word can be vouched for, so every operator token counts as bare, as before.
        return None


def shell_operator_token(argv: list[str], *, written: frozenset[str] | None = None) -> str | None:
    r"""The first argv token that is a bare shell operator no shell will act on, else None.

    A redirection counts too. Tokens after a shell given text are that shell's script, as in
    :func:`shell_syntax_token`.
    ``written`` is :func:`written_words` of the string ``argv`` was split from: an operator token
    that is not among them was quoted or escaped there, so it is an argument, not a chain. None
    (argv given verbatim, or not re-readable) counts every operator token.

    Examples:
        >>> shell_operator_token(["cargo", "fmt", "--check", "&&", "cargo", "clippy"])
        '&&'
        >>> shell_operator_token(["grep", "-E", "a|b"]) is None
        True
        >>> shell_operator_token(["rm", "{}", ";"], written=frozenset({"\\;"})) is None
        True
    """
    for token in _outside_a_shell(argv):
        operator = token in _SHELL_OPERATORS or _REDIRECTION.match(token)
        if operator and (written is None or token in written):
            return token
    return None


class _WrittenOrder(argparse.Action):
    """Append (option, value) to ONE list shared by --gate and --name, in written order.

    argparse's own `action="append"` fills a separate list per option, which discards the order
    the two were interleaved in. Pairing those lists by index made `--gate A --gate B --name x`
    label gate A - a label on a gate the user never named, and the exact mislabeling this tool
    exists to prevent. The written order IS the pairing, so it has to survive parsing.
    """

    def __call__(self, parser, namespace, values, option_string=None):
        written = getattr(namespace, "written", None)
        if written is None:
            written = []
            setattr(namespace, "written", written)              # per-parse list; the default stays None
        written.append((self.dest, values))


def pair_names_with_gates(written, has_positional_gate: bool):
    """Turn the written (option, value) sequence into [(explicit name or None, gate spec)].

    A --name labels the ONE --gate written before it. Consequences, all deliberate:
      * fewer names than gates is normal - an unnamed gate keeps the name derived from its
        command, and nothing shifts;
      * a second --name for the same gate is 'more names than gates' - the only way to write
        it is to intend a pairing that does not exist;
      * a --name before any --gate has nothing to label. It is accepted in exactly one
        unambiguous case, returned as `leading`: a lone positional gate (`--name x -- true`),
        which cannot be preceded by anything because it is always written last;
      * an EMPTY (or blank) --name is refused outright. It cannot label anything, yet it still
        consumed its gate's one pairing slot, so `--gate g --name "" --name real` failed with
        "more --name than --gate" although one usable name was given - a message describing a
        mistake the user did not make.

    Returns (pairs, leading_names). Raises ValueError with a message describing THIS mistake -
    never a name/gate count, which would misdescribe a misplaced --name.
    """
    pairs: list[tuple[str | None, str]] = []
    leading: list[str] = []
    for option, value in written:
        if option == "gate":
            pairs.append((None, value))
            continue
        if not value.strip():
            raise ValueError("--name must not be empty: an empty label cannot name a gate, and "
                             "silently dropping it would consume that gate's pairing slot")
        if not pairs:
            leading.append(value)
        elif pairs[-1][0] is not None:
            raise ValueError(
                f"more --name than --gate: each --name labels the one --gate written before it, "
                f"and that gate already has the name {pairs[-1][0]!r}"
            )
        else:
            pairs[-1] = (value, pairs[-1][1])
    if leading and (pairs or not has_positional_gate):
        raise ValueError("--name must be written AFTER the --gate it labels")
    if len(leading) > 1:
        raise ValueError(f"more --name than --gate: {len(leading)} names for the one gate given")
    return pairs, leading


@dataclass
class GateResult:
    name: str
    argv: list[str]
    returncode: int
    summary_lines: list[str] = field(default_factory=list)
    test_count: int | None = None
    started: bool = True
    """False when the gate could not be spawned at all: the RUNNER failed, not the gate."""
    timed_out_after: float | None = None
    """The limit in seconds that ended the gate, None when it ended by itself."""

    @property
    def ok(self) -> bool:
        """Green only if it exited 0 AND, where it is a test run, actually ran a test.

        `test_count != 0` is True for None too, and that is the point: a gate that is not a test
        runner has no count to refuse and keeps being judged on its status alone.
        """
        return self.returncode == 0 and self.test_count != 0


@dataclass
class GateReport:
    results: list[GateResult]
    appended_to_earlier_run: bool = False
    start_line: int = 0
    """1-based line of this run's header in the log; 0 when it is not known."""
    changed_by_gate: list[str] = field(default_factory=list)
    """Work-tree paths the gates themselves left changed (see :func:`changed_by_gates`)."""

    @property
    def ok(self) -> bool:
        """True only when EVERY gate passed. A missing binary counts as failed, and so does a
        test gate that ran zero tests however it exited - see GateResult.ok."""
        return all(r.ok for r in self.results)


def resolve_argv0(argv: list[str], *, windows: bool = os.name == "nt", which=shutil.which) -> list[str]:
    """On Windows, argv[0] resolved through PATH and PATHEXT; elsewhere argv unchanged.

    CreateProcess appends only `.exe` and never consults PATHEXT, so a bare `npm`, `yarn` or
    `pnpm` - each a `.cmd` shim - cannot start without a shell and reads as a false red rc=127.
    A name that does not resolve is left as written, so the missing-binary 127 still happens.
    `windows` and `which` are parameters so both platforms' behaviour is testable on either.
    Used only as the retry in _start.
    """
    if not windows or not argv:
        return list(argv)
    found = which(argv[0])
    return [found, *argv[1:]] if found else list(argv)


@dataclass(frozen=True)
class GateSettings:
    """Where a gate runs and what it adds to the environment it inherits.

    `env` holds only the ADDED variables: a subprocess `env=` replaces the whole environment, and
    on Windows a lost SystemRoot kills the child with empty output, so the merge with os.environ
    happens at the spawn and nowhere else.
    """

    cwd: str | None = None
    env: tuple[tuple[str, str], ...] = ()

    def over(self, base: GateSettings) -> GateSettings:
        """These settings on top of `base`: a cwd replaces, env entries merge (these win)."""
        return GateSettings(self.cwd or base.cwd, (*base.env, *self.env))

    def child_env(self) -> dict[str, str] | None:
        return {**os.environ, **dict(self.env)} if self.env else None


def _start(argv: list[str], settings: GateSettings) -> subprocess.Popen[str]:
    """Start one gate with its stdout and stderr merged into one pipe; raise OSError if it cannot.

    The PATHEXT lookup is a RETRY after CreateProcess could not find the name, never the first
    attempt: CreateProcess searches the parent's own directory and the system directories BEFORE
    PATH, so resolving every name up front could pick a different `python` than it would.
    """
    try:
        return _spawn(argv, settings)
    except FileNotFoundError:
        resolved = resolve_argv0(argv)
        if resolved == list(argv):
            raise
        return _spawn(resolved, settings)


DEFAULT_LIMIT_S = 60 * 60
"""Seconds one gate may take unless --timeout says otherwise."""
_MAX_LIMIT_MINUTES = 7 * 24 * 60
"""A week: past it Windows cannot hold the wait, and 0 says "no limit" anyway."""
TIMED_OUT_RC = 124
"""The status `timeout(1)` reports for a command it ended."""
_DRAIN_S = 10
"""Seconds to collect a killed gate's last output before a process still holding it is left."""


def _stream(proc: subprocess.Popen[str], log, scan: _OutputScan, limit_s: float | None) -> int | None:
    """Copy a started gate's output into `log` and `scan` as it arrives; return its exit status,
    or None when `limit_s` ended it.

    Each piece is written and flushed the moment it arrives, so a running gate shows in the log;
    holding the output until the gate ended left the log at its header for the whole run, which
    reads as a hang, and cost about three times the output. An OSError raised here is the LOG
    failing, never the gate: it is kept apart from `_start` so the caller cannot report it as a
    gate that could not start.

    A thread does the reading, because a read of a pipe has no timeout of its own: a process the
    gate left behind can hold the pipe open after the gate itself is gone.
    """
    failed: list[BaseException] = []
    abandoned = threading.Event()

    def copy() -> None:
        try:
            for piece in iter(lambda: proc.stdout.readline(_READ_PIECE), ""):
                if abandoned.is_set():
                    return
                log.write(piece)
                log.flush()
                scan.feed(piece)
        except BaseException as exc:  # noqa: BLE001 - handed to the caller's thread below
            failed.append(exc)

    deadline = None if limit_s is None else time.monotonic() + limit_s
    reader = threading.Thread(target=copy, name="gate-output", daemon=True)
    reader.start()
    reader.join(limit_s)
    ended = not reader.is_alive()
    if ended:
        proc.stdout.close()  # after a failed copy the gate must not block on a full pipe
        try:
            proc.wait(None if deadline is None else max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            ended = False
    if not ended:
        end_tree(proc.pid)
        proc.kill()  # end_tree never reports a failure, and the wait below has no limit
        proc.wait()
        reader.join(_DRAIN_S)
        if reader.is_alive():
            abandoned.set()  # its stdout stays open: closing it would wait for this very read
        else:
            proc.stdout.close()
    if failed:
        raise failed[0]
    if not abandoned.is_set():
        scan.finish()
    return proc.returncode if ended else None


def _spawn(argv: list[str], settings: GateSettings) -> subprocess.Popen[str]:
    return subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", cwd=settings.cwd,
                            env=settings.child_env())


_READ_PIECE = 1 << 16
"""Longest piece of a gate's output read at once, so a line with no newline is still streamed."""
_MATCH_HEAD = 1 << 16
"""Characters of each output line kept for the summary regex and the test count."""


RUN_MARKER = "##### gate run"
NOT_A_REPO = "(not a git work tree)"


def _header_line(log_path: Path) -> int:
    """The line the next run header lands on, or 0 when the earlier log cannot be read.

    0 is the report's "at its own run header" form: a log the gate may append to but not read
    (mode 0200) must not turn into a failed run, as it was not one before the line was counted.
    """
    try:
        return count_newlines(log_path) + 2
    except OSError:
        return 0


def count_newlines(path: Path) -> int:
    """Newlines in `path`, read in pieces so a long pinned log is never held whole."""
    count = 0
    with path.open("rb") as f:
        while piece := f.read(_READ_PIECE):
            count += piece.count(b"\n")
    return count


def git_toplevel(directory: str) -> str:
    """The git work tree `directory` belongs to, or NOT_A_REPO. Never raises.

    Every GIT_ variable is dropped for the question: a push from a linked worktree exports
    GIT_DIR to its hooks, and git would then answer for that repository, not for `directory`.
    """
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("GIT_") or k == "GIT_CEILING_DIRECTORIES"}
    try:
        proc = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=directory, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return NOT_A_REPO
    top = proc.stdout.strip()
    return str(Path(top).resolve()) if proc.returncode == 0 and top else NOT_A_REPO


def _git_env() -> dict[str, str]:
    """os.environ without the GIT_ variables that would make git answer for another repository."""
    return {k: v for k, v in os.environ.items()
            if not k.startswith("GIT_") or k == "GIT_CEILING_DIRECTORIES"}


def worktree_state(top: str) -> dict[str, str] | None:
    """{path: status and content digest} for every changed or untracked path of the work tree
    at `top`; None when git cannot answer. Paths are as `git status --porcelain` prints them,
    relative to `top`. The digest is read from the file, so a path dirty before and rewritten by
    a gate (a formatter on a file you were editing) still reads as changed."""
    try:
        proc = subprocess.run(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                              cwd=top, env=_git_env(), capture_output=True, timeout=60,
                              check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    state: dict[str, str] = {}
    entries = iter(proc.stdout.decode("utf-8", "surrogateescape").split("\0"))
    for entry in entries:
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if status[0] in "RC":
            next(entries, None)                       # -z prints a rename's old path after it
        state[path] = f"{status}:{_digest(Path(top) / path)}"
    return state


def _digest(path: Path) -> str:
    import hashlib  # noqa: PLC0415 - slow to import, so loaded where it is used

    try:
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha1").hexdigest()
    except OSError:
        return "-"


def snapshot_worktrees(dirs) -> dict[str, dict[str, str]]:
    """{work tree top level: worktree_state} for every distinct work tree the gates run in."""
    states: dict[str, dict[str, str]] = {}
    for directory in dirs:
        top = git_toplevel(directory)
        if top == NOT_A_REPO or top in states:
            continue
        state = worktree_state(top)
        if state is not None:
            states[top] = state
    return states


def changed_by_gates(before: dict[str, dict[str, str]], after: dict[str, dict[str, str]],
                     *, ignore=()) -> list[str]:
    """Paths left changed by the run: dirty AFTER it, and not in the same state before it. PURE.

    Measured: bmk's `make test` rewrote two sources (ruff format, ruff --fix) and the gate said
    ALL GATES PASSED; the commit pushed without them and CI failed on ruff. A green run certifies
    the REWRITTEN tree, not the commit. A path the run made clean (a gate that commits) is not
    listed: nothing of it is left to commit. `ignore` holds absolute paths (the gate's own log).
    """
    skip = {str(Path(p).resolve()) for p in ignore}
    changed = []
    for top, now in after.items():
        then = before.get(top)
        if then is None:
            continue
        for path, state in now.items():
            full = str((Path(top) / path).resolve())
            if then.get(path) != state and full not in skip:
                changed.append(full if len(after) > 1 else path)
    return sorted(changed)


def run_gates(gates, log_path, summary: str = "", run_cwd: str | None = None,
              limit_s: float | None = DEFAULT_LIMIT_S) -> GateReport:
    """Run `gates` in order, appending all output to `log_path`; return the real statuses.

    `gates` is [(name, argv_list)] or [(name, argv_list, GateSettings)]. argv is a LIST, never a
    shell string, so no quoting or globbing surprises and no shell to swallow the status.
    `summary` is an optional regex; matching lines from that gate's own output are kept for a
    compact report. `run_cwd` is the directory the run header names (`--cwd`, else the process
    cwd): several sessions gating the same command at once leave logs that differ only there.
    Each gate may take `limit_s` seconds (None: no limit), then it is ended and red.
    """
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(summary) if summary else None
    results: list[GateResult] = []
    # A pinned --log keeps every earlier run, and a grep of it answers for all of them at once.
    appended = log_path.exists() and log_path.stat().st_size > 0
    # The header follows the blank line written before it, whether or not the earlier content
    # ended in a newline, so it sits two lines past the newlines already there.
    start_line = _header_line(log_path) if appended else 2

    with _open_log(log_path) as log:
        log.write(f"\n{RUN_MARKER} {datetime.now(timezone.utc).isoformat(timespec='seconds')} #####\n")
        where = str(Path(run_cwd or os.getcwd()).resolve())
        log.write(f"cwd: {where}\nrepo: {git_toplevel(where)}\n")
        for name, argv, *rest in gates:
            settings = rest[0] if rest else GateSettings()
            log.write(f"\n=== gate: {name} :: {' '.join(argv)} ===\n")
            if settings.cwd is not None:
                log.write(f"cwd: {Path(settings.cwd).resolve()}\n")
            log.flush()
            started, timed_out_after = True, None
            # Counted from the gate's OWN output as it streams, not from the log file: the log is
            # opened in append mode and may already hold earlier gates, so reading it back
            # would attribute a previous gate's tests to this one. Lines split on "\n" only:
            # splitlines() also breaks on a form feed or U+2028 inside one output line.
            scan = _OutputScan(pattern)
            try:
                proc = _start(argv, settings)
            except OSError as e:
                # A missing/unrunnable binary is a FAILED gate, not a crash of the runner:
                # the caller's follow-up must still be blocked. 127 is what a shell reports for
                # it, kept for the report line; the RUN exits 2, since the gate never ran.
                rc, started = 127, False
                message = f"could not run {argv!r}: {e}\n"
                log.write(message)
                scan.feed(message)
            else:
                rc = _stream(proc, log, scan, limit_s)
                if rc is None:
                    rc, timed_out_after = TIMED_OUT_RC, limit_s
                    log.write(f"\ngate: {_timed_out(limit_s)}\n")
            log.flush()
            results.append(GateResult(name=name, argv=list(argv), returncode=rc,
                                      summary_lines=scan.summary_lines,
                                      test_count=scan.counter.count(), started=started,
                                      timed_out_after=timed_out_after))

    return GateReport(results=results, appended_to_earlier_run=appended, start_line=start_line)


def _timed_out(limit_s: float) -> str:
    return f"timed out after {limit_s / 60:g} min"


def format_report(report: GateReport, log_path) -> str:
    out = []
    for r in report.results:
        mark = "PASS" if r.ok else "FAIL"
        # The count is printed for EVERY recognised test run, not only the zero one: a reader
        # who never sees the number cannot notice it halving between two runs either.
        counted = "" if r.test_count is None else f" [{r.test_count} tests]"
        unstarted = "" if r.started else ", could not start"
        late = "" if r.timed_out_after is None else f", {_timed_out(r.timed_out_after)}"
        out.append(f"  [{mark}] {r.name} (rc={r.returncode}{unstarted}{late}){counted}")
        if late:
            out.append("         ENDED: it was still running, or a process it left behind still held "
                       "its output. Read the log for where it stopped (a gate waiting on stdin "
                       "prints nothing); a gate that needs longer takes --timeout MINUTES.")
        if r.test_count == 0:
            out.append("         REFUSED: ran 0 tests. A filter matching nothing exits 0, so "
                       "this gate's status is not evidence that anything was checked.")
        out.extend(f"         {ln.strip()}" for ln in r.summary_lines[:3])
    out.append("")
    if report.changed_by_gate:
        shown = report.changed_by_gate[:_CHANGED_SHOWN]
        more = len(report.changed_by_gate) - len(shown)
        out.append(f"[CHANGED BY GATE] {', '.join(shown)}{f' and {more} more' if more else ''}"
                   " - the gates rewrote these: the verdict below is for the REWRITTEN tree, so "
                   "commit them before pushing")
    out.append("ALL GATES PASSED" if report.ok else "GATE RED - follow-up NOT run")
    out.append(f"log: {log_path}")
    if report.appended_to_earlier_run:
        # The marker text itself must stay out of this line: it is appended to the log too, so
        # quoting it made `grep -n <marker> LOG | tail -1` land here, below an empty-looking run.
        start = (f"at line {report.start_line} (tail -n +{report.start_line} <log>)"
                 if report.start_line else "at its own run header")
        out.append(f"  holds earlier runs too: this run starts {start}, "
                   "and its verdict is the line above, or the LAST closing line in the log - "
                   "never the first one a grep finds")
    return "\n".join(out)


#: How many changed paths the report names before "and N more": a formatter run over a whole tree
#: can touch hundreds, and the line is for noticing, not for listing.
_CHANGED_SHOWN = 20


def append_verdict(log_path, text: str) -> None:
    """Write the report stdout printed into the log too, after the gate output.

    A watcher polling the log for `ALL GATES PASSED` otherwise never matches: the log of a passed
    run ended at the gate's last output line and read exactly like a run still going. Stdout stays
    the authoritative copy, so a failed write here is a warning, never a changed verdict.
    """
    try:
        with _open_log(log_path) as log:
            log.write(f"\n{text}\n")
    except OSError as exc:
        print(f"gate: warning: could not append the verdict to {log_path}: {exc}", file=sys.stderr)


class _FollowUpLog:
    """The log while the follow-up runs. A write that fails warns once and never raises.

    By then the follow-up may already have pushed, so the log filling up must not turn its result
    into a failure of this runner; the caller's own streams still carry the whole output.
    """

    def __init__(self, path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._usable = True

    def write(self, text: str) -> None:
        with self._lock:
            if not self._usable or not text:
                return
            try:
                with _open_log(self._path) as log:
                    log.write(text)
            except OSError as exc:
                self._usable = False
                print(f"gate: warning: could not append the follow-up's output to {self._path}: "
                      f"{exc}", file=sys.stderr)


class _Relay(threading.Thread):
    """Copies one of the follow-up's streams to the caller's own stream and to the log, live.

    The caller gets the bytes unchanged; the log gets them decoded, with an undecodable byte
    replaced, so it stays readable as UTF-8 beside the gates' output.
    """

    def __init__(self, source, target, log: _FollowUpLog) -> None:
        super().__init__(daemon=True)
        self._source, self._target, self._log = source, target, log
        self._decoder = io.IncrementalNewlineDecoder(
            codecs.getincrementaldecoder("utf-8")(errors="replace"), translate=True)
        self.pieces = 0
        self.waiting = False
        """True while it waits for the follow-up to write, and not on a slow reader."""

    def run(self) -> None:
        while piece := self._next_piece():
            self.pieces += 1
            # The log first: whatever a reader has seen, the log already holds.
            self._log.write(self._decoder.decode(piece))
            self._show(piece)
        self._log.write(self._decoder.decode(b"", final=True))

    def _next_piece(self) -> bytes:
        self.waiting = True
        try:
            return self._source.read1(_READ_PIECE)
        finally:
            self.waiting = False

    def _show(self, piece: bytes) -> None:
        if self._target is None:
            return
        try:
            self._target.write(piece)
            self._target.flush()
        except (OSError, ValueError):
            # The caller stopped reading. The follow-up runs on and the log still gets the rest.
            self._target = None


#: How long an output pipe may stay silent after the follow-up itself has exited. Only a process it
#: left running still holds the pipe then, and waiting for that one would hang the runner.
_LEFTOVER_SECONDS = 1.0


def _finish_relays(relays: list[_Relay]) -> None:
    """Wait until the relays copied everything the follow-up wrote, but not on a leftover process."""
    for relay in relays:
        seen, since = relay.pieces, time.monotonic()
        while relay.is_alive():
            relay.join(0.05)
            if not relay.waiting or relay.pieces != seen:
                seen, since = relay.pieces, time.monotonic()
            elif time.monotonic() - since > _LEFTOVER_SECONDS:
                break


def run_follow_up(command: str, log_path, settings: GateSettings) -> int:
    """Run `command` through a shell, its output shown live AND appended to the log; its own code.

    On a terminal the follow-up keeps it (an editor, a password prompt and a progress bar need
    one), so the log then holds the command and its exit code and says where the output went.
    """
    log = _FollowUpLog(log_path)
    log.write(f"\n=== then: {command} ===\n")
    if sys.stdout.isatty() or sys.stderr.isatty():
        log.write("(its output went to the terminal)\n")
        returncode = subprocess.run(command, shell=True, check=False, cwd=settings.cwd,
                                    env=settings.child_env()).returncode
    else:
        returncode = _run_relayed(command, log, settings)
    log.write(f"\n=== then: rc={returncode} ===\n")
    return returncode


def _run_relayed(command: str, log: _FollowUpLog, settings: GateSettings) -> int:
    proc = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            cwd=settings.cwd, env=settings.child_env())
    relays = [_Relay(proc.stdout, getattr(sys.stdout, "buffer", None), log),
              _Relay(proc.stderr, getattr(sys.stderr, "buffer", None), log)]
    for relay in relays:
        relay.start()
    try:
        returncode = proc.wait()
    except BaseException:
        proc.kill()
        raise
    _finish_relays(relays)
    return returncode


def red_status(report: GateReport) -> int:
    """The exit code for a red report: the failing gate's OWN code where that is unambiguous.

    Collapsing every failure to 1 would re-create, one layer out, the masking this tool exists to
    prevent - a pipe masks with its last element's status, a runner with its own. It costs most on
    a gate whose codes are a TAXONOMY rather than pass/fail (one project's perf gate: 0 clean,
    2 a metric regressed, 1 no metrics measured), where a reported 1 reads as "the measurement
    crashed" instead of "it returned a verdict". Not hypothetical: a background task's completion
    notification carries THIS process's code, not the gate's, so the collapse is what a caller
    actually sees.

    Ambiguity falls back to 1, and one case must never propagate: a gate that EXITED 0 and is red
    anyway (it ran zero tests). Handing back its 0 would report success for the single failure
    mode an exit code cannot express, which is the reason that refusal exists.

    A gate that could not be STARTED makes the run 2 whatever else failed: the runner could not
    do its job, and its 127 is a shell convention, not the gate's verdict.

    Note the overlap with argparse's usage exit of 2: a usage error prints argparse's message and
    no report at all, so the two stay distinguishable in the output though the code is shared.
    """
    if any(not r.started for r in report.results):
        return 2
    codes = {r.returncode for r in report.results if not r.ok}
    if len(codes) == 1 and 0 not in codes:
        return codes.pop()
    return 1


def _usage_checked(parser: argparse.ArgumentParser, parse, value):
    """`parse(value)`, with a malformed value turned into a usage error (exit 2) instead of a
    traceback and exit 1 - which a background caller reading only the status takes for a gate
    that ran and failed. Covers an empty gate, an unclosed quote and a bad --summary regex."""
    try:
        return parse(value)
    except (ValueError, re.error) as exc:
        text = str(exc)
        parser.error(text if repr(value) in text else f"{text}: {value!r}")
        raise                                                   # unreachable: error() exits


_VALUED_OPTIONS = ("--gate", "--name", "--log", "--summary", "--then", "--cwd", "--env",
                   "--gate-cwd", "--gate-env", "--timeout")
"""Every option main() declares that takes a value - _name_follows_positional must skip it."""


def _name_follows_positional(raw: list[str]) -> bool:
    """Whether a --name (or an abbreviation argparse would accept) has the POSITIONAL gate as
    the nearest gate written before it. `<A> --gate B --name x` is unambiguous - x follows B
    directly - so only a --name with no --gate between it and the positional counts. Walks `raw`
    the way argparse did: an option taking a value skips the next token unless it carries
    `=value`, and everything after `--` is the positional's own argv."""
    valued = _VALUED_OPTIONS
    positional_is_nearest = False
    skip = False
    for token in raw:
        if skip:
            skip = False
            continue
        if token == "--":
            return False
        if token.startswith("--"):
            flag = token.split("=", 1)[0]
            # An exact name wins over the prefixes it is itself a prefix of, as in argparse:
            # `--gate` would otherwise also match `--gate-cwd` and read as ambiguous.
            matches = [flag] if flag in valued else [opt for opt in valued if opt.startswith(flag)]
            if positional_is_nearest and matches == ["--name"]:
                return True
            if matches == ["--gate"]:
                positional_is_nearest = False
            skip = "=" not in token and len(matches) == 1
            continue
        positional_is_nearest = True
    return False


def _one_quoted_command(rest: list[str]) -> bool:
    """A lone positional token holding whitespace: one quoted command string, not a split word."""
    return len(rest) == 1 and any(c.isspace() for c in rest[0].strip())


def _tolerate_unencodable_stdout() -> None:
    """`plain python3` on Windows leaves a piped stdout at cp1252, so a summary line holding a
    character outside it crashed the report - and with it the --then the gates had earned."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is None:
        return
    try:
        reconfigure(errors="replace")
    except (ValueError, OSError):
        pass


def _limit_seconds(parser: argparse.ArgumentParser, minutes: float) -> float | None:
    """--timeout as seconds, None for 0; a usage error for a number that is no usable limit."""
    if not 0 <= minutes <= _MAX_LIMIT_MINUTES:  # also false for nan
        parser.error(f"--timeout is a number of minutes from 0 (no limit) to {_MAX_LIMIT_MINUTES}, "
                     f"got {minutes:g}")
    return minutes * 60 or None


def _env_pair(parser: argparse.ArgumentParser, option: str, text: str) -> tuple[str, str]:
    key, sep, value = text.partition("=")
    if not sep or not key or any(c.isspace() for c in key):
        parser.error(f"{option} wants KEY=VALUE with a non-empty KEY, got {text!r}")
    return key, value


def _directory(parser: argparse.ArgumentParser, option: str, text: str) -> str:
    if not os.path.isdir(text):
        parser.error(f"{option} {text!r} is not an existing directory")
    return text


# Program words that start a further gate. An inner `--` also passes arguments on (`cargo test --
# --nocapture`, `tool.py -- input.txt`), so it counts as a second gate only when one of these
# follows it. `cargo` is here for `-- ruff check -- cargo test`; its own `--` is followed by a flag.
_NEXT_GATE_WORDS = frozenset({"bandit", "cargo", "lint-imports", "make", "mypy", "npm", "pyright",
                              "pytest", "python", "python3", "ruff", "uv", "uvx"})


def several_gates_after_dashdash(rest: list[str]) -> str | None:
    """The program word of a second gate chained after `--` by a further `--`, else None.

    Everything after the first `--` is ONE argv, so the next gate would reach the first program
    as arguments: measured, pytest collected 0 tests and the run read as refused, not as a mistake.
    """
    for token, following in zip(rest, rest[1:], strict=False):
        if token == "--" and following in _NEXT_GATE_WORDS:
            return following
    return None


def gate_settings(parser: argparse.ArgumentParser, written) -> list[GateSettings]:
    """One GateSettings per --gate, from the --gate-cwd / --gate-env written AFTER it.

    Written order pairs them, as with --name: a setting written before any --gate has nothing to
    apply to and is a usage error rather than a guess.
    """
    per_gate: list[GateSettings] = []
    for option, value in written:
        if option == "gate":
            per_gate.append(GateSettings())
            continue
        if option not in ("gate_cwd", "gate_env"):
            continue
        flag = "--" + option.replace("_", "-")
        if not per_gate:
            parser.error(f"{flag} must be written after the --gate it applies to: "
                         f'--gate "<cmd>" {flag} ...')
        last = per_gate[-1]
        if option == "gate_cwd":
            per_gate[-1] = GateSettings(_directory(parser, flag, value), last.env)
        else:
            key, raw = _env_pair(parser, flag, value)
            per_gate[-1] = GateSettings(last.cwd, (*last.env, (key, _env_value(parser, flag, raw))))
    return per_gate


def _env_value(parser: argparse.ArgumentParser, option: str, raw: str) -> str:
    """A --gate-env value: `@path` is read from that file, `@@...` is a literal leading '@'.

    The file form exists because a gate has no shell: `MSG="$(cat msgfile)"` in a gate string is
    never expanded, so a commit message had no shell-free way in. Trailing newlines are dropped,
    as `$(cat f)` drops them, so an editor's final newline does not end up in a commit subject.
    The path is relative to where gate.py runs, not to --gate-cwd. `@@` keeps a real value that
    starts with '@' (an npm scope such as `@scope/pkg`) writable.
    """
    if raw.startswith("@@"):
        return raw[1:]
    if not raw.startswith("@"):
        return raw
    path = raw[1:]
    try:
        return Path(path).read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, UnicodeDecodeError) as exc:
        parser.error(f"{option} cannot read the value file {path!r}: {exc}")
        raise                                                   # unreachable: error() exits


def main(argv=None) -> int:
    """The CLI. A crash exits 2 (the runner could not run), never a traceback exiting 1."""
    return run_guarded(_main, argv, command="gate", json_flags=())


def _main(argv=None) -> int:
    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    _tolerate_unencodable_stdout()
    raw = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(
        description="run gates, keep their real exit status",
        epilog="The report goes to stdout: one line per gate, each INDENTED by two spaces "
               "before '[PASS] <cmd> (rc=0)' or '[FAIL] <cmd> (rc=N)', so match it unanchored "
               "(grep -E '\\[(PASS|FAIL)\\]'), then the unindented closing line 'ALL GATES PASSED' "
               "or 'GATE RED - follow-up NOT run'. The same report is appended to --log after "
               "the gates' output. One command per --gate: a gate has no shell, so "
               "'&&', '||', '|' and ';' as bare words are refused. "
               "Per-gate options follow the --gate they apply to: gate.py --gate \"make push\" "
               "--gate-cwd DIR --gate-env MSG=@msgfile --then \"echo done\".")
    p.add_argument("--gate", action=_WrittenOrder, default=None,
                   help="a gate as one DOUBLE-quoted string (repeatable), split into argv by "
                        "the platform's rules (shlex on POSIX, CommandLineToArgvW on Windows, "
                        "which has no single-quoting at all) and run "
                        "without a shell. Optionally prefix it 'name=command' to label it, but "
                        "only when name is a SINGLE WORD (no space, no leading '-', no '/') - "
                        "anything else is left as part of the command untouched. For a label "
                        "with spaces, use --name instead")
    p.add_argument("--name", action=_WrittenOrder, default=None,
                   help="an explicit label for a --gate: write --name AFTER the --gate it labels "
                        "(--gate \"make test\" --name LABEL; repeatable; "
                        "overrides any 'name=' prefix on that gate and is the only way to give "
                        "a label with spaces). A lone positional gate may be labeled too. An "
                        "empty or blank label is a usage error, not a silently ignored one")
    p.add_argument("--log", default=None,
                   help="append all gate output here [default: a FRESH per-invocation file "
                        f"under {tempfile.gettempdir()}; the old fixed default was one shared "
                        "path, so two concurrent runs appended into a single file and a reader "
                        "could not tell whose output was whose]. A new log is readable by its "
                        "owner only. It holds the command lines and their output as they are, so "
                        "keep secrets off the command line")
    p.add_argument("--summary", default="", help="regex; matching output lines are shown per gate")
    p.add_argument("--then", default="", help="a shell command run ONLY if every gate passed. Its output is shown live and "
                        "appended to the log, followed by its exit code; on a terminal it keeps "
                        "the terminal and the log holds the command and the code only. A process "
                        "it leaves running must redirect its own output")
    p.add_argument("--timeout", type=float, default=DEFAULT_LIMIT_S / 60, metavar="MINUTES",
                   help="end a gate still running after this many minutes and report it as timed "
                        "out, rc=124 [default: %(default)g; 0: no limit]; for each gate, not for "
                        "--then")
    p.add_argument("--cwd", default=None,
                   help="run every gate (and --then) in this directory; gates have no shell, so "
                        "this is how to say `cd DIR && ...`")
    p.add_argument("--env", action="append", default=[], metavar="K=V",
                   help="add K=V to every gate's (and --then's) environment (repeatable); added "
                        "to the inherited environment, never a replacement for it")
    p.add_argument("--gate-cwd", action=_WrittenOrder, default=None, metavar="DIR",
                   help="the working directory of the --gate written BEFORE it (overrides --cwd)")
    p.add_argument("--gate-env", action=_WrittenOrder, default=None, metavar="K=V",
                   help="add K=V for the --gate written BEFORE it only (repeatable; wins over "
                        "--env). K=@FILE reads the value from FILE (trailing newlines dropped), "
                        "K=@@x is the literal '@x'")
    # NOT argparse.REMAINDER: it swallows every option that follows the first positional, so
    # `gate.py "pytest -q" --then "git push"` collapsed into ONE nonsense gate and failed
    # rc=127 naming the whole command line - a usage error wearing a broken-gate costume.
    # With nargs="*" argparse parses the options normally and strips the first `--`.
    p.add_argument("rest", nargs="*", help='<cmd> as one quoted string, or -- <cmd ...>')
    args = p.parse_args(raw)

    # `--` means the calling shell has ALREADY split the command, so what follows are real argv
    # tokens; argparse strips that first `--`, so the raw arguments are the only place it is
    # still visible. Deciding by COUNT instead re-split a lone token through shlex, and a path
    # with a space in it (`-- '/path/my gate.sh'`) came apart into '/path/my' + 'gate.sh', ran
    # '/path' and reported "[FAIL] /path (rc=127)" - a false red for a script that exits 0,
    # which flipped to PASS as soon as any second token followed. A verdict must never turn on
    # an argument the gate ignores.
    positional = None
    if args.rest:
        if "--" in raw or len(args.rest) > 1:
            if not args.rest[0].strip():
                # `-- ""` names no program. Running it would report a gate result (rc=127) for
                # what is a malformed invocation, and the quoted route already refuses the same.
                p.error(f"empty gate: {args.rest!r}")
            # Real argv already. The NAME still comes from the whole command, never argv[0]:
            # `-- env -u VIRTUAL_ENV make --version` reported "[FAIL] env (rc=2)", naming the
            # wrapper instead of the thing under test, while the single-string gate named it
            # correctly - both routes derive the name through derived_name for that reason.
            chained = several_gates_after_dashdash(args.rest)
            if chained is not None:
                p.error(f"a second gate ({chained}) follows a further `--`, so it would reach the "
                        f'first program as arguments: write each gate as its own --gate "name=cmd"')
            positional = (derived_name(args.rest), list(args.rest))
        else:
            # A lone positional written WITHOUT `--` is the whole gate as one quoted
            # string, so it goes through split_command and can carry a name= prefix, exactly
            # like --gate.
            positional = _usage_checked(p, gate_spec, args.rest[0])

    written = getattr(args, "written", None) or []
    has_gate_option = any(option == "gate" for option, _ in written)
    if has_gate_option and args.rest and "--" not in raw and not _one_quoted_command(args.rest):
        # `--gate make test` reaches here as `--gate make` plus a stray positional `test`, and
        # running the two as gates turns a missing quote into a green that never ran the suite.
        # A positional beside --gate is kept only when it is plainly one quoted command.
        p.error(f"stray argument(s) {args.rest!r} beside --gate: quote the WHOLE command, "
                f"--gate \"make test\", or write each gate as its own --gate (a command already "
                f"split into words goes after --)")
    if not has_gate_option and positional is None:
        p.error('no gate given: use --gate "<cmd>" or -- <cmd ...>')
    if positional is not None and any(option == "gate" for option, _ in written) \
            and _name_follows_positional(raw):
        # Written order pairs a --name with the --gate before it, but a reader of
        # `--gate A <B> --name x` means B. Neither reading is safe to guess.
        p.error("a --name written after the positional gate is ambiguous beside --gate: write "
                "that gate as --gate too, or put its --name before the positional")
    limit_s = _limit_seconds(p, args.timeout)
    if args.cwd is not None:
        _directory(p, "--cwd", args.cwd)
    shared = GateSettings(args.cwd, tuple(_env_pair(p, "--env", e) for e in args.env))
    per_gate = gate_settings(p, written)
    naming = [(option, value) for option, value in written if option in ("gate", "name")]
    try:
        pairs, leading = pair_names_with_gates(naming, positional is not None)
    except ValueError as exc:
        # A mispaired name is a USAGE error (exit 2), never a gate result: reporting it as a
        # red gate would be the misattribution this tool exists to prevent.
        p.error(str(exc))
        raise                                                   # unreachable: p.error exits
    _usage_checked(p, re.compile, args.summary)

    gates = []
    for (explicit, spec), own in zip(pairs, per_gate):
        derived, gate_argv = _usage_checked(p, gate_spec, spec)
        gates.append((explicit or derived, gate_argv, own.over(shared)))
    if positional is not None:
        name, gate_argv = positional
        gates.append((leading[0] if leading else name, gate_argv, shared))

    # Resolved HERE, not as an argparse default: an argparse default is evaluated once at
    # parser-construction time, which would hand every gate run in one process the same file
    # and reintroduce the sharing this fixes one scope further in.
    try:
        log_path = args.log or default_log_path()
        dirs = [args.cwd or os.getcwd(),
                *(settings.cwd for _, _, settings in gates if settings.cwd)]
        before = snapshot_worktrees(dirs)
        report = run_gates(gates, log_path, args.summary, run_cwd=args.cwd, limit_s=limit_s)
        report.changed_by_gate = changed_by_gates(before, snapshot_worktrees(dirs),
                                                  ignore=[log_path])
    except OSError as exc:
        # The LOG, not a gate: run_gates turns a gate that cannot start into a red result, so an
        # OSError reaching here is the runner unable to write where it was told to.
        print(f"gate: cannot write the log {args.log or '(temp dir)'}: {exc}", file=sys.stderr)
        return 2
    text = format_report(report, log_path)
    print(text)
    append_verdict(log_path, text)
    if not report.ok:
        return red_status(report)
    if args.then:
        # The follow-up runs through a SHELL, unlike the gates. That is deliberate: a
        # follow-up is routinely compound ("git add X && git commit"), and shlex-splitting
        # it handed git a literal "&&" as a pathspec so the commit silently never ran. The
        # tool's guarantee is that a GATE's status is never masked by a pipe - it was never
        # that the follow-up avoids a shell. By here every gate has already passed.
        print(f"\ngates green -> running: {args.then}")
        # The follow-up's output goes out below Python's text buffer, which is block-sized on a
        # pipe - unflushed, that output came FIRST.
        sys.stdout.flush()
        return run_follow_up(args.then, log_path, shared)
    return 0


if __name__ == "__main__":
    sys.exit(main())
