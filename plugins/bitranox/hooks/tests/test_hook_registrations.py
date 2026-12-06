"""hook_registrations expands hooks.json into one row per (event, matcher, script).

The readers in this test suite ask it which scripts run where, so a dispatcher group must expand to
every script it runs, and a command in neither known form must yield no row rather than a guess.
"""

import json

from hook_registrations import (
    DISPATCHER,
    HOOK_SERVER,
    HOOKS_JSON,
    McpToolHook,
    Registration,
    dispatch_groups,
    mcp_tool_hooks,
    registrations,
    unreadable,
)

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
    assert all(r.script != DISPATCHER for r in rows)
    from hook_registrations import HOOKS_JSON
    assert all((HOOKS_JSON.parent / r.script).is_file() for r in rows)


def test_a_when_filter_is_the_rows_effective_matcher(tmp_path):
    command = (SHIM + ROOT % DISPATCHER + ' "--when=Edit|Write" ' + ROOT % "a.py" + " " + ROOT % "b.py")
    path = _write(tmp_path, {"PreToolUse": [{"matcher": "Bash|Edit|Write", "hooks": [{"type": "command",
                                                                                       "command": command}]}]})
    assert registrations(path) == [
        Registration("PreToolUse", "Edit|Write", "a.py", True),
        Registration("PreToolUse", "Bash|Edit|Write", "b.py", True),
    ]
    [group] = dispatch_groups(path)
    assert group.argv == ["--when=Edit|Write", "a.py", "b.py"]
    assert unreadable(path) == []


def test_a_when_filter_on_a_single_script_registration_is_unreadable(tmp_path):
    command = SHIM + '"--when=Bash" ' + ROOT % "a.py"
    path = _write(tmp_path, {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]})
    assert registrations(path) == []
    assert unreadable(path) == [("PreToolUse", command)]


def _by_event(event):
    return {"type": "command", "command": SHIM + ROOT % DISPATCHER + f' "--event={event}"'}


def test_an_event_command_reads_its_list_from_the_dispatch_json_beside_it(tmp_path):
    path = _write(tmp_path, {"PreToolUse": [{"matcher": "Bash|Edit", "hooks": [_by_event("PreToolUse")]}]})
    (tmp_path / "dispatch.json").write_text(json.dumps(
        {"PreToolUse": [{"script": "a.py", "when": "Edit"}, {"script": "b.py"}]}), encoding="utf-8")
    assert registrations(path) == [
        Registration("PreToolUse", "Edit", "a.py", True),
        Registration("PreToolUse", "Bash|Edit", "b.py", True),
    ]
    [group] = dispatch_groups(path)
    assert group.scripts == (("a.py", "Edit"), ("b.py", ""))
    assert group.command_args == ("--event=PreToolUse",)
    assert unreadable(path) == []


def test_an_event_command_without_a_usable_list_is_unreadable(tmp_path):
    hooks = {"Stop": [{"hooks": [_by_event("Stop")]}],
             "UserPromptSubmit": [{"hooks": [_by_event("Stop")]}]}
    path = _write(tmp_path, hooks)
    commands = [("Stop", _by_event("Stop")["command"]), ("UserPromptSubmit", _by_event("Stop")["command"])]
    assert unreadable(path) == commands  # no dispatch.json at all
    (tmp_path / "dispatch.json").write_text(json.dumps({"Stop": [{"script": "a.py"}]}), encoding="utf-8")
    # The list is read, but a command registered under another event than it names is still refused.
    assert unreadable(path) == commands[1:]
    assert registrations(path) == [Registration("Stop", "", "a.py", True)]


def _mcp(server="plugin:bitranox:hooks", tool="pretooluse"):
    return {"type": "mcp_tool", "server": server, "tool": tool, "input": {"tool_name": "${tool_name}"}}


def test_mcp_tool_hooks_lists_each_mcp_tool_handler_with_its_group_matcher(tmp_path):
    path = _write(tmp_path, {
        "PreToolUse": [{"matcher": "Bash|Edit", "hooks": [_mcp(), _handler("a.py")]},
                       {"matcher": "Task", "hooks": [_mcp("plugin:other:srv", "check")]}],
        "Stop": [{"hooks": [_handler("d.py")]}],
    })
    assert mcp_tool_hooks(path) == [
        McpToolHook("PreToolUse", "Bash|Edit", "plugin:bitranox:hooks", "pretooluse"),
        McpToolHook("PreToolUse", "Task", "plugin:other:srv", "check"),
    ]


def test_an_mcp_tool_handler_without_a_server_or_tool_name_yields_no_row(tmp_path):
    broken = [{"type": "mcp_tool", "tool": "pretooluse"}, {"type": "mcp_tool", "server": "s", "tool": 7}]
    path = _write(tmp_path, {"PreToolUse": [{"matcher": "Bash", "hooks": broken}]})
    assert mcp_tool_hooks(path) == []


def test_an_mcp_tool_hook_matches_tool_names_the_way_claude_code_reads_its_matcher():
    def hook(matcher):
        return McpToolHook("PreToolUse", matcher, "s", "t")
    assert hook("Bash|Edit").matches("Edit") and not hook("Bash|Edit").matches("NotebookEdit")
    assert hook("").matches("Read") and hook("*").matches("Read")
    # A character outside letters, digits, `_`, `-`, space, `,` and `|` makes it an unanchored regex.
    assert hook("Edit.*").matches("NotebookEdit") and not hook("Edit.*").matches("Bash")
    assert not hook("Edit(").matches("Edit(")  # an invalid regex matches nothing


def _both_forms(tmp_path, event, matcher):
    """The same registration twice: as the hook_dispatch.py `--event=` command and as the hook server's mcp_tool."""
    dispatch = {event: [{"script": "a.py", "when": "Edit"}, {"script": "b.py"}]}
    paths = []
    for name, handler in (("command", _by_event(event)), ("mcp", _mcp())):
        (tmp_path / name).mkdir()
        (tmp_path / name / "dispatch.json").write_text(json.dumps(dispatch), encoding="utf-8")
        paths.append(_write(tmp_path / name, {event: [{"matcher": matcher, "hooks": [handler]}]}))
    return paths


def test_the_hook_server_mcp_tool_handler_expands_like_the_event_command_it_replaces(tmp_path):
    command, mcp = _both_forms(tmp_path, "PreToolUse", "Bash|Edit")
    assert registrations(mcp) == registrations(command) == [
        Registration("PreToolUse", "Edit", "a.py", True),
        Registration("PreToolUse", "Bash|Edit", "b.py", True),
    ]
    assert dispatch_groups(mcp) == dispatch_groups(command)
    assert dispatch_groups(mcp)[0].command_args == ("--event=PreToolUse",)
    assert unreadable(mcp) == []


def test_an_mcp_tool_handler_the_hook_server_does_not_serve_is_reported_unreadable(tmp_path):
    path = _write(tmp_path, {"PreToolUse": [{"matcher": "Bash", "hooks": [
        _mcp("plugin:other:srv", "check"), _mcp(tool="other_tool"), _handler("ok.py")]}]})
    (tmp_path / "dispatch.json").write_text(json.dumps({"PreToolUse": [{"script": "a.py"}]}), encoding="utf-8")
    assert [r.script for r in registrations(path)] == ["ok.py"]
    assert dispatch_groups(path) == []
    assert unreadable(path) == [("PreToolUse", "mcp_tool plugin:other:srv/check"),
                                ("PreToolUse", "mcp_tool plugin:bitranox:hooks/other_tool")]


def test_a_hook_server_handler_without_a_usable_dispatch_list_is_unreadable(tmp_path):
    path = _write(tmp_path, {"PreToolUse": [{"matcher": "Bash", "hooks": [_mcp()]}]})
    assert registrations(path) == []
    assert unreadable(path) == [("PreToolUse", "mcp_tool plugin:bitranox:hooks/pretooluse")]


def test_the_real_pretooluse_rows_are_the_dispatch_json_list_whichever_handler_form_runs_it():
    from hook_dispatch import listed_scripts
    from hook_registrations import DISPATCH_JSON
    rows = [r for r in registrations() if r.event == "PreToolUse"]
    assert len(rows) == len(listed_scripts("PreToolUse", DISPATCH_JSON))
    assert all(r.dispatched for r in rows)


_PLUGIN = HOOKS_JSON.parent.parent
# The matcher the hook_dispatch.py `--event=PreToolUse` command handler had: the switch to the
# hook server changes the handler, never which tool calls are checked.
_PRETOOLUSE_MATCHER = ("Bash|PowerShell|Task|Agent|SendMessage|AskUserQuestion|EnterWorktree|"
                       "Edit|Write|MultiEdit|NotebookEdit|Skill|Monitor")


def test_hooks_json_runs_pretooluse_through_the_hook_server_with_every_input_field():
    from hook_server import INPUT_FIELDS, TOOL_NAME
    (group,) = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    assert group["matcher"] == _PRETOOLUSE_MATCHER
    (handler,) = group["hooks"]
    # No onFailure and no timeout: a failed or unconnected server is a non-blocking error.
    assert handler == {"type": "mcp_tool", "server": HOOK_SERVER, "tool": TOOL_NAME,
                       "input": {name: "${%s}" % name for name in INPUT_FIELDS}}
    assert list(handler["input"]) == list(INPUT_FIELDS)


def test_the_hook_server_name_is_the_plugin_name_and_its_mcp_json_server_key():
    plugin = json.loads((_PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["name"]
    servers = json.loads((_PLUGIN / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert list(servers) == ["hooks"]
    assert HOOK_SERVER == f"plugin:{plugin}:hooks"
    # No extension: cmd.exe finds hook-server.cmd through PATHEXT on Windows, the sh script runs elsewhere.
    assert servers["hooks"] == {"command": "${CLAUDE_PLUGIN_ROOT}/hooks/hook-server"}
    assert (HOOKS_JSON.parent / "hook-server").is_file() and (HOOKS_JSON.parent / "hook-server.cmd").is_file()
