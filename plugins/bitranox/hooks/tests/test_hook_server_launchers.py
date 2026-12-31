"""The hook server's launchers start hook_server.py on each OS from one extensionless command.

The plugin's .mcp.json names `${CLAUDE_PLUGIN_ROOT}/hooks/hook-server` with no extension. On Linux
and macOS that file is a POSIX sh script; on Windows Claude Code starts a stdio server through
cmd.exe, which applies PATHEXT and runs `hook-server.cmd` beside it (measured, see the Decisions of
hook_server.py). The tests start each launcher the way Claude Code does on its OS: the sh script
by its path, the .cmd through cmd.exe (`shell=True`), and talk JSON-RPC to the server it starts.
The Windows tests run on the Windows dev VM; the gate runs the POSIX ones.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
REPO = HOOKS_DIR.parent.parent.parent
INITIALIZE = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}}

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="the sh launcher runs on Linux and macOS")
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="the .cmd launcher runs on Windows")


def _server_reply(argv, env, *, shell=False):
    """Send initialize, close stdin, and return (rc, the parsed first reply or None, stderr)."""
    line = (json.dumps(INITIALIZE) + "\n").encode("utf-8")
    proc = subprocess.run(argv, input=line, capture_output=True, env=env, timeout=120, shell=shell)
    first = proc.stdout.splitlines()[0] if proc.stdout.strip() else b""
    return proc.returncode, (json.loads(first) if first else None), proc.stderr.decode("utf-8", "replace")


def _env(tmp_path, **overrides):
    """os.environ without the session's own variables, ``overrides`` set by case-insensitive name.

    Windows hands os.environ over upper-cased (PROGRAMFILES); adding `ProgramFiles` beside it makes
    two entries, and the child sees whichever comes first.
    """
    overrides = {"CLAUDE_PLUGIN_DATA": str(tmp_path / "plugin-data"), **overrides}
    (tmp_path / "plugin-data").mkdir(exist_ok=True)
    folded = {name.casefold() for name in overrides}
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("BITRANOX_", "CLAUDE")) and k.casefold() not in folded}
    env.update(overrides)
    return env


# --- Linux and macOS: the sh script -----------------------------------------------------------


@posix_only
def test_the_sh_launcher_starts_the_hook_server_which_answers_initialize(tmp_path):
    rc, reply, stderr = _server_reply([str(HOOKS_DIR / "hook-server")], _env(tmp_path))
    assert reply is not None, stderr
    assert reply["id"] == 1 and reply["result"]["serverInfo"]["name"] == "bitranox-hooks"
    assert rc == 0, stderr


def _hooks_dir_under_a_space(tmp_path):
    """A copy of the hooks dir under a path that holds a space, as a profile like "Max Muster" gives."""
    hooks = tmp_path / "with space" / "hooks"
    shutil.copytree(HOOKS_DIR, hooks, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    return hooks


@posix_only
def test_the_sh_launcher_starts_the_server_from_a_dir_whose_path_holds_a_space(tmp_path):
    hooks = _hooks_dir_under_a_space(tmp_path)
    rc, reply, stderr = _server_reply([str(hooks / "hook-server")], _env(tmp_path))
    assert reply is not None, stderr
    assert reply["result"]["serverInfo"]["name"] == "bitranox-hooks"
    assert rc == 0, stderr


def test_the_sh_launcher_is_committed_executable_and_lf():
    if not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    staged = subprocess.run(["git", "-C", str(REPO), "ls-files", "-s", "--eol", "plugins/bitranox/hooks/hook-server"],
                            capture_output=True, text=True, check=True).stdout
    assert staged.startswith("100755 "), staged
    assert "i/lf" in staged, staged


def test_the_cmd_launcher_is_checked_out_with_crlf():
    data = (HOOKS_DIR / "hook-server.cmd").read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n") > 0
    assert data.isascii()


# --- Windows: the .cmd through cmd.exe --------------------------------------------------------


def _cmd(launcher):
    return f'"{launcher}"'


def _isolated_env(tmp_path, path_dirs, **extra):
    """An environment whose only bash is the one the test plants: PATH and the install dirs controlled.

    ProgramW6432 is set too: a 64-bit process gets its ProgramFiles re-set from ProgramW6432 when
    it starts (measured on the Windows dev VM: with only ProgramFiles overridden, cmd.exe still
    saw the real install dir and found the installed Git).
    """
    empty = tmp_path / "empty"
    empty.mkdir(exist_ok=True)
    system32 = str(Path(os.environ["SystemRoot"]) / "System32")
    return _env(tmp_path, PATH=os.pathsep.join([*map(str, path_dirs), system32]),
                ProgramFiles=str(empty), ProgramW6432=str(empty), LOCALAPPDATA=str(empty),
                **{"ProgramFiles(x86)": str(empty)}, **extra)


@pytest.fixture
def git_layout(tmp_path):
    """tmp/Git is a junction to the installed Git for Windows; tmp/Git/cmd is the only git on PATH."""
    import _winapi  # noqa: PLC0415 - Windows only

    # git may be Git/cmd/git.exe or, in a Git Bash, one deeper (Git/ucrt64/bin): the root has cmd/.
    git = Path(shutil.which("git")).resolve()
    real = next(root for root in git.parents if (root / "cmd" / "git.exe").is_file())
    layout = tmp_path / "Git"
    _winapi.CreateJunction(str(real), str(layout))
    try:
        yield layout
    finally:
        os.rmdir(layout)  # the junction only, never the Git install behind it


def _hooks_copy(tmp_path):
    """The .cmd beside a run-python.sh that only reports how it was started."""
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    shutil.copyfile(HOOKS_DIR / "hook-server.cmd", hooks / "hook-server.cmd")
    (hooks / "run-python.sh").write_bytes(b'printf "LAUNCHED %s\\n" "$(basename "$1")"\n')
    return hooks


@windows_only
def test_the_cmd_launcher_starts_the_hook_server_through_git_bash(tmp_path):
    rc, reply, stderr = _server_reply(_cmd(HOOKS_DIR / "hook-server"), _env(tmp_path), shell=True)
    assert reply is not None, stderr
    assert reply["id"] == 1 and reply["result"]["serverInfo"]["name"] == "bitranox-hooks"
    assert rc == 0, stderr


@windows_only
def test_the_cmd_launcher_starts_the_server_from_a_dir_whose_path_holds_a_space(tmp_path):
    hooks = _hooks_dir_under_a_space(tmp_path)
    rc, reply, stderr = _server_reply(_cmd(hooks / "hook-server"), _env(tmp_path), shell=True)
    assert reply is not None, stderr
    assert reply["result"]["serverInfo"]["name"] == "bitranox-hooks"
    assert rc == 0, stderr


@windows_only
def test_the_cmd_launcher_finds_bash_from_the_location_of_git_on_path(tmp_path, git_layout):
    layout = git_layout
    hooks = _hooks_copy(tmp_path)
    env = _isolated_env(tmp_path, [layout / "cmd"])
    proc = subprocess.run(_cmd(hooks / "hook-server"), shell=True, capture_output=True, env=env, timeout=120)
    assert proc.stdout.decode().strip() == "LAUNCHED hook_server.py", proc.stderr
    assert proc.returncode == 0


@windows_only
def test_the_cmd_launcher_takes_claude_codes_git_bash_path_first(tmp_path, git_layout):
    layout = git_layout
    hooks = _hooks_copy(tmp_path)
    env = _isolated_env(tmp_path, [], CLAUDE_CODE_GIT_BASH_PATH=str(layout / "bin" / "bash.exe"))
    proc = subprocess.run(_cmd(hooks / "hook-server"), shell=True, capture_output=True, env=env, timeout=120)
    assert proc.stdout.decode().strip() == "LAUNCHED hook_server.py", proc.stderr


@windows_only
def test_the_cmd_launcher_without_git_bash_says_so_in_one_stderr_line_and_exits_1(tmp_path):
    hooks = _hooks_copy(tmp_path)
    proc = subprocess.run(_cmd(hooks / "hook-server"), shell=True, capture_output=True,
                          env=_isolated_env(tmp_path, []), timeout=120)
    lines = [line for line in proc.stderr.decode("utf-8", "replace").splitlines() if line.strip()]
    assert proc.returncode == 1
    assert proc.stdout == b""
    assert len(lines) == 1 and lines[0].startswith("hook-server.cmd: ") and "Git for Windows" in lines[0], lines
