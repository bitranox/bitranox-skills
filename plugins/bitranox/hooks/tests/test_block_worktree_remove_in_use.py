"""Tests for block-worktree-remove-in-use.py: refuse `git worktree remove` while a process works inside.

The holders are real child processes started with their working directory inside a temp
"worktree", read back through the real /proc, so these run where /proc exists (Linux).
"""

import io
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import block_worktree_remove_in_use as G

needs_proc = pytest.mark.skipif(not G.PROC.is_dir(), reason="holders are read from /proc")


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    path = tmp_path / "wt"
    (path / "sub").mkdir(parents=True)
    return Path(os.path.realpath(path))


def _sh(path: Path) -> str:
    """`path` as a Bash command operand: double-quoted, forward slashes.

    Unquoted, a Windows path loses its backslashes to the shell - bash reads
    `git worktree remove C:\\a\\wt` as `git worktree remove C:awt` - and the guard reads the
    command the way bash does, so a fixture written with the raw path would test a removal of a
    path that does not exist instead of the worktree on Windows.
    """
    return '"%s"' % path.as_posix()


def _sleeper(cwd: Path) -> subprocess.Popen[bytes]:
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=cwd)


@pytest.fixture
def holder(worktree: Path) -> Iterator[subprocess.Popen[bytes]]:
    proc = _sleeper(worktree / "sub")
    yield proc
    proc.kill()
    proc.wait()


# ---- which statements remove which path ------------------------------------------------------


@pytest.mark.parametrize("command", [
    "git worktree remove {wt}",
    "git worktree remove --force {wt}",
    "git worktree remove -f -f {wt}",
    "git worktree remove -- {wt}",
    "git -C /elsewhere worktree remove {wt}",
    "git -c core.x=1 worktree remove {wt}",
    "cd /tmp && git worktree remove {wt} && git branch -d x",
])
def test_an_absolute_removal_names_its_path(command: str, worktree: Path) -> None:
    assert G.removal_targets(command.format(wt=_sh(worktree)), "/") == [str(worktree)]


def test_a_relative_path_resolves_from_the_cd_before_it(worktree: Path) -> None:
    command = f"cd {_sh(worktree.parent)} && git worktree remove wt"
    assert G.removal_targets(command, "/") == [str(worktree)]


def test_a_relative_path_resolves_from_git_dash_c(worktree: Path) -> None:
    command = f"git -C {_sh(worktree.parent)} worktree remove wt"
    assert G.removal_targets(command, "/") == [str(worktree)]


def test_a_cd_inside_a_subshell_ends_with_it(worktree: Path) -> None:
    command = "(cd /tmp) && git worktree remove wt"
    assert G.removal_targets(command, str(worktree.parent)) == [str(worktree)]


def test_a_relative_path_with_no_readable_base_is_not_judged() -> None:
    assert G.removal_targets("cd \"$X\" && git worktree remove wt", "/r") == []


@pytest.mark.parametrize("command", [
    "git worktree list",
    "git worktree add ../wt HEAD",
    "git worktree prune",
    "git worktree remove",
    "echo git worktree remove /r/wt",
    "cat > notes <<'EOF'\ngit worktree remove /r/wt\nEOF\n",
    "grep -rn 'worktree remove' docs",
])
def test_other_statements_remove_nothing(command: str) -> None:
    assert G.removal_targets(command, "/r") == []


# ---- who holds it ----------------------------------------------------------------------------


@needs_proc
def test_a_process_working_inside_the_worktree_refuses_its_removal(
    worktree: Path, holder: subprocess.Popen[bytes]
) -> None:
    message = G.assess(f"git worktree remove --force {_sh(worktree)}", "/")
    assert message is not None
    assert "WORKTREE IN USE" in message
    assert f"pid {holder.pid}:" in message
    assert str(worktree / "sub") in message


@needs_proc
def test_the_removal_passes_once_the_holder_has_ended(worktree: Path) -> None:
    proc = _sleeper(worktree)
    proc.kill()
    proc.wait()
    assert G.assess(f"git worktree remove {_sh(worktree)}", "/") is None


@needs_proc
def test_a_sibling_sharing_the_name_prefix_is_not_a_holder(tmp_path: Path, worktree: Path) -> None:
    sibling = tmp_path / "wt-old"
    sibling.mkdir()
    proc = _sleeper(sibling)
    try:
        assert G.assess(f"git worktree remove {_sh(worktree)}", "/") is None
    finally:
        proc.kill()
        proc.wait()


@needs_proc
def test_this_process_and_its_ancestors_are_not_holders(
    worktree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(worktree)
    assert G.assess(f"git worktree remove {_sh(worktree)}", "/") is None


@needs_proc
def test_an_excluded_pid_is_not_a_holder(worktree: Path, holder: subprocess.Popen[bytes]) -> None:
    assert G.holders_in([str(worktree)], exclude=frozenset({holder.pid})) == []


def test_a_platform_without_proc_cannot_answer_and_stays_silent(
    tmp_path: Path, worktree: Path
) -> None:
    missing = tmp_path / "no-proc"
    assert G.holders_in([str(worktree)], proc=missing) is None
    assert G.assess(f"git worktree remove {_sh(worktree)}", "/", proc=missing) is None


@needs_proc
def test_many_holders_are_capped_with_a_count(worktree: Path) -> None:
    procs = [_sleeper(worktree) for _ in range(7)]
    try:
        message = G.assess(f"git worktree remove {_sh(worktree)}", "/") or ""
        assert message.count("\n  pid ") == 5
        assert "... and 2 more" in message
    finally:
        for proc in procs:
            proc.kill()
            proc.wait()


# ---- the hook entry point --------------------------------------------------------------------


def _run_main(monkeypatch: pytest.MonkeyPatch, event: object) -> tuple[int, str]:
    err = io.StringIO()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    monkeypatch.setattr(sys, "stderr", err)
    return G.main(), err.getvalue()


@needs_proc
def test_main_blocks_with_exit_2_and_the_whole_call_footer(
    monkeypatch: pytest.MonkeyPatch, worktree: Path, holder: subprocess.Popen[bytes]
) -> None:
    event = {"tool_name": "Bash", "cwd": "/", "tool_input": {"command": f"git worktree remove {_sh(worktree)}"}}
    code, err = _run_main(monkeypatch, event)
    assert code == 2
    assert f"pid {holder.pid}:" in err
    assert "NOTHING in this call ran" in err


@needs_proc
def test_main_ignores_a_tool_that_is_not_a_shell(
    monkeypatch: pytest.MonkeyPatch, worktree: Path, holder: subprocess.Popen[bytes]
) -> None:
    event = {"tool_name": "Read", "cwd": "/", "tool_input": {"command": f"git worktree remove {_sh(worktree)}"}}
    assert _run_main(monkeypatch, event) == (0, "")


def test_main_survives_garbage_on_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert G.main() == 0
