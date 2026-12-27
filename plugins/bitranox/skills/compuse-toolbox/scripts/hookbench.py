# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Time what a Claude Code plugin's hooks cost per event, one plugin root against another.

For each scenario (a Bash call, an Edit, a prompt, a Stop, a session start) it starts every
hooks.json command whose matcher takes that event, all at once, through `bash -c`, the way Claude
Code starts them, and records the wall time until the last one returns. Several plugin roots
(`--arm NAME=ROOT`) are measured in turn, interleaved A, B, A, B, after one warm-up round that is
not counted (it writes the `.pyc` files every later round reads). It reports per arm the number of
processes, the median, every round, the exit codes, and whether two arms' ranges overlap at all.

Run (plain python3, NOT uv run: the hooks it starts inherit the launcher's PATH, and uv run puts
its own environment's python3 first there, so every hook would be timed on an interpreter Claude
Code never uses; the jig also drops that environment from the hooks' PATH, see Decisions):
  python3 scripts/hookbench.py --arm old=~/.claude/plugins/cache/<mkt>/<plugin>/1.2.0 --arm new=<checkout>/plugins/<plugin>
  python3 scripts/hookbench.py --arm new=<root> --scenario "PreToolUse Bash" --reps 9 --json
  python3 scripts/hookbench.py --arm new=<root> --per-script   # where a hook_dispatch.py reports per script

THE SANDBOX is the reason this is a jig rather than a loop in a scratch script. A hook run for a
measurement is a real hook: it reads and writes its state under the user's home, and it can start
a detached worker that outlives the call. So every run gets ONE throwaway directory, and every
variable a program may take its home from points into it - `HOME`, `USERPROFILE` (what Windows
Python reads, not `HOME`), `APPDATA`, `LOCALAPPDATA`, the `XDG_*` dirs and `CLAUDE_CONFIG_DIR` -
with the bitranox memory config switching tmp-prune off inside it. A hand-rolled script that set
only `HOME` let a Stop hook start `tmp_prune.py --apply` against a Windows host's REAL state dir.
Afterwards the sandbox is deleted, and the jig waits `--grace` seconds and looks again: a sandbox
that cannot be deleted, or that something re-creates, means a started process is still running,
and that is reported (exit 1), never swallowed.

Bash: on Windows the default is Git for Windows' bash, never a bare `bash`, which resolves to
System32's WSL launcher there and starts a Linux shell that cannot see the Windows interpreter.

Exit codes: 0 = measured, every hook exited 0, the sandbox is gone; 1 = measured, but a hook
exited non-zero or a started process outlived the run (both in `data`); 2 = could not measure (an
arm without hooks.json, too few reps, no bash, an unknown scenario, a scenario reaching an
mcp_tool handler).

`--json` prints `{ok, command, data, skipped}` on every exit, 2 included.

Decisions:
- Every home variable points into the sandbox, not only HOME: Windows Python takes its home from
  USERPROFILE, and a HOME-only sandbox let a Stop hook prune a host's real state dir. Pinned by
  test_every_home_variable_points_into_the_sandbox_and_leaking_variables_are_dropped.
- The launcher's virtual environment is removed from the hooks' PATH as well as VIRTUAL_ENV: under
  `uv run` its bin dir sits first on PATH, so `python3` in a hook command resolves to uv's copy.
  Pinned by test_the_launchers_venv_is_taken_off_the_hooks_path.
- Arms run interleaved after one uncounted warm-up round: all-A-then-all-B confounds the arm with
  whatever the machine did meanwhile, and the first round pays for the .pyc writes. Pinned by
  test_two_arms_run_interleaved_inside_one_sandbox_that_is_gone_afterwards.
- A sandbox that will not go, or comes back within --grace, is exit 1, never a clean number: a
  started process is still running. Pinned by test_a_sandbox_that_cannot_be_removed_is_reported_not_swallowed
  and test_a_detached_worker_still_writing_into_the_sandbox_is_reported.
- On Windows the default bash is Git for Windows', never a bare `bash` (System32's WSL launcher).
  Pinned by test_on_windows_the_bash_is_never_the_wsl_launcher.
- A scenario whose event reaches a non-command handler (an mcp_tool hook) is refused with exit 2,
  naming the handler: bash cannot start it, and timing only the command handlers beside it would
  report a cost the event does not have. Scenarios that do not reach it still run. Pinned by
  test_an_arm_whose_scenario_reaches_an_mcp_tool_handler_is_refused_not_measured_as_zero and
  test_an_mcp_tool_handler_no_picked_scenario_reaches_does_not_stop_the_run.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from _cli_envelope import EXIT_ERROR, EXIT_NO, EXIT_YES, EnvelopeArgumentParser, emit, guarded

__all__ = [
    "DROPPED_VARIABLES",
    "HOME_VARIABLES",
    "SCENARIOS",
    "Sandbox",
    "Scenario",
    "choose_bash",
    "default_bash",
    "main",
    "matcher_takes",
    "path_without_venv",
    "registered_commands",
    "separated",
    "unrunnable_handlers",
]

#: Every variable a program may take its home or config dir from; all of them point into the sandbox.
HOME_VARIABLES: tuple[str, ...] = (
    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME",
    "XDG_CACHE_HOME", "XDG_DATA_HOME", "CLAUDE_CONFIG_DIR",
)
#: Inherited variables that would change what a hook does or where it writes, so they are dropped.
DROPPED_VARIABLES: tuple[str, ...] = (
    "BITRANOX_DISPATCH_REPORT", "CLAUDE_CODE_TMPDIR", "VIRTUAL_ENV",
)
MIN_REPS = 3
_TOOL_EVENTS = frozenset({"PreToolUse", "PostToolUse"})
# Claude Code reads a matcher of only these characters as an exact list, anything else as a regex.
_PLAIN_MATCHER = re.compile(r"[A-Za-z0-9_|, -]*")
_GIT_BASH = (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe")
_SESSION = "hookbench-0000-0000-0000-000000000000"


@dataclass(frozen=True)
class Scenario:
    """One event as Claude Code would deliver it: the match value and the payload beyond the base."""

    name: str
    event: str
    value: str | None
    extra: Callable[[Path], dict[str, Any]]


def _edit_input(work: Path) -> dict[str, Any]:
    return {"file_path": str(work / "doc.md"), "old_string": "text", "new_string": "more text"}


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("PreToolUse Bash", "PreToolUse", "Bash",
             lambda w: {"tool_input": {"command": "ls -la", "description": "List files"}}),
    Scenario("PreToolUse Edit", "PreToolUse", "Edit", lambda w: {"tool_input": _edit_input(w)}),
    Scenario("PostToolUse Bash", "PostToolUse", "Bash",
             lambda w: {"tool_input": {"command": "ls -la"},
                        "tool_response": {"stdout": "a\n", "stderr": "", "interrupted": False}}),
    Scenario("PostToolUse Edit", "PostToolUse", "Edit",
             lambda w: {"tool_input": _edit_input(w),
                        "tool_response": {"filePath": str(w / "doc.md"), "success": True}}),
    Scenario("UserPromptSubmit", "UserPromptSubmit", None,
             lambda w: {"prompt": "list the files in this directory"}),
    Scenario("Stop", "Stop", None,
             lambda w: {"stop_hook_active": False, "last_assistant_message": "Listed them."}),
    Scenario("SessionStart", "SessionStart", "startup", lambda w: {"source": "startup"}),
)


def matcher_takes(matcher: str, value: str | None) -> bool:
    """Whether a hooks.json matcher takes this match value, by Claude Code's exact-or-regex rule."""
    if not matcher or matcher == "*" or value is None:
        return True
    if _PLAIN_MATCHER.fullmatch(matcher):
        return value in {part.strip() for part in re.split(r"[|,]", matcher)}
    return re.search(matcher, value) is not None


def registered_commands(root: Path, event: str, value: str | None) -> list[str]:
    """The command of every handler registered for `event` whose matcher takes `value`, in file order."""
    groups = json.loads((root / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    return [handler["command"] for group in groups.get(event, [])
            if matcher_takes(str(group.get("matcher") or ""), value)
            for handler in group.get("hooks", []) if handler.get("type", "command") == "command"]


def unrunnable_handlers(root: Path, event: str, value: str | None) -> list[str]:
    """`<type> <server>/<tool>` for each non-command handler `event` would run for `value`.

    Claude Code runs an mcp_tool handler inside its own MCP client against a connected server;
    bash -c cannot start one, so a scenario reaching it would time zero handlers and read fast.
    """
    groups = json.loads((root / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    return [f"{handler.get('type')} {handler.get('server', '?')}/{handler.get('tool', '?')}"
            for group in groups.get(event, []) if matcher_takes(str(group.get("matcher") or ""), value)
            for handler in group.get("hooks", []) if handler.get("type", "command") != "command"]


def _refuse_unrunnable(arms: Mapping[str, Path], scenarios: Sequence[Scenario]) -> None:
    for scenario in scenarios:
        for name, root in arms.items():
            if found := unrunnable_handlers(root, scenario.event, scenario.value):
                raise ValueError(f"arm {name!r}: scenario {scenario.name!r} reaches {', '.join(found)}, "
                                 "which hookbench cannot start (Claude Code runs it in its MCP "
                                 "client); leave the scenario out with --scenario")


def separated(rounds: Mapping[str, Sequence[float]]) -> bool | None:
    """For exactly two arms: True when their ranges do not overlap. None for any other count."""
    if len(rounds) != 2:
        return None
    a, b = (sorted(v) for v in rounds.values())
    return a[-1] < b[0] or b[-1] < a[0]


def choose_bash(platform: str, on_path: str | None, exists: Callable[[str], bool]) -> str | None:
    """The bash to start hooks with: Git for Windows' on Windows, never System32's WSL launcher.

    Examples:
        >>> choose_bash("linux", "/usr/bin/bash", lambda p: True)
        '/usr/bin/bash'
        >>> choose_bash("win32", r"C:\\Windows\\System32\\bash.exe", lambda p: "System32" in p) is None
        True
    """
    if platform != "win32":
        return on_path
    candidates = [*_GIT_BASH, *([on_path] if on_path and "system32" not in on_path.lower() else [])]
    return next((c for c in candidates if exists(c)), None)


def default_bash() -> str | None:
    """`choose_bash` for this machine."""
    return choose_bash(sys.platform, shutil.which("bash"), lambda p: Path(p).is_file())


def path_without_venv(path: str, venv: str, sep: str = os.pathsep) -> str:
    """`path` without the entries that are `venv`'s own bin or Scripts dir. PURE.

    >>> path_without_venv("/v/bin:/usr/bin", "/v", ":")
    '/usr/bin'
    >>> path_without_venv("/usr/bin", "/v", ":")
    '/usr/bin'
    """
    own = {os.path.normcase(os.path.normpath(os.path.join(venv, d))) for d in ("bin", "Scripts")}
    keep = [e for e in path.split(sep) if os.path.normcase(os.path.normpath(e)) not in own]
    return sep.join(keep)


def _rglob_no_junction(root: Path, pattern: str) -> Iterator[Path]:
    """What `root.rglob(pattern)` yields - every file AND directory below `root` whose NAME matches
    `pattern`, unordered - without descending into a Windows junction. rglob and os.walk both
    enter a junction (os.path.islink is False for one), so a junction pointing at an ancestor
    repeats the tree without end; a symlinked directory is listed and not entered, as rglob does.
    fnmatch.fnmatch applies the platform's case rule, as rglob does."""
    for dirpath, dirnames, filenames in os.walk(root):
        yield from (Path(dirpath, n) for n in (*dirnames, *filenames)
                    if fnmatch.fnmatch(n, pattern))
        dirnames[:] = [d for d in dirnames if not os.path.isjunction(os.path.join(dirpath, d))]


@dataclass(frozen=True)
class Sandbox:
    """One throwaway home for a whole run; see the module docstring for why it exists."""

    path: Path

    @property
    def work(self) -> Path:
        return self.path / "work"

    @property
    def transcript(self) -> Path:
        return self.path / "transcript.jsonl"

    @classmethod
    def create(cls, path: Path | None = None) -> Sandbox:
        import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

        root = Path(tempfile.mkdtemp(prefix="hookbench-")) if path is None else path
        box = cls(root.resolve())
        for sub in (".claude", "work", "AppData/Roaming", "AppData/Local", ".config", ".local/state",
                    ".cache", ".local/share"):
            (box.path / sub).mkdir(parents=True, exist_ok=True)
        # tmp-prune would judge every scratch dir of an empty session registry dead.
        (box.path / ".claude" / ".bitranox-memory.json").write_text('{"tmp_prune": "off"}\n',
                                                                    encoding="utf-8")
        (box.work / "doc.md").write_text("# t\n\ntext\n", encoding="utf-8")
        lines = [{"type": "user", "message": {"role": "user", "content": "list the files"}},
                 {"type": "assistant",
                  "message": {"role": "assistant", "content": [{"type": "text", "text": "Listed them."}]}}]
        box.transcript.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        return box

    def env_for(self, root: Path, base: Mapping[str, str]) -> dict[str, str]:
        """The environment one hook command runs with: `base`, homed in the sandbox, for `root`."""
        p = self.path
        env = {k: v for k, v in base.items() if k not in DROPPED_VARIABLES}
        if "PATH" in base and base.get("VIRTUAL_ENV"):
            env["PATH"] = path_without_venv(base["PATH"], base["VIRTUAL_ENV"])
        env.update({
            "HOME": str(p), "USERPROFILE": str(p), "APPDATA": str(p / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(p / "AppData" / "Local"), "XDG_CONFIG_HOME": str(p / ".config"),
            "XDG_STATE_HOME": str(p / ".local" / "state"), "XDG_CACHE_HOME": str(p / ".cache"),
            "XDG_DATA_HOME": str(p / ".local" / "share"), "CLAUDE_CONFIG_DIR": str(p / ".claude"),
            "CLAUDE_PLUGIN_ROOT": root.as_posix(), "CLAUDE_PROJECT_DIR": str(self.work),
        })
        return env

    def payload(self, scenario: Scenario) -> bytes:
        base: dict[str, Any] = {"session_id": _SESSION, "transcript_path": str(self.transcript),
                                "cwd": str(self.work), "permission_mode": "default",
                                "hook_event_name": scenario.event}
        if scenario.event in _TOOL_EVENTS:
            base.update({"tool_name": scenario.value, "tool_use_id": "toolu_hookbench"})
        return json.dumps({**base, **scenario.extra(self.work)}).encode()

    def remove(self, *, rmtree: Callable[[Path], None] = shutil.rmtree, grace: float = 3.0) -> str | None:
        """Delete the sandbox; a description of what still holds or re-creates it, else None."""
        try:
            rmtree(self.path)
        except OSError as exc:
            return "the sandbox %s could not be deleted (%s): a started process still holds it" % (
                self.path, exc)
        if grace > 0:
            time.sleep(grace)
        if self.path.exists():
            found = sorted(str(q.relative_to(self.path))
                           for q in _rglob_no_junction(self.path, "*"))[:10]
            return ("something re-created the sandbox %s after it was deleted - a started process "
                    "is still running: %s" % (self.path, ", ".join(found) or "(empty dir)"))
        return None


def _run_round(bash: str, commands: Sequence[str], env: Mapping[str, str], stdin: bytes, cwd: Path,
               timeout: float) -> tuple[float, list[int]]:
    """Start every command at once, as Claude Code does; seconds until the last returned, exit codes."""

    import concurrent.futures as cf  # noqa: PLC0415 - slow to import, so loaded where it is used

    def one(command: str) -> int:
        return subprocess.run([bash, "-c", command], input=stdin, capture_output=True, env=dict(env),
                              cwd=cwd, check=False, timeout=timeout).returncode
    start = time.perf_counter()
    with cf.ThreadPoolExecutor(max_workers=max(1, len(commands))) as pool:
        codes = list(pool.map(one, commands))
    return time.perf_counter() - start, codes


def _per_script(bash: str, commands: Sequence[str], env: Mapping[str, str], stdin: bytes, cwd: Path,
                timeout: float) -> list[dict[str, Any]]:
    """What each hook_dispatch.py command reports per script under BITRANOX_DISPATCH_REPORT=1."""
    rows: list[dict[str, Any]] = []
    for command in commands:
        if "hook_dispatch.py" not in command:
            continue
        proc = subprocess.run([bash, "-c", command], input=stdin, capture_output=True, cwd=cwd,
                              env={**env, "BITRANOX_DISPATCH_REPORT": "1"}, check=False, timeout=timeout)
        try:
            report = json.loads(proc.stdout)
        except ValueError:
            rows.append({"script": "(unparsable dispatcher report)", "ms": None, "rc": proc.returncode})
            continue
        rows += [{"script": r.get("script"), "ms": r.get("ms"), "rc": r.get("rc")} for r in report]
    return sorted(rows, key=lambda r: -(r["ms"] or 0))


def _measure(scenario: Scenario, arms: Mapping[str, Path], box: Sandbox, *, bash: str, reps: int,
             timeout: float, per_script: bool) -> dict[str, Any]:
    import statistics  # noqa: PLC0415 - slow to import, so loaded where it is used

    stdin = box.payload(scenario)
    commands = {name: registered_commands(root, scenario.event, scenario.value) for name, root in arms.items()}
    envs = {name: box.env_for(root, os.environ) for name, root in arms.items()}
    rounds: dict[str, list[float]] = {name: [] for name in arms}
    codes: dict[str, set[int]] = {name: set() for name in arms}
    for rep in range(reps + 1):  # round 0 is the uncounted warm-up
        for name in arms:
            if not commands[name]:
                continue
            took, rcs = _run_round(bash, commands[name], envs[name], stdin, box.work, timeout)
            codes[name].update(rcs)
            if rep:
                rounds[name].append(took * 1000)
    measured = {n: v for n, v in rounds.items() if v}
    row: dict[str, Any] = {
        "scenario": scenario.name, "event": scenario.event,
        "processes": {n: len(c) for n, c in commands.items()},
        "median_ms": {n: round(statistics.median(v)) for n, v in measured.items()},
        "all_ms": {n: sorted(round(x) for x in v) for n, v in measured.items()},
        "rcs": {n: sorted(c) for n, c in codes.items() if commands[n]},
        "separated": separated(measured),
    }
    if per_script:
        row["per_script"] = {n: _per_script(bash, commands[n], envs[n], stdin, box.work, timeout)
                             for n in arms}
    return row


def _parse_arms(specs: Sequence[str]) -> dict[str, Path]:
    arms: dict[str, Path] = {}
    for spec in specs:
        name, sep, raw = spec.partition("=")
        if not sep or not name or not raw:
            raise ValueError("--arm takes NAME=ROOT, got %r" % spec)
        if name in arms:
            raise ValueError("arm name %r given twice" % name)
        root = Path(raw).expanduser().resolve()
        if not (root / "hooks" / "hooks.json").is_file():
            raise ValueError("arm %r: %s has no hooks/hooks.json - pass a plugin root" % (name, root))
        arms[name] = root
    return arms


def _pick(names: Sequence[str]) -> list[Scenario]:
    if not names:
        return list(SCENARIOS)
    known = {s.name: s for s in SCENARIOS}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError("unknown scenario %s; known: %s" % (
            ", ".join(map(repr, unknown)), ", ".join(known)))
    return [known[n] for n in names]


def _human(data: Mapping[str, Any]) -> str:
    lines = ["%-18s %-8s %5s %8s  %s" % ("scenario", "arm", "procs", "median", "rounds ms / rcs")]
    for row in data["scenarios"]:
        for name in row["processes"]:
            if name not in row["median_ms"]:
                lines.append("%-18s %-8s %5d %8s  (no hook registered)" % (row["scenario"], name, 0, "-"))
                continue
            lines.append("%-18s %-8s %5d %8d  %s  rc %s" % (
                row["scenario"], name, row["processes"][name], row["median_ms"][name],
                row["all_ms"][name], row["rcs"][name]))
        if row["separated"] is not None:
            lines.append("%-18s ranges %s" % ("", "do not overlap" if row["separated"] else "overlap"))
        for name, rows in row.get("per_script", {}).items():
            for r in rows[:8]:
                lines.append("%-18s %-8s   %s %s ms rc %s" % ("", name, r["script"], r["ms"], r["rc"]))
    if data["leftover"]:
        lines.append("LEFTOVER: %s" % data["leftover"])
    return "\n".join(lines)


@guarded("hookbench")
def main(argv: Sequence[str] | None = None) -> int:
    parser = EnvelopeArgumentParser(prog="hookbench", description=__doc__.split("\n\n")[0])
    parser.add_argument("--arm", action="append", default=[], metavar="NAME=ROOT", required=True,
                        help="a plugin root to measure; give two to compare (interleaved)")
    parser.add_argument("--scenario", action="append", default=[],
                        help="only these scenarios (repeatable); known: %s" % ", ".join(s.name for s in SCENARIOS))
    parser.add_argument("--reps", type=int, default=7, help="counted rounds per arm (min %d)" % MIN_REPS)
    parser.add_argument("--bash", default=None, help="the bash that starts each hook command")
    parser.add_argument("--timeout", type=float, default=120.0, help="seconds per hook command")
    parser.add_argument("--grace", type=float, default=3.0,
                        help="seconds to wait after deleting the sandbox before looking for a straggler")
    parser.add_argument("--per-script", action="store_true",
                        help="also read per-script ms from each hook_dispatch.py command")
    parser.add_argument("--json", action="store_true", help="print the JSON envelope")
    args = parser.parse_args(argv)
    try:
        if args.reps < MIN_REPS:
            raise ValueError("--reps %d is too few: one round cannot tell a change from noise "
                             "(min %d)" % (args.reps, MIN_REPS))
        arms = _parse_arms(args.arm)
        scenarios = _pick(args.scenario)
        _refuse_unrunnable(arms, scenarios)
        bash = args.bash or default_bash()
        if not bash:
            raise ValueError("no bash found to start hook commands with - pass --bash")
    except ValueError as exc:
        if args.json:
            return emit(EXIT_ERROR, "hookbench", None, error=str(exc))
        print("hookbench: %s" % exc, file=sys.stderr)
        return EXIT_ERROR
    box = Sandbox.create()
    try:
        rows = [_measure(s, arms, box, bash=bash, reps=args.reps, timeout=args.timeout,
                         per_script=args.per_script) for s in scenarios]
    finally:
        leftover = box.remove(grace=args.grace)
    data = {"platform": sys.platform, "cpus": os.cpu_count(), "reps": args.reps, "bash": bash,
            "arms": {n: str(r) for n, r in arms.items()}, "scenarios": rows, "leftover": leftover}
    failed = leftover is not None or any(c != 0 for row in rows for rcs in row["rcs"].values() for c in rcs)
    code = EXIT_NO if failed else EXIT_YES
    if args.json:
        return emit(code, "hookbench", data)
    print(_human(data))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
