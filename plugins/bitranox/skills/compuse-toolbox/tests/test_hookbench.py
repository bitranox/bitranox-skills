"""Tests for hookbench.py - time a plugin's hook commands per event, inside a sandboxed home.

The end-to-end tests build throwaway plugin roots whose hooks are a tiny recorder script and run the
real jig over them through bash, the way Claude Code starts a hook. The recorder writes what the
hook saw (its environment, its stdin, the arm it belongs to) OUTSIDE the sandbox, because the jig
deletes the sandbox when it is done.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import hookbench as H

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "hookbench.py"
BASH = H.default_bash()

needs_bash = pytest.mark.skipif(BASH is None, reason="no bash to start hook commands with")

_RECORDER = r'''
import json, os, sys, time
from pathlib import Path
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
data = sys.stdin.read()
names = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME",
         "XDG_CACHE_HOME", "XDG_DATA_HOME", "CLAUDE_CONFIG_DIR", "CLAUDE_PLUGIN_ROOT",
         "CLAUDE_PROJECT_DIR", "BITRANOX_DISPATCH_REPORT", "VIRTUAL_ENV")
record = {"env": {n: os.environ.get(n) for n in names}, "stdin": json.loads(data) if data else None,
          "cwd": os.getcwd(), "t": time.perf_counter_ns(), "arm": sys.argv[2]}
(out / ("%d-%d.json" % (time.time_ns(), os.getpid()))).write_text(json.dumps(record))
sys.exit(int(sys.argv[3]) if len(sys.argv) > 3 else 0)
'''


def _py():
    return Path(sys.executable).as_posix()


def _plugin(tmp_path, name, groups):
    """A plugin root whose hooks.json holds `groups` ({event: [(matcher, command), ...]})."""
    root = tmp_path / name
    (root / "hooks").mkdir(parents=True)
    (root / "hooks" / "rec.py").write_text(_RECORDER, encoding="utf-8")
    hooks = {event: [{**({"matcher": m} if m is not None else {}),
                      "hooks": [{"type": "command", "command": c}]} for m, c in entries]
             for event, entries in groups.items()}
    (root / "hooks" / "hooks.json").write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    return root


def _rec_command(out, arm, rc=0):
    return '"%s" "${CLAUDE_PLUGIN_ROOT}/hooks/rec.py" "%s" %s %d' % (_py(), out.as_posix(), arm, rc)


def _records(out):
    return sorted((json.loads(p.read_text()) for p in out.glob("*.json")), key=lambda r: r["t"])


def _run(*args, env=None):
    proc = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=300, env=env, check=False)
    return proc


# --- matcher rule -----------------------------------------------------------------------------

def test_a_plain_matcher_is_an_exact_list():
    assert H.matcher_takes("Bash|PowerShell", "Bash")
    assert not H.matcher_takes("Bash|PowerShell", "BashOutput")
    assert H.matcher_takes("Write, Edit", "Edit")


def test_a_matcher_with_any_other_character_is_an_unanchored_regex():
    assert H.matcher_takes("Edit.*", "NotebookEdit")
    assert not H.matcher_takes("^Edit$", "NotebookEdit")


def test_an_empty_or_star_matcher_takes_everything_and_an_event_without_a_field_takes_all():
    assert H.matcher_takes("", "Read")
    assert H.matcher_takes("*", "Read")
    assert H.matcher_takes("Bash", None)


def test_registered_commands_picks_the_groups_whose_matcher_takes_the_value(tmp_path):
    root = _plugin(tmp_path, "p", {"PreToolUse": [("Bash", "a"), ("Edit|Write", "b"), (None, "c")],
                                   "Stop": [(None, "d")]})
    assert H.registered_commands(root, "PreToolUse", "Bash") == ["a", "c"]
    assert H.registered_commands(root, "PreToolUse", "Write") == ["b", "c"]
    assert H.registered_commands(root, "Stop", None) == ["d"]
    assert H.registered_commands(root, "SessionStart", "startup") == []


# --- the sandbox ------------------------------------------------------------------------------

def test_every_home_variable_points_into_the_sandbox_and_leaking_variables_are_dropped(tmp_path):
    box = H.Sandbox.create(tmp_path / "box")
    base = {"HOME": "/real/home", "USERPROFILE": "C:\\Users\\real", "BITRANOX_DISPATCH_REPORT": "1",
            "VIRTUAL_ENV": "/real/venv", "CLAUDE_CODE_TMPDIR": "/real/tmp", "PATH": "/usr/bin"}
    env = box.env_for(tmp_path / "plugin", base)
    for name in H.HOME_VARIABLES:
        assert Path(env[name]).is_relative_to(box.path), name
    for name in H.DROPPED_VARIABLES:
        assert name not in env, name
    assert env["PATH"] == "/usr/bin"
    assert env["CLAUDE_PROJECT_DIR"] == str(box.work)
    config = json.loads((box.path / ".claude" / ".bitranox-memory.json").read_text(encoding="utf-8"))
    assert config["tmp_prune"] == "off"


def test_the_launchers_venv_is_taken_off_the_hooks_path(tmp_path):
    box = H.Sandbox.create(tmp_path / "box")
    venv = str(tmp_path / "uvenv")
    path = os.pathsep.join([os.path.join(venv, "bin"), os.path.join(venv, "Scripts"), "/usr/bin"])
    env = box.env_for(tmp_path / "plugin", {"PATH": path, "VIRTUAL_ENV": venv})
    assert env["PATH"] == "/usr/bin"
    assert "VIRTUAL_ENV" not in env


def test_a_sandbox_that_cannot_be_removed_is_reported_not_swallowed(tmp_path):
    box = H.Sandbox.create(tmp_path / "box")

    def refuse(path):
        raise PermissionError(32, "in use by another process", str(path))

    leftover = box.remove(rmtree=refuse, grace=0)
    assert leftover is not None and "in use by another process" in leftover


# --- end to end -------------------------------------------------------------------------------

@needs_bash
def test_two_arms_run_interleaved_inside_one_sandbox_that_is_gone_afterwards(tmp_path):
    out = tmp_path / "out"
    old = _plugin(tmp_path, "old", {"Stop": [(None, _rec_command(out, "old"))]})
    new = _plugin(tmp_path, "new", {"Stop": [(None, _rec_command(out, "new")),
                                             (None, _rec_command(out, "new"))]})
    env = dict(os.environ, BITRANOX_DISPATCH_REPORT="1")
    proc = _run("--arm", "old=%s" % old, "--arm", "new=%s" % new, "--scenario", "Stop",
                "--reps", "3", "--grace", "0", "--json", env=env)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    [row] = report["data"]["scenarios"]
    assert row["processes"] == {"old": 1, "new": 2}
    assert len(row["all_ms"]["old"]) == 3 and len(row["all_ms"]["new"]) == 3
    assert row["rcs"] == {"old": [0], "new": [0]}
    records = _records(out)
    # one uncounted warm-up round plus three counted ones, per arm and per registered command
    assert [r["arm"] for r in records].count("old") == 4
    assert [r["arm"] for r in records].count("new") == 8
    order = [r["arm"] for r in records]
    assert order[:3] == ["old", "new", "new"], order  # A, then B, then A again: interleaved
    assert order[3] == "old", order
    homes = {r["env"]["HOME"] for r in records}
    assert len(homes) == 1
    [home] = homes
    for r in records:
        for name in H.HOME_VARIABLES:
            assert r["env"][name], name
            assert Path(r["env"][name]).is_relative_to(Path(home)), (name, r["env"][name], home)
        assert r["env"]["BITRANOX_DISPATCH_REPORT"] is None
        assert r["stdin"]["hook_event_name"] == "Stop"
    assert not Path(home).exists(), "the sandbox must be deleted after the run"
    assert report["data"]["leftover"] is None


@needs_bash
def test_a_hook_that_exits_non_zero_is_a_finding(tmp_path):
    out = tmp_path / "out"
    root = _plugin(tmp_path, "p", {"Stop": [(None, _rec_command(out, "p", rc=3))]})
    proc = _run("--arm", "p=%s" % root, "--scenario", "Stop", "--reps", "3", "--grace", "0", "--json")
    assert proc.returncode == 1, proc.stderr
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert report["data"]["scenarios"][0]["rcs"] == {"p": [3]}


@needs_bash
@pytest.mark.skipif(sys.platform == "win32", reason="a detached POSIX child is the shape under test")
def test_a_detached_worker_still_writing_into_the_sandbox_is_reported(tmp_path):
    # The incident this jig exists for: a hook started a detached worker that went on writing
    # into what it took for the user's home after the hook itself had returned.
    worker = '( sleep 1; mkdir -p "$HOME/late-worker" ) >/dev/null 2>&1 &'
    root = _plugin(tmp_path, "p", {"Stop": [(None, worker)]})
    proc = _run("--arm", "p=%s" % root, "--scenario", "Stop", "--reps", "3", "--grace", "4", "--json")
    assert proc.returncode == 1, proc.stderr
    leftover = json.loads(proc.stdout)["data"]["leftover"]
    assert leftover is not None and "late-worker" in leftover


@needs_bash
def test_per_script_times_are_read_from_a_dispatcher_report(tmp_path):
    root = tmp_path / "p"
    (root / "hooks").mkdir(parents=True)
    (root / "hooks" / "hook_dispatch.py").write_text(
        "import json, os, sys\n"
        "sys.stdin.read()\n"
        "if os.environ.get('BITRANOX_DISPATCH_REPORT'):\n"
        "    print(json.dumps([{'script': 'a.py', 'ms': 12.5, 'rc': 0}, {'script': 'b.py', 'ms': 3.0, 'rc': 0}]))\n",
        encoding="utf-8")
    command = '"%s" "${CLAUDE_PLUGIN_ROOT}/hooks/hook_dispatch.py" "--event=Stop"' % _py()
    (root / "hooks" / "hooks.json").write_text(json.dumps(
        {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": command}]}]}}), encoding="utf-8")
    proc = _run("--arm", "p=%s" % root, "--scenario", "Stop", "--reps", "3", "--grace", "0",
                "--per-script", "--json")
    assert proc.returncode == 0, proc.stderr
    per = json.loads(proc.stdout)["data"]["scenarios"][0]["per_script"]["p"]
    assert per == [{"script": "a.py", "ms": 12.5, "rc": 0}, {"script": "b.py", "ms": 3.0, "rc": 0}]


def test_separated_says_whether_two_arms_ranges_overlap():
    assert H.separated({"a": [10, 11, 12], "b": [20, 21, 22]}) is True
    assert H.separated({"a": [10, 15, 21], "b": [20, 21, 22]}) is False
    assert H.separated({"a": [10, 11, 12]}) is None


# --- refusals ---------------------------------------------------------------------------------

def test_an_arm_without_hooks_json_is_refused_with_the_envelope(tmp_path):
    proc = _run("--arm", "x=%s" % tmp_path, "--json")
    assert proc.returncode == 2
    report = json.loads(proc.stdout)
    assert report["ok"] is False and "hooks.json" in report["error"]


def test_fewer_than_three_reps_is_refused(tmp_path):
    root = _plugin(tmp_path, "p", {"Stop": [(None, "true")]})
    proc = _run("--arm", "p=%s" % root, "--reps", "2", "--json")
    assert proc.returncode == 2
    assert "reps" in json.loads(proc.stdout)["error"]


def test_an_unknown_scenario_is_refused_naming_the_known_ones(tmp_path):
    root = _plugin(tmp_path, "p", {"Stop": [(None, "true")]})
    proc = _run("--arm", "p=%s" % root, "--scenario", "Nope", "--json")
    assert proc.returncode == 2
    error = json.loads(proc.stdout)["error"]
    assert "Nope" in error and "Stop" in error


def test_on_windows_the_bash_is_never_the_wsl_launcher():
    # System32's bash.exe is WSL: it starts a Linux shell that cannot see the Windows interpreter.
    wsl = r"C:\Windows\System32\bash.exe"
    git = r"C:\Program Files\Git\bin\bash.exe"
    assert H.choose_bash("win32", wsl, lambda p: True) == git
    assert H.choose_bash("win32", wsl, lambda p: p == wsl) is None
    other = r"D:\tools\msys64\usr\bin\bash.exe"
    assert H.choose_bash("win32", other, lambda p: p == other) == other
    assert H.choose_bash("linux", "/usr/bin/bash", lambda p: False) == "/usr/bin/bash"


def _with_mcp_tool(root, event, matcher):
    """Add an mcp_tool handler group for `event` to the plugin root's hooks.json."""
    path = root / "hooks" / "hooks.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["hooks"].setdefault(event, []).append({"matcher": matcher, "hooks": [
        {"type": "mcp_tool", "server": "plugin:p:hooks", "tool": "pretooluse", "input": {}}]})
    path.write_text(json.dumps(data), encoding="utf-8")


def test_an_arm_whose_scenario_reaches_an_mcp_tool_handler_is_refused_not_measured_as_zero(tmp_path):
    root = _plugin(tmp_path, "p", {"Stop": [(None, "true")]})
    _with_mcp_tool(root, "PreToolUse", "Bash|PowerShell")
    proc = _run("--arm", "p=%s" % root, "--scenario", "PreToolUse Bash", "--json")
    assert proc.returncode == 2
    error = json.loads(proc.stdout)["error"]
    assert "mcp_tool" in error and "plugin:p:hooks" in error and "PreToolUse Bash" in error


def test_an_mcp_tool_handler_no_picked_scenario_reaches_does_not_stop_the_run(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    root = _plugin(tmp_path, "p", {"Stop": [(None, _rec_command(out, "p"))]})
    _with_mcp_tool(root, "PreToolUse", "Bash|PowerShell")
    proc = _run("--arm", "p=%s" % root, "--scenario", "Stop", "--scenario", "PreToolUse Edit",
                "--reps", "3", "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert json.loads(proc.stdout)["ok"] is True


def _rglob_oracle_tree(root: Path) -> None:
    """Files and directories whose NAMES match, at several depths, a dotted dir, a directory
    named like a file pattern, a file named like a directory, and (where the OS lets us) a
    symlinked dir."""
    (root / "a" / "tests" / "deep").mkdir(parents=True)
    for rel in ("top.py", "a/x.py", "a/note.md", "a/tests/deep/y.py", ".hidden/h.py", "tests"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("", encoding="utf-8")
    (root / "pkg.py").mkdir()
    outside = root.parent / (root.name + "-outside")
    outside.mkdir()
    (outside / "o.py").write_text("", encoding="utf-8")
    try:
        (root / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pass  # Windows without the symlink privilege: the rest of the tree still compares


@pytest.mark.parametrize("pattern", ["*.py", "*", "tests", "*.md"])
def test_the_junction_free_rglob_yields_exactly_what_rglob_yields(tmp_path: Path, pattern: str):
    """The walk replaced Path.rglob only to stop entering Windows junctions; on a tree with none,
    it must return the same set of paths rglob does - directories and files alike."""
    root = tmp_path / "tree"
    root.mkdir()
    _rglob_oracle_tree(root)
    assert sorted(H._rglob_no_junction(root, pattern)) == sorted(root.rglob(pattern))
