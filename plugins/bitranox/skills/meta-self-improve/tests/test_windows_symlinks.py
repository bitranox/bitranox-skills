"""windows_symlinks.py: the symlink right is probed for real, and Developer Mode is turned on only
where it is missing. The elevation itself is faked: a test must never open a UAC prompt."""
import os
import sys
from pathlib import Path

import pytest
import windows_symlinks as ws


class Machine:
    """A fake PC: `allowed` is what the probe sees, `grants` what a confirmed prompt changes."""

    def __init__(self, *, allowed, grants=True, code=0):
        self.allowed, self.grants, self.code, self.prompts = allowed, grants, code, 0

    def probe(self):
        return self.allowed

    def elevate(self):
        self.prompts += 1
        if self.code == 0 and self.grants:
            self.allowed = True
        return self.code


def _ensure(pc, platform="win32"):
    return ws.ensure(platform=platform, probe=pc.probe, elevate=pc.elevate)


def test_the_probe_agrees_with_a_direct_symlink(tmp_path):
    try:
        os.symlink(tmp_path / "target", tmp_path / "direct")
        direct = True
    except OSError:
        direct = False
    assert ws.can_symlink() is direct


def test_the_probe_reports_a_refused_symlink(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise OSError(22, "privilege not held", None, 1314)
    monkeypatch.setattr(ws.os, "symlink", refuse)
    assert ws.can_symlink() is False


def test_a_pc_that_allows_symlinks_is_never_prompted(capsys):
    pc = Machine(allowed=True)
    assert _ensure(pc) == 0
    assert pc.prompts == 0
    assert capsys.readouterr() == ("", "")


def test_the_missing_right_is_granted_by_one_prompt_announced_before_it_opens(capsys):
    pc = Machine(allowed=False)
    said_first = []
    real = pc.elevate
    pc.elevate = lambda: (said_first.append(capsys.readouterr().err), real())[1]
    assert _ensure(pc) == 0
    assert pc.prompts == 1
    assert "Developer Mode" in said_first[0] and "confirm" in said_first[0]


@pytest.mark.parametrize("pc", [
    Machine(allowed=False, code=1),
    Machine(allowed=False, grants=False),
], ids=["prompt-declined", "policy-overrides-the-setting"])
def test_a_right_that_is_still_missing_is_exit_1_with_the_manual_way(pc, capsys):
    assert _ensure(pc) == 1
    assert pc.prompts == 1
    assert "ms-settings:developers" in capsys.readouterr().err


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_other_systems_are_left_alone(platform):
    pc = Machine(allowed=False)
    assert _ensure(pc, platform) == 0
    assert pc.prompts == 0


def test_the_elevated_command_sets_exactly_the_developer_mode_value():
    argv = ws.elevation_argv("C:\\Windows")
    assert argv[0] == "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
    script = argv[-1]
    assert "-Verb RunAs" in script and "'C:\\Windows\\System32\\reg.exe'" in script
    assert ws.KEY in script and "/v AllowDevelopmentWithoutDevLicense /t REG_DWORD /d 1 /f" in script


@pytest.mark.parametrize(("allowed", "code"), [(True, 0), (False, 1)])
def test_check_only_reports(monkeypatch, allowed, code):
    pc = Machine(allowed=allowed)
    monkeypatch.setattr(ws, "can_symlink", pc.probe)
    monkeypatch.setattr(ws, "elevate", pc.elevate)
    monkeypatch.setattr(sys, "platform", "win32")
    assert ws.main(["check"]) == code
    assert pc.prompts == 0


def test_the_pre_push_hook_ensures_the_right_before_the_gate_runs():
    root = Path(__file__).resolve().parents[5]
    hook = root / "githooks" / "pre-push"
    if not hook.is_file():
        pytest.skip("an installed plugin ships no githooks/")
    text = hook.read_text(encoding="utf-8")
    assert text.index("windows_symlinks.py") < text.index("exec uv run")
