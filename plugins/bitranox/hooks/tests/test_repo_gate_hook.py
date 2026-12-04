"""repo-gate-hook.py passes what repo-gate's hook mode passes, without loading repo-gate.py for it.

The contract is equivalence: on any event, the thin entry answers exactly what repo-gate.py
itself answers (exit code, stdout, stderr), and it loads repo-gate.py only for an event the gate
goes on to check. The second half is the reason the file exists (a Bash call's hooks spent 368 ms
on the Windows VM loading the gate to answer "not a commit"), so it is pinned by asking the
running process which modules it imported.
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import shell_text

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "repo-gate-hook.py"
GATE = HOOKS_DIR / "repo-gate.py"

# Run the entry under runpy as Claude Code's launcher would, then report the modules it imported.
_PROBE = """
import io, runpy, sys
sys.stdin = io.StringIO(sys.argv[2])
sys.argv = [sys.argv[1]]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
    code = 0
except SystemExit as exc:
    code = exc.code
sys.stdout.write("\\nPROBE %s %s %s\\n" % (code, "repo_gate" in sys.modules, "harness_checks" in sys.modules))
"""


def _event(command, tool="Bash", cwd=None):
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd or os.getcwd(),
                       "tool_input": {"command": command}})


def _probe(text, cwd):
    proc = subprocess.run([sys.executable, "-c", _PROBE, str(HOOK), text], capture_output=True, text=True,
                          cwd=cwd, check=False, timeout=120, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    code, gate_loaded, gate_helpers_loaded = proc.stdout.rsplit("PROBE ", 1)[1].split()
    return int(code), gate_loaded == "True", gate_helpers_loaded == "True"


@pytest.mark.parametrize("command", ["ls -la", "git status", "git log --oneline -5", "echo git commit"])
def test_a_command_that_cannot_commit_or_push_passes_without_loading_the_gate(tmp_path, command):
    assert _probe(_event(command, cwd=str(tmp_path)), tmp_path) == (0, False, False)


@pytest.mark.parametrize("text", ["", "not json", "[]", "null", '{"tool_input": "x"}'])
def test_input_repo_gate_would_pass_unread_passes_without_loading_the_gate(tmp_path, text):
    assert _probe(text, tmp_path) == (0, False, False)


def test_a_commit_loads_the_gate(tmp_path):
    _code, gate_loaded, gate_helpers_loaded = _probe(_event("git commit -m x", cwd=str(tmp_path)), tmp_path)
    assert gate_loaded and gate_helpers_loaded


def _answer(script, text, cwd):
    proc = subprocess.run([sys.executable, str(script)], input=text, capture_output=True, text=True,
                          cwd=cwd, check=False, timeout=120, encoding="utf-8")
    return proc.returncode, proc.stdout, proc.stderr


@pytest.mark.parametrize("command,tool", [
    ("ls -la", "Bash"),
    ("git commit -m x", "Bash"),
    ("git push origin HEAD", "Bash"),
    ("cd sub && git commit -am x", "Bash"),
    ("git push", "PowerShell"),
    ("gh pr create --fill", "Bash"),
])
def test_it_answers_exactly_what_repo_gate_answers(tmp_path, command, tool):
    text = _event(command, tool, cwd=str(tmp_path))
    assert _answer(HOOK, text, tmp_path) == _answer(GATE, text, tmp_path)


def test_its_predicate_is_the_one_repo_gate_runs_first():
    spec = importlib.util.spec_from_file_location("repo_gate_for_test", GATE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        assert module.is_gated_command is shell_text.is_gated_command
    finally:
        sys.modules.pop(spec.name, None)


_REPO_ROOT = HOOKS_DIR.parents[2]


# The gate refuses only inside a checkout of this repo; a plugin copied elsewhere (an extracted
# tarball on a test VM) passes every command, so there the test would fail for its setup.
@pytest.mark.skipif(not (_REPO_ROOT / ".git").exists(), reason="needs a git checkout of this repo")
def test_a_commit_the_gate_refuses_is_refused_with_the_gates_own_answer():
    """Liveness for the equivalence above: outside this repo a gated command passes in both."""
    root = _REPO_ROOT
    text = _event("git rm -q no-such-file && git commit -m x", cwd=str(root))
    gate = _answer(GATE, text, root)
    assert gate[0] == 2 and "git rm" in gate[2], gate
    assert _answer(HOOK, text, root) == gate
