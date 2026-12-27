# /// script
# requires-python = ">=3.14"
# ///
"""Do two implementations BEHAVE the same on the same inputs? Run both, diff what they actually did.

The mistake this replaces: judging "does this behave differently" by LOOKING at the two versions -
an `ast.dump` comparison (identifier-sensitive, so a rename alone reads as a behaviour change), a
line count, a `grep -c`. None of those execute anything, so none of them can answer the question.
The only way to answer it is differential EXECUTION: run both sides on the same input and compare
what actually happened.

The second half of the tool is `--expect-differ`: a detector you hand-roll to verify your own work
must be run against a KNOWN NEGATIVE and required to say DIFFER. A comparison that reports AGREE for
every input it is ever given has proved nothing, and it looks exactly like a pass. So the tool can be
told how many cases MUST differ, and it fails when they do not.

Typical uses:
  * a retired implementation vs its replacement: feed both the same synthetic inputs and compare
    verdicts, across the real cases AND the ones that must NOT fire
  * before/after a refactor: same inputs, same outputs?
  * two CLIs that are supposed to be equivalent

Run (plain python3, NOT uv run: both sides inherit the launcher's environment, and under uv run a
side that imports pytest or the project fails the same way on both - which compares as AGREE):
  `python3 scripts/diffbehave.py --a "python3 old.py" --b "python3 new.py" --case-file cases.jsonl`
  `python3 scripts/diffbehave.py --a "python3 hook_old.py" --b "python3 hook_new.py" \\
      --case '{"x":1}' --expect-differ 1`

A case where EITHER side did not run (could not be started, or its launcher exited 126/127) is
ERROR, and so is one where both sides timed out - never AGREE and never DIFFER. Two identical
failures to start compare equal, which read as "behave the same" for a typo copied into both
commands; a typo in ONE command differs from any real output, which satisfied --expect-differ
without anything being compared. A script operand that does not exist (`python3 old.py` with no
old.py) is refused before anything runs, naming the side. One side timing out while the other
answers IS a difference: that side ran and hung. Only trailing whitespace (and trailing blank
lines) is ignored; leading whitespace and a form feed are behaviour.

Exit codes: 0 = expectation met, 1 = expectation not met (or nothing differed when it had to),
2 = usage/IO error - a command string that does not split, a missing script operand, a malformed
--case-file row, a case where a side did not run, or the tool itself failing. `--json` emits the
envelope `{ok, command, data, skipped}` on every exit, a usage error and a crash included; `ok` is
false exactly on exit 2 (with an `error` saying why), so an unmet expectation is ok with exit 1.
"""

# Run with plain python3, never `uv run`: the command this jig runs inherits the launcher's
# environment, and under uv run a child `python3` resolves to uv's throwaway build env, where
# pytest and the project's packages are missing - a false RED. toolbox-nudge reads this.
LAUNCH_WITH = "python3"

import json
import os
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass, field

from _cli_envelope import EnvelopeArgumentParser, emit, run_guarded


@dataclass(frozen=True)
class Run:
    """What one side actually did."""

    returncode: int
    stdout: str = ""
    stderr: str = ""
    launched: bool = True
    """False when the command never ran to completion: not found, not startable, or timed out."""
    timed_out: bool = False
    """True when it STARTED and was killed at --timeout: a hang is behaviour, a failed start is not."""


@dataclass(frozen=True)
class Case:
    """One input fed identically to both sides."""

    name: str
    stdin: str = ""
    args: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CaseResult:
    name: str
    verdict: str
    a: Run
    b: Run


def _norm(text: str) -> str:
    """Trailing whitespace is formatting, not behaviour - comparing it makes every run differ.

    Only TRAILING: a leading space or blank line is output a caller can see. Lines split on
    newline alone, since splitlines() would also read a form feed as a line break.
    """
    return "\n".join(line.rstrip() for line in (text or "").split("\n")).rstrip()


# What a shell, `env` or `bash script.sh` exits with when the command could not be run at all:
# 127 not found, 126 found but not executable. Neither is an answer the program gave.
_NOT_RUN_EXITS = frozenset({126, 127})


def did_not_run(run: Run) -> bool:
    """True when this side never got as far as behaving: it could not be started, or its launcher
    reported not-found / not-executable. A TIMEOUT is not this - the program ran and hung."""
    if not run.launched and not run.timed_out:
        return True
    return run.returncode in _NOT_RUN_EXITS


def verdict(a: Run, b: Run) -> str:
    """AGREE when exit code, stdout and stderr all match; DIFFER otherwise; ERROR when a side did
    not run, or neither side finished.

    stderr is compared on purpose: a guard's whole output is its refusal message, so two guards
    that both exit 2 with different reasons are NOT equivalent.

    ONE side failing to run is ERROR too, never DIFFER: a typo in one command differs from any
    real output, so it satisfied --expect-differ - the known-negative check - without anything
    having been compared.
    """
    if not a.launched and not b.launched:
        return "ERROR"
    if did_not_run(a) or did_not_run(b):
        return "ERROR"
    same = (a.returncode == b.returncode
            and _norm(a.stdout) == _norm(b.stdout)
            and _norm(a.stderr) == _norm(b.stderr))
    return "AGREE" if same else "DIFFER"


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


def _split_command(command: str) -> list[str]:
    r"""Split one quoted command string into argv, by the platform's own rules.

    POSIX: shlex. Windows: CommandLineToArgvW, so the string is split exactly as the program it
    names would split it.

    shlex's POSIX mode was the bug. It treats a backslash as an ESCAPE, so on Windows it
    destroyed every path in a command: `C:\Program Files\Py\python.exe` became `C:Program` +
    `FilesPypython.exe`, and the caller then ran a binary that does not exist. Approximating the
    rules with shlex-minus-escape-processing fixed the common shapes but still mis-read the C
    runtime's own `"a\"b"` quoting, so the real parser is called instead: it removes the class of
    problem rather than the instances of it.

    Kept identical in gate.py, diffbehave.py and hooks/harness_checks.py.
    """
    if os.name != "nt":
        return shlex.split(command)
    return _windows_argv(command)


def _decode_output(raw: bytes | None) -> str:
    """UTF-8 with replacement, and CRLF or a lone CR read as a newline - what text mode did.

    Explicit, not the locale codec: that fails differently per platform - stdout can come back
    None on Windows, and POSIX raises past a handler that only catches OSError.
    """
    text = (raw or b"").decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _run_one(command: str, case: Case, timeout: float) -> Run:
    """Execute one side. A command that cannot start is a RESULT, never an exception.

    stdin goes in as BYTES: a text-mode stdin writes each \\n as \\r\\n on Windows, so both
    sides would read input the case never held. Output is decoded by `_decode_output`.
    """
    argv = _split_command(command) + list(case.args)
    stdin = case.stdin.encode("utf-8", errors="replace")
    try:
        proc = subprocess.run(argv, input=stdin, capture_output=True, timeout=timeout,
                              check=False)
    except FileNotFoundError as exc:
        return Run(returncode=127, stderr=str(exc), launched=False)
    except subprocess.TimeoutExpired:
        return Run(returncode=124, stderr=f"timeout after {timeout}s", launched=False,
                   timed_out=True)
    except OSError as exc:
        return Run(returncode=126, stderr=str(exc), launched=False)
    return Run(returncode=proc.returncode, stdout=_decode_output(proc.stdout),
               stderr=_decode_output(proc.stderr))


def compare(command_a: str, command_b: str, cases: list[Case], timeout: float = 60.0) -> list[CaseResult]:
    """Run every case through both sides and judge each."""
    results = []
    for case in cases:
        a = _run_one(command_a, case, timeout)
        b = _run_one(command_b, case, timeout)
        results.append(CaseResult(name=case.name, verdict=verdict(a, b), a=a, b=b))
    return results


def summarize(results: list[CaseResult]) -> dict:
    """Counts plus the names that differed - the part a reader acts on."""
    differing = [r.name for r in results if r.verdict == "DIFFER"]
    erroring = [r.name for r in results if r.verdict == "ERROR"]
    return {
        "total": len(results),
        "agree": sum(1 for r in results if r.verdict == "AGREE"),
        "differ": len(differing),
        "any_differ": bool(differing),
        "differing": differing,
        "error": len(erroring),
        "erroring": erroring,
    }


def meets_expectation(summary: dict, expect_differ: int) -> bool:
    """False when fewer cases differed than required - the known-negative check."""
    return summary["differ"] >= expect_differ


class UsageError(ValueError):
    """Bad input the caller can fix - reported as exit 2, never a traceback."""


def _decode_case_file(raw: bytes) -> str:
    """UTF-16 (a PowerShell 5.1 `>` redirect) and UTF-8 with or without a BOM; anything else
    raises UnicodeDecodeError rather than being guessed at."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


_CASE_KEYS = frozenset({"name", "stdin", "args"})


def _row_case(obj: dict, name: str) -> Case:
    """A {name, stdin, args} row, validated: a string args became one argv item per CHARACTER,
    and a null stdin inherited the parent's stdin, which the first side then drained.

    Any other key is refused. A misspelt `args` ("arg") was dropped without a word, so the case
    ran with no args on both sides and read AGREE whatever the two did with them.
    """
    unknown = sorted(set(obj) - _CASE_KEYS)
    if unknown:
        raise UsageError(f"--case-file {name}: unknown key(s) {', '.join(map(repr, unknown))}; a "
                         f"case row takes only {', '.join(sorted(_CASE_KEYS))}")
    stdin = obj.get("stdin")
    stdin = "" if stdin is None else stdin
    if not isinstance(stdin, str):
        raise UsageError(f"--case-file {name}: stdin must be a string, got "
                         f"{type(stdin).__name__}")
    args = obj.get("args")
    args = [] if args is None else args
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise UsageError(f"--case-file {name}: args must be a list of strings, got {args!r}")
    return Case(name=str(obj.get("name") or name), stdin=stdin, args=args)


def _load_cases(args) -> list[Case]:
    """Build the case list. A missing/unreadable --case-file raises OSError and an undecodable one
    UnicodeDecodeError - the caller turns both into a typed exit-2 error rather than a traceback;
    a malformed row raises UsageError."""
    cases: list[Case] = []
    for i, payload in enumerate(args.case or []):
        cases.append(Case(name=f"case{i + 1}", stdin=payload))
    if args.case_file:
        with open(args.case_file, "rb") as fh:
            text = _decode_case_file(fh.read())
        # Newline only: a JSON row may carry U+2028 unescaped, where splitlines() would cut it.
        for i, line in enumerate(text.split("\n")):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                cases.append(Case(name=f"line{i + 1}", stdin=line))
                continue
            if isinstance(obj, dict) and ("stdin" in obj or "args" in obj):
                cases.append(_row_case(obj, f"line{i + 1}"))
            else:
                cases.append(Case(name=f"line{i + 1}", stdin=line))
    return cases


# A token with one of these suffixes, as the first operand, is the script the interpreter runs.
_SCRIPT_SUFFIXES = (".py", ".pyw", ".sh", ".bash", ".ps1", ".js", ".mjs", ".cjs", ".rb", ".pl")
# Options after which the next token is inline code or a module, so no script operand follows.
_CODE_OPTIONS = frozenset({"-c", "-m", "-e", "--eval", "-Command", "-EncodedCommand"})


def _script_operand(argv: list[str]) -> str | None:
    """The script file this command runs (`python3 old.py`, `uv run x.py`, `bash t.sh`), or None.

    It is the FIRST script-suffixed operand, because a later one is an argument to that script -
    possibly a file it is about to create. Inline code (`-c`, `-e`) or a module (`-m`) means there
    is no script file, and anything after it is data.
    """
    for token in argv[1:]:
        if token in _CODE_OPTIONS:
            return None
        if token.startswith("-"):
            continue
        if token.lower().endswith(_SCRIPT_SUFFIXES):
            return token
    return None


def _check_command(flag: str, command: str) -> None:
    """Split the command once up front, so a bad string is a usage error before anything runs.

    A script operand that does not exist is refused here too: `python3 old.py` with no old.py
    exits 2 from the interpreter itself, which no exit code can tell apart from the program's own
    answer - so a missing script would read as a behaviour difference.
    """

    import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used

    try:
        argv = _split_command(command)
    except (ValueError, OSError) as exc:  # shlex raises ValueError, CommandLineToArgvW WinError
        raise UsageError(f"{flag} {command!r} cannot be split: {exc}") from exc
    if not argv:
        raise UsageError(f"{flag} is empty")
    if shutil.which(argv[0]) is None:
        # An unrunnable interpreter is reported per case, as ERROR naming this side; its script
        # operand is meaningless until there is something to run it.
        return
    script = _script_operand(argv)
    if script is not None and not os.path.isfile(script):
        raise UsageError(f"{flag} runs {script!r}, which is not a file - a side that cannot run "
                         f"has no behaviour to compare")


def _print_human(results: list[CaseResult], summary: dict) -> None:
    for r in results:
        print(f"  {r.verdict:6}  {r.name}")
        if r.verdict in ("DIFFER", "ERROR"):
            print(f"           a: rc={r.a.returncode} out={_norm(r.a.stdout)[:70]!r} "
                  f"err={_norm(r.a.stderr)[:70]!r}")
            print(f"           b: rc={r.b.returncode} out={_norm(r.b.stdout)[:70]!r} "
                  f"err={_norm(r.b.stderr)[:70]!r}")
    tail = f", {summary['error']} error" if summary["error"] else ""
    print(f"\n  {summary['agree']}/{summary['total']} agree, {summary['differ']} differ{tail}")


def _parse(argv):
    ap = EnvelopeArgumentParser(description="Run two commands on the same inputs and diff what they did.",
                                envelope_command="diffbehave")
    ap.add_argument("--a", required=True,
                    help="the first command (DOUBLE-quoted, split by the platform's rules, "
                         "no shell used)")
    ap.add_argument("--b", required=True, help="the second command")
    ap.add_argument("--case", action="append", help="an input fed to stdin (repeatable)")
    ap.add_argument("--case-file", help="JSONL: one {name, stdin, args} per line, or raw lines")
    ap.add_argument("--expect-differ", type=int, default=0,
                    help="require at least N cases to DIFFER (the known-negative check)")
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--json", action="store_true", help="emit the machine-readable envelope")
    return ap.parse_args(argv)


def _prepare(args) -> list[Case]:
    """Validate both commands and load the cases; every failure here is a typed exit-2 error."""
    _check_command("--a", args.a)
    _check_command("--b", args.b)
    try:
        return _load_cases(args)
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(f"cannot read --case-file {args.case_file!r}: {exc}") from exc


def _which_did_not_run(result: CaseResult) -> str:
    """`case1: --a did not run (rc=127)`, naming every side that never got as far as behaving."""
    both_unfinished = not result.a.launched and not result.b.launched
    sides = [f"{flag} {'timed out' if run.timed_out else 'did not run'} (rc={run.returncode})"
             for flag, run in (("--a", result.a), ("--b", result.b))
             if did_not_run(run) or both_unfinished]
    return f"{result.name}: {', '.join(sides)}"


def _report_problems(args, summary: dict, results: list[CaseResult]) -> None:
    """Diagnostics always go to stderr, --json included, so stdout stays a parseable envelope."""
    if summary["error"]:
        detail = "; ".join(_which_did_not_run(r) for r in results if r.verdict == "ERROR")
        print(f"diffbehave: ERROR - {summary['error']} case(s) could not run on one or both "
              f"sides ({detail}): not found, not startable, exit 126/127, or both timed out. A "
              f"side that never ran has no behaviour, so this is no evidence the sides agree OR "
              f"differ.", file=sys.stderr)
    if args.expect_differ and not meets_expectation(summary, args.expect_differ):
        print(f"diffbehave: FAILED - required at least {args.expect_differ} case(s) to DIFFER, got "
              f"{summary['differ']}. A comparison that never says DIFFER has proved nothing.",
              file=sys.stderr)


def _main(argv) -> int:
    args = _parse(argv)
    try:
        cases = _prepare(args)
    except UsageError as exc:
        return _usage_failure(str(exc), args.json)
    if not cases:
        return _usage_failure("no cases - pass --case or --case-file", args.json)

    results = compare(args.a, args.b, cases, timeout=args.timeout)
    summary = summarize(results)
    _report_problems(args, summary, results)
    if summary["error"]:
        code = 2
    else:
        code = 0 if meets_expectation(summary, args.expect_differ) else 1

    if args.json:
        error = (f"{summary['error']} case(s) could not run on one or both sides"
                 if code == 2 else None)
        emit(code, "diffbehave", {"summary": summary, "results": [asdict(r) for r in results]},
             error=error)
    else:
        _print_human(results, summary)
    return code


def _usage_failure(message: str, as_json: bool) -> int:
    print(f"diffbehave: {message}", file=sys.stderr)
    if as_json:
        emit(2, "diffbehave", error=message)
    return 2


def _harden_stdout() -> None:
    """Escape what the console cannot encode rather than crash mid-report.

    A DIFFER row prints both sides' output; under a cp1252 console or pipe (Windows, launched by
    plain `python` or `uv run`) one U+2192 in it raised UnicodeEncodeError and exited 1, the
    expectation-not-met code. Called only when run as a script.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(errors="backslashreplace")
        except (OSError, ValueError):  # a stream that cannot be reconfigured keeps its setting
            pass


def main(argv=None) -> int:
    """Run the CLI. An unexpected failure exits 2, never 1 (expectation not met) or 0."""
    return run_guarded(_main, argv, command="diffbehave")


if __name__ == "__main__":
    _harden_stdout()
    sys.exit(main())
