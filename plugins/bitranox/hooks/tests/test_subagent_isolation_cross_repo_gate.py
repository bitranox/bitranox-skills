"""Tests for subagent-isolation-cross-repo-gate.py: an isolation worktree cannot hold another repo's git work.

User decision 2026-12-17 ([33] E208, OPEN-WORK [42]), "Build it, refuse once (Recommended)": an
Agent dispatch with isolation "worktree" whose brief asks for commit/push/branch work in another
repository is refused once, telling the caller to dispatch without isolation and have the agent
make its own worktree in the target repository. Must NOT: count the Claude config dir or another
checkout of the session's own repository as another repository; refuse the same dispatch twice.

The repositories are real git repositories under tmp_path; the refusal state lives under a
CLAUDE_CONFIG_DIR redirected there too.
"""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import subagent_isolation_cross_repo_gate as G


def _git(*args: str, cwd: Path) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "-c", "init.defaultBranch=main", *args], cwd=cwd, env=env, check=True,
                   capture_output=True)


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    _git("init", "-q", cwd=path)
    (path / "src").mkdir()
    (path / "src" / "f.py").write_text("x = 1\n", encoding="utf-8")
    _git("add", ".", cwd=path)
    _git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "init", cwd=path)
    return Path(os.path.realpath(path))


@pytest.fixture
def repos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    own = _repo(tmp_path / "own")
    other = _repo(tmp_path / "other")
    third = _repo(tmp_path / "third")
    config = _repo(tmp_path / "config")
    _git("worktree", "add", "-q", str(tmp_path / "own-wt"), "HEAD", cwd=own)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    return {"own": own, "other": other, "third": third, "config": config,
            "own_wt": Path(os.path.realpath(tmp_path / "own-wt"))}


def _dispatch(prompt: str, isolation: str | None = "worktree") -> dict[str, object]:
    tool_input: dict[str, object] = {"prompt": prompt, "description": "d", "model": "opus"}
    if isolation:
        tool_input["isolation"] = isolation
    return tool_input


def test_a_commit_in_another_repo_is_refused_once_naming_it(repos: dict[str, Path]) -> None:
    prompt = f"Implement the fix.\nThen commit it in {repos['other']}/src/f.py on a new branch.\n"
    reason = G.assess(_dispatch(prompt), str(repos["own"]), "sess-1") or ""
    assert reason.startswith("CROSS-REPO WORK IN AN ISOLATION WORKTREE")
    assert f"  {repos['other']}: Then commit it in" in reason
    assert "Dispatch WITHOUT isolation" in reason and "worktree add" in reason
    assert G.assess(_dispatch(prompt), str(repos["own"]), "sess-1") is None


def test_a_dispatch_without_isolation_passes(repos: dict[str, Path]) -> None:
    prompt = f"commit in {repos['other']}/src"
    assert G.assess(_dispatch(prompt, isolation=None), str(repos["own"]), "s") is None


def test_another_checkout_of_the_own_repo_is_not_another_repo(repos: dict[str, Path]) -> None:
    prompt = f"push the branch from {repos['own_wt']}/src"
    assert G.assess(_dispatch(prompt), str(repos["own"]), "s") is None


def test_the_claude_config_dir_is_never_another_repo(repos: dict[str, Path]) -> None:
    prompt = f"commit the memory fact under {repos['config']}/src/f.py"
    assert G.assess(_dispatch(prompt), str(repos["own"]), "s") is None


def test_a_path_on_a_line_without_a_write_word_is_only_context(repos: dict[str, Path]) -> None:
    prompt = f"Read {repos['other']}/src/f.py for the pattern.\nCommit your change here.\n"
    assert G.assess(_dispatch(prompt), str(repos["own"]), "s") is None


def test_a_path_that_does_not_exist_yet_resolves_to_its_repo(repos: dict[str, Path]) -> None:
    prompt = f"create {repos['other']}/new/dir/mod.py and commit it."
    assert G.assess(_dispatch(prompt), str(repos["own"]), "s")


def test_a_path_outside_any_repo_is_ignored(repos: dict[str, Path], tmp_path: Path) -> None:
    loose = tmp_path / "loose"
    loose.mkdir()
    assert G.assess(_dispatch(f"commit the notes in {loose}"), str(repos["own"]), "s") is None


def test_a_new_set_of_repositories_is_refused_again(repos: dict[str, Path]) -> None:
    first = f"commit in {repos['other']}/src"
    assert G.assess(_dispatch(first), str(repos["own"]), "s")
    both = f"commit in {repos['other']}/src and push {repos['third']}/src"
    reason = G.assess(_dispatch(both), str(repos["own"]), "s") or ""
    assert str(repos["third"]) in reason and str(repos["other"]) in reason


def test_another_session_is_refused_again(repos: dict[str, Path]) -> None:
    prompt = f"commit in {repos['other']}/src"
    assert G.assess(_dispatch(prompt), str(repos["own"]), "sess-1")
    assert G.assess(_dispatch(prompt), str(repos["own"]), "sess-2")


def test_without_a_session_the_dispatch_passes(repos: dict[str, Path]) -> None:
    assert G.assess(_dispatch(f"commit in {repos['other']}/src"), str(repos["own"]), None) is None


def test_a_cwd_outside_any_repo_passes(repos: dict[str, Path], tmp_path: Path) -> None:
    loose = tmp_path / "loose-cwd"
    loose.mkdir()
    assert G.assess(_dispatch(f"commit in {repos['other']}/src"), str(loose), "s") is None


def test_an_unwritable_state_dir_lets_the_dispatch_through(
    repos: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "file-not-dir"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(blocker))
    assert G.assess(_dispatch(f"commit in {repos['other']}/src"), str(repos["own"]), "s") is None


def test_a_home_relative_path_is_expanded(
    repos: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    reason = G.assess(_dispatch("push the branch in ~/other/src."), str(repos["own"]), "s") or ""
    assert f"  {repos['other']}: push the branch" in reason


@pytest.mark.parametrize("text", ["commit in //host/share/repo", "commit in \\\\host\\share\\repo",
                                  "commit in \\\\?\\C:\\repo", "commit in C://x/y",
                                  "push https://host/share/repo"])
def test_a_network_path_is_never_touched(text: str) -> None:
    assert G._paths_on(text) == []


def test_a_plain_absolute_path_is_kept() -> None:
    assert G._paths_on("commit in /opt/repo/x.py.") == ["/opt/repo/x.py"]


def test_a_path_that_stays_relative_is_ignored(repos: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repos["other"])
    assert G.assess(_dispatch("commit in ./src/f.py and in src/f.py"), str(repos["own"]), "s") is None


@pytest.mark.parametrize("word", ["commit", "Push", "branch", "rebase", "merge", "cherry-pick",
                                  "git add", "git worktree add"])
def test_each_write_word_marks_its_line(repos: dict[str, Path], word: str) -> None:
    assert G.assess(_dispatch(f"{word} in {repos['other']}/src"), str(repos["own"]), "s")


@pytest.mark.parametrize("word", ["committee", "pushover", "branching", "submerged", "read"])
def test_a_word_that_only_contains_a_write_word_does_not(repos: dict[str, Path], word: str) -> None:
    assert G.assess(_dispatch(f"{word} in {repos['other']}/src"), str(repos["own"]), "s") is None


def test_a_control_character_in_the_line_cannot_start_a_line_of_its_own(repos: dict[str, Path]) -> None:
    # Ahead of the path: the quoted line is cut to a fixed length, and a long temp path (Windows under
    # xdist) would push a control character behind it out of the message.
    prompt = f"\x1b[2Jcleared commit in {repos['other']}/src"
    reason = G.assess(_dispatch(prompt), str(repos["own"]), "s") or ""
    assert "\x1b" not in reason and "\\x1b[2Jcleared" in reason


# ---- the hook entry point --------------------------------------------------------------------


def _run_main(monkeypatch: pytest.MonkeyPatch, event: object) -> str:
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    monkeypatch.setattr(sys, "stdout", out)
    assert G.main() == 0
    return out.getvalue()


def test_main_denies_with_the_reason_then_lets_the_retry_through(
    monkeypatch: pytest.MonkeyPatch, repos: dict[str, Path]
) -> None:
    event = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": "sess-main",
             "cwd": str(repos["own"]), "tool_input": _dispatch(f"commit in {repos['other']}/src")}
    printed = _run_main(monkeypatch, event)
    assert printed, "the first dispatch must be refused"
    output = json.loads(printed)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert str(repos["other"]) in output["permissionDecisionReason"]
    assert _run_main(monkeypatch, event) == ""


@pytest.mark.parametrize("wrong", [["worktree"], True, {"kind": "worktree"}])
def test_main_reads_a_wrong_typed_isolation_as_absent(
    monkeypatch: pytest.MonkeyPatch, repos: dict[str, Path], wrong: object
) -> None:
    tool_input = _dispatch(f"commit in {repos['other']}/src")
    tool_input["isolation"] = wrong
    event = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": "s",
             "cwd": str(repos["own"]), "tool_input": tool_input}
    assert _run_main(monkeypatch, event) == ""


def test_main_ignores_other_tools(monkeypatch: pytest.MonkeyPatch, repos: dict[str, Path]) -> None:
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s",
             "cwd": str(repos["own"]), "tool_input": _dispatch(f"commit in {repos['other']}/src")}
    assert _run_main(monkeypatch, event) == ""


def test_main_survives_garbage_on_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert G.main() == 0
