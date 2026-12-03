"""hook_registrations expands hooks.json into one row per (event, matcher, script).

The readers in this test suite ask it which scripts run where, so a dispatcher group must expand to
every script it runs, and a command in neither known form must yield no row rather than a guess.
"""

import json

from hook_registrations import DISPATCHER, Registration, registrations, unreadable

ROOT = '"${CLAUDE_PLUGIN_ROOT}/hooks/%s"'
SHIM = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" --hook '


def _write(tmp_path, hooks):
    path = tmp_path / "hooks.json"
    path.write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    return path


def _handler(*scripts):
    return {"type": "command", "command": SHIM + " ".join(ROOT % s for s in scripts)}


def test_both_forms_expand_in_file_order(tmp_path):
    path = _write(tmp_path, {
        "PreToolUse": [{"matcher": "Bash|PowerShell", "hooks": [_handler(DISPATCHER, "a.py", "b.py")]},
                       {"matcher": "Task", "hooks": [_handler("c.py")]}],
        "Stop": [{"hooks": [_handler("d.py")]}],
    })
    assert registrations(path) == [
        Registration("PreToolUse", "Bash|PowerShell", "a.py", True),
        Registration("PreToolUse", "Bash|PowerShell", "b.py", True),
        Registration("PreToolUse", "Task", "c.py", False),
        Registration("Stop", "", "d.py", False),
    ]
    assert unreadable(path) == []


def test_tools_reads_a_plain_matcher_and_is_empty_for_every_tool():
    assert Registration("PreToolUse", "Bash|PowerShell", "a.py", True).tools == {"Bash", "PowerShell"}
    assert Registration("Stop", "", "a.py", False).tools == frozenset()
    assert Registration("PreToolUse", "*", "a.py", False).tools == frozenset()


def test_a_command_in_neither_form_yields_no_row_and_is_reported(tmp_path):
    odd = "python3 somewhere/x.py"
    path = _write(tmp_path, {"Stop": [{"hooks": [{"type": "command", "command": odd}, _handler("ok.py")]}]})
    assert [r.script for r in registrations(path)] == ["ok.py"]
    assert unreadable(path) == [("Stop", odd)]


def test_the_real_hooks_json_registers_existing_scripts_only():
    rows = registrations()
    assert len(rows) >= 60
    assert all(not r.script == DISPATCHER for r in rows)
    from hook_registrations import HOOKS_JSON
    assert all((HOOKS_JSON.parent / r.script).is_file() for r in rows)
