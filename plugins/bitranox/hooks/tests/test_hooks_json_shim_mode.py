"""Every hooks.json command registration launches the shim in HOOK mode.

run-python.sh is loud by default (exit 2 when it cannot run the script), which is right for a CLI
caller and wrong for a hook: a registration that forgets `--hook` turns a missing interpreter into
a BLOCKED tool call or turn on every PreToolUse/Stop event instead of a silent skip. Nothing else
would report the omission, so it is pinned here. A registration is either one script or
hook_dispatch.py followed by the scripts of its matcher group; hook_registrations reads both forms
and reports any other command as unreadable. The PreToolUse registration is an mcp_tool handler
instead: it starts no process per call, and the hook server it calls is started by the plugin's
`.mcp.json` through `hooks/hook-server`, which runs the shim in CLI mode on purpose: a server that
cannot start gives each call a non-blocking hook error and the call runs (measured, see the [87]
spike notes), so the loud exit is what names the cause in the MCP log. This test reads JSON only,
so it runs on every platform.
"""

import json

from hook_registrations import registrations, scripts_of, unreadable

ROOT = '"${CLAUDE_PLUGIN_ROOT}/hooks/%s"'
SHIM = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" '


def test_there_are_registrations_to_check():
    assert len(registrations()) > 0
    assert any(reg.dispatched for reg in registrations())
    assert any(not reg.dispatched for reg in registrations())


def test_every_registration_launches_the_shim_in_hook_mode():
    assert unreadable() == []


def test_a_registration_without_hook_mode_is_unreadable():
    """Control: the reader refuses the shape this file exists to catch, in both forms."""
    assert scripts_of(SHIM + "--hook " + ROOT % "a.py") == ["a.py"]
    assert scripts_of(SHIM + ROOT % "a.py") is None
    assert scripts_of(SHIM + ROOT % "hook_dispatch.py" + " " + ROOT % "a.py") is None


def test_the_dispatcher_alone_or_two_bare_scripts_are_unreadable():
    assert scripts_of(SHIM + "--hook " + ROOT % "hook_dispatch.py") is None
    assert scripts_of(SHIM + "--hook " + ROOT % "a.py" + " " + ROOT % "b.py") is None
    dispatched = SHIM + "--hook " + " ".join(ROOT % s for s in ("hook_dispatch.py", "a.py", "b.py"))
    assert scripts_of(dispatched) == ["a.py", "b.py"]


def test_unreadable_names_a_bad_command(tmp_path):
    bad = SHIM + ROOT % "a.py"
    cfg = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": bad}]}]}}
    path = tmp_path / "hooks.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    assert unreadable(path) == [("Stop", bad)]
    assert registrations(path) == []


def test_the_hook_server_launcher_runs_the_shim_on_the_server_module():
    """The one registration without a command: its server's launcher is where the shim is named."""
    from hook_registrations import HOOKS_JSON
    launcher = (HOOKS_JSON.parent / "hook-server").read_text(encoding="utf-8")
    assert 'exec bash "$here/run-python.sh" "$here/hook_server.py"' in launcher
    windows = (HOOKS_JSON.parent / "hook-server.cmd").read_text(encoding="utf-8")
    assert '"%BASH_EXE%" "%HOOKS%run-python.sh" "%HOOKS%hook_server.py"' in windows
