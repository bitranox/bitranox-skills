#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell) nudge for checks that silently report the wrong answer.

A check you write to VERIFY your own work is itself unverified code, and it fails in
the direction that produces a false alarm or a false all-clear - never in a direction
you notice, because you are reading its output to find out what is true.

Five such invocations are mechanically detectable and have each burned a real session.
All are NUDGES (non-blocking `additionalContext`), not blocks: each has legitimate
uses, and the failure is a wrong ANSWER rather than a dangerous action, so the right
intervention is to tell the model what it is about to misread.

1. `find ... -newermt <relative time>`

   `bfs` (a drop-in `find` shipped as `find` on some systems) REJECTS a relative
   `-newermt` argument: "Invalid timestamp. Supported timestamp formats are ISO
   8601-like". GNU find accepts it. So a poll loop written as

       find "$DIR" -newermt '-3 minutes' | wc -l

   returns 0 on every tick under bfs - not because nothing changed, but because the
   command errored. A backstop built on it reports "NO ACTIVITY, investigate"
   forever, with equal confidence whether the thing it watches is healthy or dead.

2. `pyright` with no interpreter pinned, in a tree that has a virtualenv

   pyright resolves its environment from CONFIGURATION, not from the interpreter that
   launched it, so `.venv/bin/python -m pyright` does NOT analyse `.venv`. Every
   dependency installed only there reports `reportMissingImports`, plus a cascade of
   unknown-type errors. The output looks like a broken codebase and is a broken
   invocation. Fires only when a venv directory is actually present and no
   `--pythonpath` / `--venvpath` / `-p` / `--project` is given, and only for a statement that
   RUNS pyright (`_pyright_runs`): `uv run pyright` is pinned by PATH and stays silent.
   Corpus replay 2026-10-18 (157,117 commands): the earlier any-token reading fired 386 times;
   the statement reading fires 161, every one inside that 386. Of the 225 it no longer flags, 161
   were `uv run pyright` and the rest were greps, `ls`, echoes and package-name loops, except 4
   runs of a binary assigned to a variable and started as `$P`, which it now misses on purpose.
   Subagent briefs get the same rule from `subagent-brief-pyright-nudge`.

3. `grep -c PAT FILE || echo 0`

   grep -c PRINTS 0 and EXITS 1 when nothing matches, so the fallback runs as well and the
   captured value is "0\\n0". A numeric test on it errors and the check it guards is skipped.
   Corpus replay (103,932 shell commands): 29 firings, 23 outputs visibly doubled.

4. `git status --porcelain && echo CLEAN` - a state label chained on a command whose exit status
   does not encode that state

   git status / diff (without --quiet or --exit-code) / ls-files (without --error-unmatch) / log,
   `find` and `gh ... list` exit 0 whatever they found, so the label prints when it is false.
   Corpus replay: 323 such chains; 249 were reading hints ("(no output = clean)") and are left
   alone; of the 74 bare claims several printed CLEAN directly under ` M` lines. After excluding
   progress markers and `||` fallbacks the shipped matcher fires 67 times (0.06%); read one by
   one, all but one ("backup ok") are bare state claims.

5. `pyright --pythonversion X.Y` over a venv of another minor

   The flag changes only the version pyright ASSUMES; the third-party packages it reads are the
   ones installed in the venv, built for the venv's own Python. Measured 2026-12-03 in bmk:
   `--pythonversion 3.10` over a 3.14 venv reported 4 errors in httpx2's 3.14 build that a real
   3.10 install never has. The venv is the `--pythonpath` interpreter's, `uv run`'s project
   environment, the activated VIRTUAL_ENV, or the cwd's; its minor comes from pyvenv.cfg, and an
   unreadable one keeps the check silent.

Pure standard library: no jq, no shell. Reads the PreToolUse event JSON on stdin,
writes `hookSpecificOutput.additionalContext` on stdout, and ALWAYS exits 0 - a nudge
must never wedge a turn, and every error path is swallowed for the same reason.
"""

import json
import os
import re
import sys
from pathlib import Path

from lazy_load import lazy_re
from shell_text import (
    argv_for_match,
    basename_for_tool,
    iter_segments,
    mask_data_regions,
    statement_program,
    strip_heredoc_bodies,
)

# `grep ... -c ... || echo 0` inside ONE pipeline element: a `|` after grep hands the fallback a
# different command's status, so it is excluded by the character class.
_GREP_COUNT_FALLBACK = lazy_re(
    r"\bgrep\b[^;&\n|]*?\s(?:-[A-Za-z]*c[A-Za-z]*|--count)\b[^;&\n|]*(?P<op>\|\|)\s*echo\s+[\"']?0\b")

# A command whose exit status says it RAN, not what it found, chained to an echo.
_UNENCODED = lazy_re(
    r"(?P<prog>\bgit(?:\s+-C\s+\S+)?\s+(?:status|diff|ls-files|log)\b|\bfind\b"
    r"|\bgh\s+(?:run|pr|issue)\s+list\b)(?P<args>[^;&|\n]*?)"
    r"(?P<op>&&)\s*echo\s+(?P<label>[^;&|\n]*)")
_ENCODES = lazy_re(r"--exit-code|--quiet|(?<!\S)-q\b|--error-unmatch|--check\b")
_STATE_WORD = lazy_re(
    r"\b(?:CLEAN|EMPTY|NONE|NOTHING|NO[ _-]?CHANGES?|NO[ _-]?DIFF|UNCHANGED|DIRTY|UNTRACKED|"
    r"TRACKED|MISSING|ABSENT|PRESENT|EXISTS?|FOUND|NOT[ _-]?FOUND|IGNORED|SAME|IDENTICAL|"
    r"DIFFERS?|DIFFERENT|OK|PUSHED)\b", re.IGNORECASE)
# A label that tells the READER how to judge the output above it is not a claim. Measured: 249 of
# 323 chains were this, e.g. "(no output = clean)", "--- (empty above = clean) ---". A progress
# marker ("CLEAN-CHECK-DONE") says a step ran, which the status does vouch for.
_READING_HINT = lazy_re(
    r"above|if\b|=|means|expect|should|\?|---|===|empty|blank|\(|done|checked|\bcheck\b", re.I)

# A -newermt value bfs cannot parse. ISO-like stamps are fine; these are not.
_RELATIVE_TIME_RE = lazy_re(
    r"""^\s*(
        [-+]\s*\d+            |   # -3 minutes, +2 days
        \d+\s+\w+\s+ago       |   # 3 minutes ago
        yesterday | today | now | tomorrow
    )""",
    re.VERBOSE | re.IGNORECASE,
)

# Pinning the interpreter, in any of the accepted spellings.
_PYRIGHT_PIN_FLAGS = frozenset({"--pythonpath", "--venvpath", "-p", "--project"})

_VENV_DIRS = (".venv", "venv", ".virtualenv")

# Programs that run pyright themselves or start it as their first operand. `uv` is absent on
# purpose: `uv run pyright` is pinned (see `_pyright_runs`).
_PYRIGHT_RUNNERS = frozenset({"pyright", "uvx", "npx", "pipx"})
_PYTHON_NAME = lazy_re(r"^(?:python(?:\d+(?:\.\d+)?)?|py)$")
# `uv run` options that take a value as the next word; skipping them finds the program uv starts.
_UV_RUN_VALUE_FLAGS = frozenset({
    "--with", "--with-editable", "--with-requirements", "--python", "-p", "--project",
    "--directory", "--group", "--only-group", "--no-group", "--extra", "--env-file",
    "--package", "--index", "--default-index", "--exclude-newer", "--config-file",
})
# gate.py's optional `name=` label in front of a `--gate` command.
_GATE_LABEL = lazy_re(r"^[\w.-]+=(?=\S)")


def _tokens(command: str, tool_name: str = "Bash") -> list[list[str]]:
    """One argv per STATEMENT, split the way the tool's own shell would split it.

    Segmenting comes first because a flat token stream loses the boundaries that decide whose flag
    is whose: shlex never emits a newline token, keeps `sub&&pyright` as one word, and with
    `comments=True` cuts at a mid-word `#` (`docs#tag`) and drops the rest of the line. The shared
    quote-aware walk knows all three. Heredoc bodies are data, so they are dropped before it.

    Each statement's argv comes from `argv_for_match`, which splits by the TOOL's rules - the
    PowerShell arm keeps `C:\\...\\pyright.exe` intact - and removes a real, word-initial comment.
    """
    statements: list[list[str]] = []
    for _offset, segment in iter_segments(strip_heredoc_bodies(command or ""), tool_name):
        argv = argv_for_match(segment, tool_name)
        if argv:
            statements.append(argv)
    return statements


def _invocation_tokens(
    statements: list[list[str]], program: str, tool_name: str = "Bash"
) -> list[list[str]]:
    """The arguments after each invocation of `program`, one list per invocation.

    A flag belongs to the command it FOLLOWS, and only within its own statement. Scanning every
    token on the line instead attributes another command's flag to this one, in both directions:
    it invents a `find -newermt` nobody wrote, and it reads `mkdir -p`'s flag as pyright's pin so a
    genuinely unpinned run goes unnudged. The second is a MISS, which is the worse half.

    The program is matched by basename with `.exe` dropped, so `/usr/bin/find`,
    `C:\\Python312\\Scripts\\pyright.exe` and `python -m pyright` all count.
    """
    runs: list[list[str]] = []
    for argv in statements:
        for at, tok in enumerate(argv):
            if basename_for_tool(tok, tool_name).lower() == program:
                runs.append(argv[at + 1:])
                break
    return runs


def find_newermt_relative(statements: list[list[str]], tool_name: str = "Bash") -> str | None:
    """Return the offending -newermt value, or None."""
    for run in _invocation_tokens(statements, "find", tool_name):
        for i, tok in enumerate(run):
            if tok == "-newermt" and i + 1 < len(run):
                value = run[i + 1]
                if _RELATIVE_TIME_RE.match(value):
                    return value
    return None


def _is_python(token: str, tool_name: str) -> bool:
    """`python`, `python3`, `python3.12`, `py` and their `.exe` forms, by basename."""
    return bool(_PYTHON_NAME.match(basename_for_tool(token, tool_name).lower()))


def _after_python_m(argv: list[str], idx: int) -> list[str] | None:
    """pyright's arguments when `argv[idx]` is a python running `-m pyright`, else None."""
    at = idx + 1
    while at < len(argv) and argv[at].startswith("-") and argv[at] != "-m":
        at += 1                                   # interpreter flags: -I, -u, -B ...
    if at + 1 < len(argv) and argv[at] == "-m" and argv[at + 1].lower() == "pyright":
        return argv[at + 2:]
    return None


def _after_runner(argv: list[str], idx: int, tool_name: str) -> list[str] | None:
    """pyright's arguments when the runner at `argv[idx]` (`uvx`, `npx`, `pipx run`) starts it."""
    at = idx + 1
    if basename_for_tool(argv[idx], tool_name).lower() == "pipx":
        if at >= len(argv) or argv[at] != "run":
            return None
        at += 1
    while at < len(argv) and argv[at].startswith("-"):
        at += 1                                   # the runner's own options
    if at < len(argv) and basename_for_tool(argv[at], tool_name).lower() == "pyright":
        return argv[at + 1:]
    return None


def _behind_uv_run(argv: list[str], idx: int, tool_name: str) -> bool:
    """True when the program at `idx` is started by a `uv run` earlier in the statement.

    A launcher scan (`timeout 600 uv run pyright`) steps over `uv`, which is not a pyright runner,
    and lands on `pyright`; `uv run` still put the venv on PATH, so that run is pinned too.
    """
    return any(basename_for_tool(argv[at], tool_name).lower() == "uv" and argv[at + 1] == "run"
               for at in range(idx - 1))


def _gate_commands(statements: list[list[str]], tool_name: str) -> list[list[str]]:
    """The argv of each command handed to compuse-toolbox `gate.py` as `--gate "[name=]CMD"`.

    gate.py runs that string as a command of its own, so a pyright inside it is a real run that
    the statement walk cannot see: the whole string is one quoted token. A `name=` label in front
    is dropped. Other indirection - a binary path assigned to a variable and run later as `$P` -
    stays out of reach on purpose; following it would need data flow this nudge does not have.
    """
    nested: list[list[str]] = []
    for argv in statements:
        for at in range(len(argv) - 1):
            if argv[at] != "--gate":
                continue
            spec = _GATE_LABEL.sub("", argv[at + 1], count=1)
            nested.extend(_tokens(spec, tool_name))
    return nested


def _after_uv_run(argv: list[str], tool_name: str) -> tuple[list[str], str | None] | None:
    """`(pyright's arguments, uv's --project/--directory or None)` for a `uv run ... pyright`.

    `uv` is not one of the shared launchers `statement_program` steps over, so a statement whose
    program is `uv run` is read here: uv's own options are skipped (those taking a value with it),
    then the program must be `pyright` or `python -m pyright`.
    """
    idx = statement_program(argv, {"uv", "uv.exe"}, tool_name)
    if idx is None or idx + 1 >= len(argv) or argv[idx + 1] != "run":
        return None
    at, project = idx + 2, None
    while at < len(argv) and argv[at].startswith("-"):
        flag, eq, value = argv[at].partition("=")
        at += 1
        if not eq and flag in _UV_RUN_VALUE_FLAGS and at < len(argv):
            value = argv[at]
            at += 1
        if flag in ("--project", "--directory"):
            project = value
    if at >= len(argv):
        return None
    if basename_for_tool(argv[at], tool_name).lower() == "pyright":
        return argv[at + 1:], project
    if _is_python(argv[at], tool_name):
        found = _after_python_m(argv, at)
        return (found, project) if found is not None else None
    return None


def _pyright_invocations(
    statements: list[list[str]], tool_name: str = "Bash"
) -> list[tuple[list[str], bool, str | None]]:
    """`(pyright's arguments, started by uv run, uv's project dir)` for each run of pyright.

    pyright counts where the shell would run it: as the statement's program (launchers such as
    `timeout`, `env -u VIRTUAL_ENV` and leading assignments skipped), as `python -m pyright`,
    behind `uvx` / `npx` / `pipx run`, or behind `uv run`. A bare word anywhere in the argv does
    NOT count: reading every token as a possible program made `grep -n pyright file` and
    `cat notes/pyright.md` fire.
    """
    runs: list[tuple[list[str], bool, str | None]] = []
    for argv in [*statements, *_gate_commands(statements, tool_name)]:
        uv_run = _after_uv_run(argv, tool_name)
        if uv_run is not None:
            runs.append((uv_run[0], True, uv_run[1]))
            continue
        # statement_program matches basenames exactly, so hand it THIS statement's own spellings
        # of the programs that can start pyright: that keeps `PYRIGHT.EXE` and `python3.12` in
        # without listing every case and minor version.
        names = {basename_for_tool(t, tool_name) for t in argv}
        candidates = {n for n in names if n.lower() in _PYRIGHT_RUNNERS or _PYTHON_NAME.match(n.lower())}
        idx = statement_program(argv, candidates, tool_name) if candidates else None
        if idx is None:
            continue
        via_uv_run = _behind_uv_run(argv, idx, tool_name)
        if basename_for_tool(argv[idx], tool_name).lower() == "pyright":
            runs.append((argv[idx + 1:], via_uv_run, None))
            continue
        if _is_python(argv[idx], tool_name):
            found = _after_python_m(argv, idx)
        else:
            found = _after_runner(argv, idx, tool_name)
        if found is not None:
            runs.append((found, via_uv_run, None))
    return runs


def _pyright_runs(statements: list[list[str]], tool_name: str = "Bash") -> list[list[str]]:
    """pyright's arguments for each run that is NOT started by `uv run`, one list per run.

    `uv run pyright` is left out on purpose. It puts the project venv first on PATH, where pyright
    looks for `python`, so it IS pinned: measured 2026-10-18 in soundtouch-watchdog over the same
    235 files, bare `.venv/bin/pyright` 3904 errors, `uv run --no-sync pyright` 0, pinned 0.
    """
    return [args for args, via_uv_run, _dir in _pyright_invocations(statements, tool_name) if not via_uv_run]


def _flag_value(args: list[str], flag: str) -> str | None:
    """The value of `flag` in `args`, in either the `--flag V` or the `--flag=V` spelling."""
    for at, tok in enumerate(args):
        if tok == flag and at + 1 < len(args):
            return args[at + 1]
        if tok.startswith(flag + "="):
            return tok[len(flag) + 1:]
    return None


def _venv_minor(venv: Path) -> str | None:
    """`3.14` from a venv's pyvenv.cfg (`version_info` as uv writes it, `version` as venv does).

    Read from the file, never by running the interpreter: the hook runs before every Bash call and
    must stay cheap. A minor change rebuilds a venv (bmk and uv both do), so the minor recorded at
    creation is still the venv's minor; only the patch can drift.
    """
    try:
        text = (venv / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in ("version_info", "version"):
            match = re.match(r"\s*(\d+\.\d+)", value)
            if match:
                return match.group(1)
    return None


def _venv_of_interpreter(python: str, cwd: Path) -> Path:
    """The venv root a `--pythonpath` interpreter lives in: `<root>/bin/python`, `<root>/Scripts/...`."""
    path = Path(python)
    if not path.is_absolute():
        path = cwd / path
    return path.parent.parent


def _venv_pyright_reads(args: list[str], via_uv_run: bool, cwd: Path) -> Path | None:
    """The venv whose packages this pyright run analyses, or None when it cannot be told cheaply.

    `--pythonpath` names it; `uv run` uses the project environment (UV_PROJECT_ENVIRONMENT, else
    `.venv`); an unpinned run finds `python` on PATH, which an activated VIRTUAL_ENV puts first,
    else whatever venv the cwd holds. `--venvpath` needs the config's `venv` key and is left out.
    """
    python = _flag_value(args, "--pythonpath")
    if python is not None:
        return _venv_of_interpreter(python, cwd)
    if _flag_value(args, "--venvpath") is not None:
        return None
    if via_uv_run:
        project_env = os.environ.get("UV_PROJECT_ENVIRONMENT")
        if project_env:
            env_path = Path(project_env)
            return env_path if env_path.is_absolute() else cwd / env_path
        return cwd / ".venv"
    active = os.environ.get("VIRTUAL_ENV")
    if active:
        return Path(active)
    return next((cwd / d for d in _VENV_DIRS if (cwd / d).is_dir()), None)


def pythonversion_over_another_minor(
    statements: list[list[str]], cwd: Path, tool_name: str = "Bash"
) -> tuple[str, str] | None:
    """`(asked minor, venv minor)` for a `pyright --pythonversion X.Y` reading a venv of another minor.

    `--pythonversion` changes only the version pyright ASSUMES; the third-party packages it reads
    are the ones installed in the venv, built for the venv's own Python. Measured 2026-12-03 in
    bmk: `--pythonversion 3.10` over a 3.14 venv reported 4 errors in httpx2's 3.14 build
    (`typing.Self`) that a real 3.10 install never has, and a package whose 3.10 wheel differs is
    never checked that way. Silent when the venv's minor cannot be read.
    """
    for args, via_uv_run, uv_dir in _pyright_invocations(statements, tool_name):
        asked = _flag_value(args, "--pythonversion")
        if asked is None:
            continue
        venv = _venv_pyright_reads(args, via_uv_run, cwd if uv_dir is None else cwd / uv_dir)
        actual = _venv_minor(venv) if venv is not None else None
        if actual is not None and actual != asked:
            return asked, actual
    return None


def pyright_without_pinned_interpreter(
    statements: list[list[str]], cwd: Path, tool_name: str = "Bash"
) -> bool:
    """True when pyright runs unpinned in a tree that actually has a virtualenv."""
    runs = _pyright_runs(statements, tool_name)
    if not runs:
        return False
    # A pin flag counts only if it is PYRIGHT's. `-p` is also mkdir's, and reading `mkdir -p build
    # && pyright` as pinned silenced the nudge on an unpinned run.
    if any(t in _PYRIGHT_PIN_FLAGS or t.startswith(("--pythonpath=", "--venvpath="))
           for run in runs for t in run):
        return False
    return any((cwd / d).is_dir() for d in _VENV_DIRS if d)


def _executed_matches(pattern, command: str, tool_name: str, *anchors: str):
    """Matches of `pattern` whose program word and every named operator group are CODE.

    The pattern runs on the heredoc-stripped text, and each anchor position is checked against the
    masked view of the same text (equal length), where quoted strings, assignment values and echo
    operands are filler: `echo "git status && echo CLEAN"` documents the chain and runs none of it.
    """
    text = strip_heredoc_bodies(command or "")
    masked = mask_data_regions(text, tool_name=tool_name)
    for match in pattern.finditer(text):
        spots = [match.start()] + [match.start(a) for a in anchors]
        if all(masked[at:at + 2] == text[at:at + 2] for at in spots):
            yield match


def grep_count_fallback(command: str, tool_name: str = "Bash") -> bool:
    """True when a `grep -c ... || echo 0` appears outside a heredoc body.

    Quoted text is NOT excluded, unlike the state-label check. Replayed both ways over the corpus:
    every firing a quote-aware view dropped (5 of 29) was a real count inside a quoted command line
    another shell runs - `ssh host '... $(grep -c X f || echo 0) ...'`, `bash -lc '...'` - and the
    only firing the raw view added was a Python string quoting the shape. A nudge that misses the
    remote half of the defect is the worse error.
    """
    del tool_name  # the pattern is the same under either shell; kept for the replay's signature
    return _GREP_COUNT_FALLBACK.search(strip_heredoc_bodies(command or "")) is not None


def unencoded_state_label(command: str, tool_name: str = "Bash") -> str | None:
    """The `<cmd> && echo <STATE>` chain whose label the command's exit status cannot vouch for."""
    for match in _executed_matches(_UNENCODED, command, tool_name, "op"):
        if _ENCODES.search(match.group("args")):
            continue
        label = match.group("label")
        if _STATE_WORD.search(label) and not _READING_HINT.search(label):
            return match.group(0).strip()
    return None


def build_notice(command: str, cwd: Path, tool_name: str = "Bash") -> str | None:
    """The advisory text for one command, or None when nothing applies."""
    statements = _tokens(command, tool_name)
    if not statements:
        return None
    notes: list[str] = []

    if grep_count_fallback(command, tool_name):
        notes.append(
            "`grep -c PAT FILE || echo 0`: grep -c PRINTS 0 and EXITS 1 when nothing matches, so "
            "the fallback runs too and the captured value is '0\\n0' - a numeric test on it errors "
            "and the check is skipped. Write `n=$(grep -c PAT FILE || true); n=${n:-0}`."
        )

    chain = unencoded_state_label(command, tool_name)
    if chain is not None:
        notes.append(
            f"`{chain[:80]}`: that command exits 0 whatever it found (git status/diff/ls-files/log, "
            "find, gh ... list), so the label prints even when it is false - measured, CLEAN printed "
            "directly under ` M` lines. Test the property instead: `test -z \"$(git status "
            "--porcelain)\"`, `git diff --quiet`, `git ls-files --error-unmatch`, or read the output."
        )

    offending = find_newermt_relative(statements, tool_name)
    if offending is not None:
        notes.append(
            f"`find -newermt {offending!r}`: a relative timestamp is REJECTED by bfs (shipped as "
            "`find` on this and other systems) - the command errors and prints nothing, so a poll "
            "loop built on it reports 'no activity' whether or not anything changed. Compare "
            "mtimes yourself (`stat -c%Y`, or Python `Path.stat().st_mtime`) against a recorded "
            "baseline, or pass an ISO-8601 timestamp."
        )

    if pyright_without_pinned_interpreter(statements, cwd, tool_name):
        notes.append(
            "`pyright` with no interpreter pinned, in a tree that has a virtualenv: pyright takes "
            "its environment from CONFIG, not from the interpreter that launched it, so "
            "`python -m pyright` analyses the ambient interpreter. Every venv-only dependency then "
            "reports reportMissingImports and the output looks like a broken codebase. Add "
            "`--pythonpath <venv>/bin/python`, or set [tool.pyright] venvPath+venv."
        )

    mismatch = pythonversion_over_another_minor(statements, cwd, tool_name)
    if mismatch is not None:
        asked, actual = mismatch
        floor_venv = cwd / f".venv-{asked}"
        remedy = (
            f"`--pythonpath .venv-{asked}/bin/python` (that venv exists here)"
            if floor_venv.is_dir() else f"a venv built on {asked} via `--pythonpath`"
        )
        notes.append(
            f"`pyright --pythonversion {asked}` over a {actual} venv: the flag changes only the "
            f"version pyright assumes, while the third-party packages it reads are the {actual} "
            "builds installed in that venv - errors in site-packages that a real "
            f"{asked} install never has, and {asked}-only differences unchecked. Check the floor "
            f"against its own venv: `make test-all` (bmk), or {remedy}."
        )

    if not notes:
        return None
    body = "\n".join(f"- {n}" for n in notes)
    return (
        "A verification command here can report the wrong answer SILENTLY:\n"
        f"{body}\n"
        "Before trusting any hand-rolled check, run it against a known negative and require it to "
        "say 'different'."
    )


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    try:
        command = str(event.get("tool_input", {}).get("command", ""))
        cwd = Path(str(event.get("cwd") or "."))
        notice = build_notice(command, cwd, str(event.get("tool_name") or "Bash"))
        if notice:
            json.dump(
                {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": notice}},
                sys.stdout,
            )
    except Exception:  # noqa: BLE001 - a nudge must never wedge a turn
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
