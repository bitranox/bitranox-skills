"""Tests for the detector-footgun nudge.

Each test names the defect it guards. The two positives are commands that burned a real
session; the negatives are the shapes a careless matcher would fire on.
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_HOOK = Path(__file__).resolve().parent.parent / "nudge-detector-footguns.py"


def _load():
    spec = importlib.util.spec_from_file_location("nudge_detector_footguns", _HOOK)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mod = _load()


# --- find -newermt --------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["-3 minutes", "-5 min", "+2 days", "3 minutes ago", "yesterday", "now"],
)
def test_a_relative_newermt_is_flagged(value: str, tmp_path: Path) -> None:
    # bfs rejects these outright, so the loop reports 'nothing changed' forever.
    notice = mod.build_notice(f"find /x -newermt '{value}' | wc -l", tmp_path)
    assert notice is not None and "newermt" in notice


def test_an_iso_newermt_is_not_flagged(tmp_path: Path) -> None:
    # ISO-8601 is exactly what bfs documents as supported - flagging it would be noise.
    assert mod.build_notice("find /x -newermt 2026-07-31T10:00:00", tmp_path) is None


def test_newermt_without_find_is_not_flagged(tmp_path: Path) -> None:
    # The word appearing in prose or another tool's argument is not an invocation.
    assert mod.build_notice("echo 'use -newermt -3 minutes here'", tmp_path) is None


def test_find_without_newermt_is_not_flagged(tmp_path: Path) -> None:
    assert mod.build_notice("find . -name '*.py' -type f", tmp_path) is None


# --- pyright interpreter --------------------------------------------------------------


def test_unpinned_pyright_is_flagged_when_a_venv_exists(tmp_path: Path) -> None:
    # The measured case: 9 phantom reportMissingImports from the ambient interpreter.
    (tmp_path / ".venv").mkdir()
    notice = mod.build_notice("pyright --outputjson", tmp_path)
    assert notice is not None and "pyright" in notice


@pytest.mark.parametrize("command", [
    "grep -n -i 'pyright' hooks/x.py",
    "grep -rln pyright plugins/",
    "cat docs/pyright",
    "echo pyright",
    "git log -S pyright",
    "uv run pyright --outputjson",
    "env -u VIRTUAL_ENV uv run --frozen pyright src",
    "timeout 600 uv run pyright",
    "python3 -c 'import pyright'",
    "python3 gate.py --gate \"pyright=.venv/bin/pyright --pythonpath .venv/bin/python\"",
    "ls .venv/bin/ruff .venv/bin/pyright",
])
def test_pyright_as_an_argument_or_under_uv_run_is_silent(command: str, tmp_path: Path) -> None:
    """Only a statement that RUNS pyright counts. Reading every token as a possible program made
    `grep pyright file` fire; `uv run` puts the venv on PATH, so its pyright is pinned (measured
    0 errors against bare .venv/bin/pyright's 3904 on the same 235 files)."""
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice(command, tmp_path) is None


@pytest.mark.parametrize("command", [
    "timeout 600 .venv/bin/pyright",
    "env -u VIRTUAL_ENV .venv/bin/python -m pyright",
    "python3.12 -I -m pyright src",
    "uvx pyright --pythonversion 3.11 scripts",
    "uvx --from pyright pyright src",
    "npx pyright",
    "pipx run pyright",
    "PYTHONPATH=src python -m pyright tests",
    "ruff check . && .venv/bin/pyright",
    "python3 gate.py --gate \"pyright=.venv/bin/pyright\" --gate \"ruff=.venv/bin/ruff check .\"",
    "python3 gate.py --gate \".venv/bin/python -m pyright src\"",
])
def test_every_launcher_spelling_of_an_unpinned_run_still_fires(command: str, tmp_path: Path) -> None:
    (tmp_path / ".venv").mkdir()
    notice = mod.build_notice(command, tmp_path)
    assert notice is not None and "pyright" in notice


def test_unpinned_pyright_is_silent_without_a_venv(tmp_path: Path) -> None:
    # No venv means no ambient/venv split to warn about; firing here would be noise.
    assert mod.build_notice("pyright --outputjson", tmp_path) is None


@pytest.mark.parametrize(
    "flag",
    ["--pythonpath .venv/bin/python", "--pythonpath=.venv/bin/python", "--venvpath .", "-p .", "--project ."],
)
def test_a_pinned_pyright_is_not_flagged(flag: str, tmp_path: Path) -> None:
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice(f"pyright {flag}", tmp_path) is None


def test_python_m_pyright_is_still_pyright(tmp_path: Path) -> None:
    # The exact form that misled a session: launching via the venv does NOT pin it.
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice(".venv/bin/python -m pyright", tmp_path) is not None


# --- both, and the never-wedge contract -----------------------------------------------


def test_both_footguns_in_one_command_are_both_reported(tmp_path: Path) -> None:
    (tmp_path / ".venv").mkdir()
    notice = mod.build_notice("find . -newermt '-3 minutes'; pyright", tmp_path)
    assert notice is not None
    assert "newermt" in notice and "pyright" in notice


def test_an_unparseable_command_is_silent(tmp_path: Path) -> None:
    # shlex raises on an unbalanced quote; guessing would be worse than staying quiet.
    assert mod.build_notice("find . -newermt '-3 minutes", tmp_path) is None


def test_the_hook_exits_zero_and_emits_context(tmp_path: Path) -> None:
    (tmp_path / ".venv").mkdir()
    event = {"tool_input": {"command": "pyright"}, "cwd": str(tmp_path)}
    r = subprocess.run(
        [sys.executable, str(_HOOK)], input=json.dumps(event), capture_output=True, text=True,
        encoding="utf-8", check=False,
    )
    assert r.returncode == 0
    payload = json.loads(r.stdout)
    assert payload["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
    assert "pyright" in payload["hookSpecificOutput"]["additionalContext"]


def test_garbage_stdin_exits_zero_and_says_nothing() -> None:
    # A nudge must never wedge a turn, whatever it is handed.
    r = subprocess.run(
        [sys.executable, str(_HOOK)], input="not json at all", capture_output=True, text=True,
        encoding="utf-8", check=False,
    )
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_newermt_from_another_command_is_not_finds():
    """`-newermt` belongs to whichever invocation it follows. Scanning every token on the line
    attributes another command's flag to `find` and describes an invocation nobody wrote."""
    toks = mod._tokens("grep -rn -- -newermt '-3 minutes' docs/ && find . -name '*.md'")
    assert mod.find_newermt_relative(toks) is None


def test_a_real_relative_newermt_is_still_found():
    """The direction where it must NOT apply."""
    toks = mod._tokens("find . -newermt '-3 minutes'")
    assert mod.find_newermt_relative(toks) == "-3 minutes"


def test_a_pin_flag_from_another_command_does_not_count_as_pyright_pinned(tmp_path):
    """`mkdir -p build && pyright` is an UNPINNED pyright run. `-p` is a pyright pin flag but here
    it is mkdir's, and reading it as pyright's silences the nudge - a miss, not a false fire."""
    (tmp_path / ".venv").mkdir()
    toks = mod._tokens("mkdir -p build && pyright")
    assert mod.pyright_without_pinned_interpreter(toks, tmp_path) is True


def test_a_real_pyright_pin_still_counts(tmp_path):
    (tmp_path / ".venv").mkdir()
    toks = mod._tokens("pyright -p pyrightconfig.json")
    assert mod.pyright_without_pinned_interpreter(toks, tmp_path) is False


# --- statement boundaries: the tokeniser must see what the shell sees ------------------


def test_a_mid_word_hash_is_data_not_a_comment(tmp_path):
    """`docs#tag` is one word to the shell. Reading its `#` as a comment dropped everything after
    it, pyright included, so an unpinned run went unnudged."""
    (tmp_path / ".venv").mkdir()
    notice = mod.build_notice("curl -s http://localhost:8000/docs#tag && pyright", tmp_path)
    assert notice is not None and "pyright" in notice


def test_a_real_trailing_comment_does_not_pin_pyright(tmp_path):
    """The direction the mid-word fix must not change: a word-initial `#` still starts a comment,
    so a pin flag written only in the comment is not a pin."""
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice("pyright  # -p pyrightconfig.json", tmp_path) is not None


def test_a_newline_ends_the_pyright_statement(tmp_path):
    """shlex never emits a newline token, so the next line's `-p` was read as pyright's pin."""
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice("pyright\nmkdir -p build", tmp_path) is not None


def test_a_newline_ends_the_find_statement(tmp_path):
    """The same gap the other way: another line's `-newermt` was attributed to `find`."""
    assert mod.build_notice("find . -name x\ngrep -- -newermt '-3 minutes' f", tmp_path) is None


def test_a_relative_newermt_before_a_newline_is_still_flagged(tmp_path):
    notice = mod.build_notice("find . -newermt '-3 minutes'\nls", tmp_path)
    assert notice is not None and "newermt" in notice


def test_a_glued_separator_still_separates(tmp_path):
    """`sub&&pyright` is one shlex token, so pyright was never seen as a program."""
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice("cd sub&&pyright", tmp_path) is not None


def test_a_heredoc_body_naming_pyright_is_not_an_invocation(tmp_path):
    (tmp_path / ".venv").mkdir()
    assert mod.build_notice("cat > notes.md <<'EOF'\nrun pyright here\nEOF", tmp_path) is None


# --- PowerShell: Windows paths and the .exe suffix ------------------------------------


@pytest.mark.parametrize(
    "command",
    ["C:\\Python312\\Scripts\\pyright.exe --outputjson", "pyright.exe --outputjson", "PYRIGHT.EXE"],
)
def test_a_windows_pyright_is_recognised_on_powershell(command, tmp_path):
    (tmp_path / ".venv").mkdir()
    notice = mod.build_notice(command, tmp_path, tool_name="PowerShell")
    assert notice is not None and "pyright" in notice


def test_a_pinned_windows_pyright_is_silent_on_powershell(tmp_path):
    (tmp_path / ".venv").mkdir()
    command = "C:\\Python312\\Scripts\\pyright.exe --project ."
    assert mod.build_notice(command, tmp_path, tool_name="PowerShell") is None


def test_a_windows_find_with_a_relative_newermt_is_flagged_on_powershell(tmp_path):
    command = "C:\\Program Files\\Git\\usr\\bin\\find.exe . -newermt '-3 minutes'"
    notice = mod.build_notice(command, tmp_path, tool_name="PowerShell")
    assert notice is not None and "-3 minutes" in notice


def test_a_windows_find_with_an_iso_newermt_is_silent_on_powershell(tmp_path):
    command = "find.exe . -newermt '2026-07-31T10:00:00'"
    assert mod.build_notice(command, tmp_path, tool_name="PowerShell") is None


def test_the_hook_reads_tool_name_for_powershell(tmp_path):
    """End to end: main() must hand the event's tool_name to the tokeniser, or the PowerShell arm
    is split by POSIX rules and the backslashes are eaten."""
    (tmp_path / ".venv").mkdir()
    event = {
        "tool_name": "PowerShell",
        "tool_input": {"command": "C:\\Python312\\Scripts\\pyright.exe --outputjson"},
        "cwd": str(tmp_path),
    }
    r = subprocess.run(
        [sys.executable, str(_HOOK)], input=json.dumps(event), capture_output=True, text=True,
        encoding="utf-8", check=False,
    )
    assert r.returncode == 0
    assert "pyright" in json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]


# --- the venv probe's error path --------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="a mode-0 directory denies search only to a non-root POSIX user")
def test_an_unsearchable_tree_is_silent_rather_than_raising(tmp_path):
    """A parent that denies search permission hides its .venv; Path.is_dir answers False."""
    locked = tmp_path / "locked"
    (locked / ".venv").mkdir(parents=True)
    statements = mod._tokens("pyright --outputjson")
    locked.chmod(0)
    try:
        assert mod.pyright_without_pinned_interpreter(statements, locked) is False
    finally:
        locked.chmod(0o755)


# --- grep -c ... || echo 0 (contrib #1) -----------------------------------------------------------
# grep -c PRINTS 0 and EXITS 1 when nothing matches, so the fallback adds a second 0. Corpus replay:
# 29 firings in 103,932 shell commands, and 23 of those outputs visibly carry the doubled "0\n0".


@pytest.mark.parametrize("command", [
    'n=$(grep -c "x" f.txt || echo 0)',
    "n=$(grep -c 'x' f.txt 2>/dev/null || echo 0); [ \"$n\" -gt 0 ]",
    'echo "$f: $(grep -c 141 "$f" 2>/dev/null || echo 0)"',
    "n=$(grep --count x f || echo '0')",
    "n=$(grep -ic x f || echo 0)",
    "cat f | grep -c x || echo 0",
])
def test_grep_count_with_an_echo_0_fallback_is_flagged(command, tmp_path):
    notice = mod.build_notice(command, tmp_path)
    assert notice is not None and "0\\n0" in notice


@pytest.mark.parametrize("command", [
    "n=$(grep -c x f || true); n=${n:-0}",            # the prescribed form
    "grep -c x f || echo none",                       # a different fallback value
    "grep -l x f || echo 0",                          # not a count
    "grep -c x f | head -1 || echo 0",                # the fallback reads head's status
    "cat > notes.md <<'EOF'\nn=$(grep -c x f || echo 0)\nEOF",  # heredoc body is data
])
def test_grep_count_shapes_that_cannot_double_are_silent(command, tmp_path):
    assert mod.build_notice(command, tmp_path) is None


def test_a_count_inside_a_quoted_remote_command_is_still_flagged(tmp_path):
    """A single-quoted command line is CODE for the shell it is handed to. 5 of 29 replayed
    firings were exactly this, and a quote-aware view dropped every one of them."""
    command = "ssh host 'for f in /var/log/*.log; do n=$(grep -c TPM \"$f\" || echo 0); done'"
    assert mod.build_notice(command, tmp_path) is not None


# --- a success label on a command whose exit status does not encode it (contrib #2) ---------------
# Corpus replay: 323 `<cmd> && echo <state word>` matches; 249 were reading hints such as
# "(no output = clean)" and are left alone, 74 were bare claims, several printed CLEAN directly
# under ` M` lines.


@pytest.mark.parametrize("command", [
    'git status --porcelain && echo "TREE CLEAN"',
    "git status --porcelain && echo CLEAN",
    "cd repo && git status --short && echo clean",
    'git -C /r diff --stat && echo "tree identical"',
    'git log origin/main..HEAD --oneline && echo "PUSHED-CLEAN"',
    'git ls-files docs/x.md && echo TRACKED',
    "find . -name '*.orig' && echo FOUND",
    "gh run list --commit abc && echo OK",
])
def test_a_label_the_exit_status_cannot_vouch_for_is_flagged(command, tmp_path):
    notice = mod.build_notice(command, tmp_path)
    assert notice is not None and "exits 0" in notice


@pytest.mark.parametrize("command", [
    'git status --porcelain && echo "(no output = clean)"',   # a reading hint, not a claim
    'git status --porcelain && echo "--- (empty above = clean) ---"',
    "git diff --quiet && echo CLEAN",                        # --quiet encodes it
    "git diff --exit-code && echo SAME",
    "git ls-files --error-unmatch x && echo TRACKED",
    "git status --porcelain | grep -q . && echo DIRTY",      # grep -q decides
    'test -z "$(git status --porcelain)" && echo CLEAN',
    "git commit -m x && echo OK",                            # commit's status is the claim
    "echo 'git status && echo CLEAN'",                       # quoted data
    "git status --porcelain && echo CLEAN-CHECK-DONE",       # a progress marker, not a claim
    'git log -3 -- gone.py || echo "path not found"',        # git log errors on a bad path
])
def test_labels_the_status_does_vouch_for_or_that_only_explain_are_silent(command, tmp_path):
    assert mod.build_notice(command, tmp_path) is None


# --- pyright --pythonversion over a venv of another minor ------------------------------


def _venv(root: Path, version: str, key: str = "version_info", scripts: str = "bin") -> Path:
    """A venv skeleton as uv (`version_info`) or the stdlib venv module (`version`) writes it."""
    (root / scripts).mkdir(parents=True)
    (root / "pyvenv.cfg").write_text(f"home = /opt/py/bin\n{key} = {version}\n", encoding="utf-8")
    return root


@pytest.fixture
def no_ambient_venv(monkeypatch: pytest.MonkeyPatch) -> None:
    # The hook reads the session's environment; a developer's own activated venv must not leak in.
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.delenv("UV_PROJECT_ENVIRONMENT", raising=False)


@pytest.mark.parametrize("command", [
    "pyright --pythonpath .venv/bin/python --pythonversion 3.10",
    "pyright --pythonpath=.venv/bin/python --pythonversion=3.10",
    "uv run pyright --pythonversion 3.10",
    "python3 gate.py --gate \"pyright=uv run pyright --pythonversion 3.10\"",
])
def test_pythonversion_over_a_newer_venv_is_flagged(command, tmp_path, no_ambient_venv):
    """The measured case: --pythonversion 3.10 over a 3.14 venv read httpx2's 3.14 build and
    reported 4 errors that a real 3.10 install never has."""
    _venv(tmp_path / ".venv", "3.14.2")
    notice = mod.build_notice(command, tmp_path)
    assert notice is not None
    assert "--pythonversion 3.10" in notice and "3.14 venv" in notice


def test_pythonversion_matching_the_venv_minor_is_silent(tmp_path, no_ambient_venv):
    _venv(tmp_path / ".venv", "3.10.19")
    assert mod.build_notice("uv run pyright --pythonversion 3.10", tmp_path) is None


def test_a_pythonpath_to_the_floor_venv_is_silent(tmp_path, no_ambient_venv):
    # The remedy itself: the floor checked against the floor's own venv.
    _venv(tmp_path / ".venv", "3.14.2")
    _venv(tmp_path / ".venv-3.10", "3.10.19")
    command = "pyright --pythonpath .venv-3.10/bin/python --pythonversion 3.10"
    assert mod.build_notice(command, tmp_path) is None


def test_the_floor_venv_is_named_when_it_exists(tmp_path, no_ambient_venv):
    _venv(tmp_path / ".venv", "3.14.2")
    _venv(tmp_path / ".venv-3.10", "3.10.19")
    notice = mod.build_notice("uv run pyright --pythonversion 3.10", tmp_path)
    assert notice is not None and ".venv-3.10" in notice


def test_the_floor_venv_is_not_named_when_it_is_absent(tmp_path, no_ambient_venv):
    _venv(tmp_path / ".venv", "3.14.2")
    notice = mod.build_notice("uv run pyright --pythonversion 3.10", tmp_path)
    assert notice is not None and ".venv-3.10" not in notice and "make test-all" in notice


def test_uv_project_environment_decides_what_uv_run_reads(tmp_path, monkeypatch, no_ambient_venv):
    _venv(tmp_path / ".venv", "3.14.2")
    _venv(tmp_path / "env310", "3.10.19")
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", "env310")
    assert mod.build_notice("uv run pyright --pythonversion 3.10", tmp_path) is None


def test_an_activated_virtual_env_decides_an_unpinned_run(tmp_path, monkeypatch, no_ambient_venv):
    # No .venv in the cwd, so the unpinned-pyright nudge is silent; the activated venv is what
    # pyright finds first on PATH.
    other = _venv(tmp_path / "elsewhere", "3.14.2")
    monkeypatch.setenv("VIRTUAL_ENV", str(other))
    notice = mod.build_notice("pyright --pythonversion 3.10", tmp_path)
    assert notice is not None and "3.14 venv" in notice


def test_the_stdlib_venv_version_key_is_read(tmp_path, no_ambient_venv):
    _venv(tmp_path / ".venv", "3.13.1", key="version")
    notice = mod.build_notice("uv run pyright --pythonversion 3.10", tmp_path)
    assert notice is not None and "3.13 venv" in notice


def test_a_windows_layout_venv_is_read(tmp_path, no_ambient_venv):
    _venv(tmp_path / ".venv", "3.14.2", scripts="Scripts")
    command = "pyright --pythonpath .venv/Scripts/python.exe --pythonversion 3.10"
    notice = mod.build_notice(command, tmp_path)
    assert notice is not None and "3.14 venv" in notice


@pytest.mark.parametrize("command", [
    "pyright --pythonpath /nonexistent/bin/python --pythonversion 3.10",  # no pyvenv.cfg to read
    "grep -n -- --pythonversion notes.md",                                 # not a pyright run
    "echo 'pyright --pythonversion 3.10'",
])
def test_an_unknown_minor_or_a_non_run_is_silent(command, tmp_path, no_ambient_venv):
    assert mod.build_notice(command, tmp_path) is None


def test_a_pyvenv_cfg_without_a_version_is_silent(tmp_path, no_ambient_venv):
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "pyvenv.cfg").write_text("home = /opt/py/bin\n", encoding="utf-8")
    assert mod.build_notice("uv run pyright --pythonversion 3.10", tmp_path) is None


def test_uv_run_project_moves_the_venv_it_reads(tmp_path, no_ambient_venv):
    # `uv run --project sub` syncs and runs sub/.venv, not the cwd's .venv.
    _venv(tmp_path / ".venv", "3.10.19")
    _venv(tmp_path / "sub" / ".venv", "3.14.2")
    notice = mod.build_notice("uv run --frozen --project sub pyright --pythonversion 3.10", tmp_path)
    assert notice is not None and "3.14 venv" in notice
    assert mod.build_notice("uv run --project=sub pyright --pythonversion 3.14", tmp_path) is None
