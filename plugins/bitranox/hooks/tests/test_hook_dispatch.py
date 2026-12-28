"""hook_dispatch runs a matcher group's scripts in one process and answers as they would have.

Three layers, cheapest first: `merge_runs` (how per-script answers become the group's answer),
`run_script` (one script runs as if it were its own process), and an end-to-end comparison that
runs every dispatcher group hooks.json registers, once through the dispatcher and once as separate
processes, on a few real-shaped events.
"""

import concurrent.futures as cf
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import hook_dispatch as D
import pytest
from hook_dispatch import HookRun, merge_runs, run_script
from hook_registrations import dispatch_groups, registrations

HOOKS_DIR = Path(__file__).resolve().parent.parent


def _json(answer):
    assert answer.rc == 0
    return json.loads(answer.stdout)


# --- merge_runs -------------------------------------------------------------------------------


def test_silent_scripts_give_an_empty_answer():
    assert merge_runs("PreToolUse", [HookRun("a.py", 0, "", ""), HookRun("b.py", 0, "", "")]) == D.Answer(0, "", "")


def test_an_exit_2_on_pretooluse_becomes_a_json_deny_with_the_stderr_as_reason():
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 0, "", ""), HookRun("b.py", 2, "", "no: why\n")]))
    assert out == {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                          "permissionDecisionReason": "[bitranox: b.py] no: why"}}


def test_two_blocking_scripts_both_give_their_reason():
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 2, "", "first"), HookRun("b.py", 2, "", "second")]))
    assert out["hookSpecificOutput"]["permissionDecisionReason"] == (
        "[bitranox: a.py] first\n\n[bitranox: b.py] second")


def test_a_blocking_scripts_own_json_reason_wins_over_its_stderr():
    deny = json.dumps({"hookSpecificOutput": {"permissionDecision": "deny", "permissionDecisionReason": "json"}})
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 2, deny, "stderr")]))
    assert out["hookSpecificOutput"]["permissionDecisionReason"] == "[bitranox: a.py] json"


def test_an_exit_2_blocks_even_when_its_json_allows_and_its_context_is_kept():
    """Claude Code reads JSON on exit 2, but no permissionDecision overrides the block."""
    allow = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                               "permissionDecisionReason": "fine", "additionalContext": "ctx"}})
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 2, allow, "refused")]))
    assert out == {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "ctx",
                                          "permissionDecision": "deny",
                                          "permissionDecisionReason": "[bitranox: a.py] refused"}}


def _decision(name, reason):
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": name,
                                              "permissionDecisionReason": reason}})


@pytest.mark.parametrize("decisions,expected", [
    (["allow", "ask"], "ask"), (["ask", "deny", "allow"], "deny"), (["allow"], "allow")])
def test_the_most_restrictive_permission_decision_wins_with_only_its_reasons(decisions, expected):
    runs = [HookRun(f"{d}.py", 0, _decision(d, f"because {d}"), "") for d in decisions]
    specific = _json(merge_runs("PreToolUse", runs))["hookSpecificOutput"]
    assert specific["permissionDecision"] == expected
    label = f"[bitranox: {expected}.py] " if expected == "deny" else ""
    assert specific["permissionDecisionReason"] == f"{label}because {expected}"


def test_additional_context_is_joined_in_script_order():
    ctx = [json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": t}})
           for t in ("one", "two")]
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 0, ctx[0], ""), HookRun("b.py", 0, ctx[1], "")]))
    assert out["hookSpecificOutput"]["additionalContext"] == "one\n\ntwo"


def _updated(name, value):
    return HookRun(name, 0, json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "updatedToolOutput": value}}), "")


@pytest.mark.parametrize("value", [{"stdout": "x", "stderr": ""}, "text", ""])
def test_an_updated_tool_output_is_passed_on(value):
    out = _json(merge_runs("PostToolUse", [HookRun("a.py", 0, "", ""), _updated("b.py", value)]))
    assert out == {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": value}}


def test_the_first_updated_tool_output_wins_and_the_dropped_one_is_named():
    out = _json(merge_runs("PostToolUse", [_updated("a.py", "one"), _updated("b.py", "two")]))
    assert out["hookSpecificOutput"]["updatedToolOutput"] == "one"
    assert "b.py" in out["systemMessage"] and "a.py" in out["systemMessage"]


def test_the_redaction_is_the_first_script_after_a_tool_call():
    listed = json.loads((D.DISPATCH_LIST).read_text(encoding="utf-8"))["PostToolUse"]
    assert listed[0]["script"] == "redact-command-output.py"


@pytest.mark.parametrize("event", ["PostToolUse", "Stop", "UserPromptSubmit"])
def test_an_exit_2_on_a_top_level_decision_event_becomes_decision_block(event):
    out = _json(merge_runs(event, [HookRun("a.py", 2, "", "stop that")]))
    assert out == {"decision": "block", "reason": "[bitranox: a.py] stop that"}


def test_an_exit_2_on_an_event_without_a_json_block_keeps_exit_2():
    answer = merge_runs("SessionStart", [HookRun("a.py", 0, "", ""), HookRun("b.py", 2, "", "broken")])
    assert (answer.rc, answer.stdout, answer.stderr) == (2, "", "[bitranox: b.py] broken\n")


@pytest.mark.parametrize("event,run,path", [
    ("PreToolUse", HookRun("guard.py", 2, "", "refused\n"), ("hookSpecificOutput", "permissionDecisionReason")),
    ("PreToolUse", HookRun("guard.py", 0, _decision("deny", "refused"), ""),
     ("hookSpecificOutput", "permissionDecisionReason")),
    ("PostToolUse", HookRun("guard.py", 2, "", "refused\n"), ("reason",)),
    ("PostToolUse", HookRun("guard.py", 0, json.dumps({"decision": "block", "reason": "refused"}), ""), ("reason",)),
])
def test_a_refusal_is_headed_with_the_script_that_made_it(event, run, path):
    """Run alone, a script's exit-2 message was headed with its command line; merged, it needs the name."""
    out = _json(merge_runs(event, [HookRun("quiet.py", 0, "", ""), run]))
    for key in path:
        out = out[key]
    assert out == "[bitranox: guard.py] refused"


def test_an_allow_or_ask_reason_carries_no_label():
    specific = _json(merge_runs("PreToolUse", [HookRun("a.py", 0, _decision("ask", "check"), "")]))["hookSpecificOutput"]
    assert specific["permissionDecisionReason"] == "check"


def test_plain_stdout_is_context_only_where_claude_code_reads_it_as_context():
    start = _json(merge_runs("SessionStart", [HookRun("a.py", 0, "hello\n", "")]))
    assert start["hookSpecificOutput"]["additionalContext"] == "hello"
    pre = merge_runs("PreToolUse", [HookRun("a.py", 0, "hello\n", "")])
    assert pre.stdout == ""
    assert "hello" in pre.stderr


def test_a_failing_script_without_json_is_named_in_system_message():
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 1, "", "\nTraceback (most recent call last):\n  x\n")]))
    assert out == {"systemMessage": "bitranox hook a.py failed (exit 1): Traceback (most recent call last):"}


def test_a_failing_script_with_json_is_read_as_its_json():
    ctx = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "note"}})
    out = _json(merge_runs("PreToolUse", [HookRun("a.py", 1, ctx, "")]))
    assert out == {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "note"}}


def test_continue_false_stop_reason_and_suppress_output_are_kept():
    data = json.dumps({"continue": False, "stopReason": "halt", "suppressOutput": True, "systemMessage": "m"})
    out = _json(merge_runs("Stop", [HookRun("a.py", 0, data, "")]))
    assert out == {"systemMessage": "m", "continue": False, "stopReason": "halt", "suppressOutput": True}


def test_stderr_of_a_script_that_did_not_block_goes_to_stderr_only():
    answer = merge_runs("PreToolUse", [HookRun("a.py", 0, "", "debug line\n")])
    assert answer.stdout == ""
    assert answer.stderr == "[a.py rc=0] debug line\n"


# --- run_script -------------------------------------------------------------------------------


def _nl(text):
    """Captured text with Windows line ends folded: a text stream writes os.linesep, as a process does."""
    return text.replace("\r\n", "\n")


def _script(tmp_path, body, name="s.py"):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def test_a_script_reads_stdin_and_its_exit_code_and_output_are_captured(tmp_path):
    path = _script(tmp_path, (
        "import sys\n"
        "data = sys.stdin.buffer.read()\n"
        "print(__name__, sys.argv[0] == __file__, data.decode())\n"
        "sys.stderr.write('err\\n')\n"
        "raise SystemExit(2)\n"))
    run = run_script(path, "\u00fc-payload".encode())
    assert (run.script, run.rc, _nl(run.stdout), _nl(run.stderr)) == ("s.py", 2, "__main__ True \u00fc-payload\n", "err\n")


@pytest.mark.parametrize("code,rc,stderr", [(None, 0, ""), (0, 0, ""), (3, 3, ""), ("bye", 1, "bye\n")])
def test_system_exit_maps_to_the_code_an_interpreter_would_exit_with(tmp_path, code, rc, stderr):
    run = run_script(_script(tmp_path, f"raise SystemExit({code!r})\n"), b"")
    assert (run.rc, _nl(run.stderr)) == (rc, stderr)


def test_an_exception_is_the_scripts_own_failure_and_the_streams_come_back(tmp_path):
    before = (sys.stdin, sys.stdout, sys.stderr, list(sys.argv))
    run = run_script(_script(tmp_path, "print('partial')\nraise ValueError('boom')\n"), b"")
    assert run.rc == 1
    assert _nl(run.stdout) == "partial\n"
    assert "ValueError: boom" in run.stderr
    assert (sys.stdin, sys.stdout, sys.stderr, list(sys.argv)) == before


def test_cwd_and_environment_changes_do_not_reach_the_next_script(tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    cwd = os.getcwd()
    try:
        run_script(_script(tmp_path, (
            "import os\n"
            f"os.chdir({str(other)!r})\n"
            "os.environ['BITRANOX_DISPATCH_TEST_LEAK'] = '1'\n")), b"")
        assert os.getcwd() == cwd
        assert "BITRANOX_DISPATCH_TEST_LEAK" not in os.environ
        seen = run_script(_script(tmp_path, "import os\nprint(os.environ.get('BITRANOX_DISPATCH_TEST_LEAK'))\n",
                                  "t.py"), b"")
        assert _nl(seen.stdout) == "None\n"
    finally:
        os.environ.pop("BITRANOX_DISPATCH_TEST_LEAK", None)
        os.chdir(cwd)


def test_keyboard_interrupt_is_not_swallowed_and_the_streams_still_come_back(tmp_path):
    before = (sys.stdin, sys.stdout, sys.stderr)
    with pytest.raises(KeyboardInterrupt):
        run_script(_script(tmp_path, "raise KeyboardInterrupt\n"), b"")
    assert (sys.stdin, sys.stdout, sys.stderr) == before


# --- main, as Claude Code starts it ----------------------------------------------------------


def _dispatch(args, payload, env=None, cwd=None):
    return subprocess.run([sys.executable, str(HOOKS_DIR / "hook_dispatch.py"), *args], input=payload,
                          capture_output=True, env=env, cwd=cwd, check=False, timeout=120)


def test_only_a_script_in_the_hooks_dir_runs(tmp_path):
    marker = tmp_path / "ran"
    evil = _script(tmp_path, f"open({str(marker)!r}, 'w').close()\n", "evil-outside.py")
    payload = json.dumps({"hook_event_name": "PreToolUse"}).encode()
    proc = _dispatch([str(evil)], payload)
    assert proc.returncode == 0
    assert not marker.exists()
    message = json.loads(proc.stdout)["systemMessage"]
    assert "evil-outside.py" in message and "script not found" in message


def _write_list(tmp_path, content):
    path = tmp_path / "dispatch.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def test_listed_scripts_reads_the_events_entries_in_order(tmp_path):
    path = _write_list(tmp_path, {"PreToolUse": [{"script": "a.py", "when": "Bash"}, {"script": "b.py"}]})
    assert D.listed_scripts("PreToolUse", path) == [("a.py", "Bash"), ("b.py", "")]


@pytest.mark.parametrize("content,event,expected", [
    (None, "PreToolUse", "cannot read"),
    ("{not json", "PreToolUse", "cannot read"),
    ([], "PreToolUse", "lists no scripts"),
    ({"Stop": [{"script": "a.py"}]}, "PreToolUse", "lists no scripts"),
    ({"PreToolUse": []}, "PreToolUse", "lists no scripts"),
    ({"PreToolUse": ["a.py"]}, "PreToolUse", "malformed"),
    ({"PreToolUse": [{"when": "Bash"}]}, "PreToolUse", "malformed"),
    ({"PreToolUse": [{"script": ""}]}, "PreToolUse", "malformed"),
    ({"PreToolUse": [{"script": "a.py", "when": ""}]}, "PreToolUse", "malformed"),
    ({"PreToolUse": [{"script": "a.py", "matcher": "Bash"}]}, "PreToolUse", "malformed"),
])
def test_an_unreadable_list_is_refused_with_its_reason(tmp_path, content, event, expected):
    path = tmp_path / "dispatch.json" if content is None else _write_list(tmp_path, content)
    with pytest.raises(ValueError, match=expected):
        D.listed_scripts(event, path)


def _copied_dispatcher(tmp_path, listed, marker):
    """hook_dispatch.py beside its own dispatch.json and a script that leaves a marker when it runs."""
    (tmp_path / "hook_dispatch.py").write_bytes((HOOKS_DIR / "hook_dispatch.py").read_bytes())
    (tmp_path / "leave-marker.py").write_text(f"open({str(marker)!r}, 'w').close()\n", encoding="utf-8")
    if listed is not None:
        _write_list(tmp_path, listed)
    return tmp_path / "hook_dispatch.py"


@pytest.mark.parametrize("listed,args,event,expected", [
    (None, ["--event=Stop"], "Stop", "cannot read dispatch.json"),
    ({"PreToolUse": [{"script": "leave-marker.py"}]}, ["--event=Stop"], "Stop", "lists no scripts for Stop"),
    ({"Stop": [{"script": "leave-marker.py", "if": "x"}]}, ["--event=Stop"], "Stop", "malformed entry"),
    ({"Stop": [{"script": "leave-marker.py"}]}, ["--event=Stop"], "UserPromptSubmit",
     "registered for Stop, called on UserPromptSubmit"),
    ({"Stop": [{"script": "leave-marker.py"}]}, ["--event=Stop", "leave-marker.py"], "Stop",
     "--event takes no other arguments"),
])
def test_an_unusable_list_runs_nothing_and_says_so(tmp_path, listed, args, event, expected):
    marker = tmp_path / "ran"
    (tmp_path / "hooks").mkdir()
    dispatcher = _copied_dispatcher(tmp_path / "hooks", listed, marker)
    proc = subprocess.run([sys.executable, str(dispatcher), *args],
                          input=json.dumps({"hook_event_name": event}).encode(),
                          capture_output=True, check=False, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert not marker.exists()
    assert proc.stdout.strip(), "no answer at all: the unusable list was passed over silently"
    message = json.loads(proc.stdout)["systemMessage"]
    assert "hook_dispatch" in message and expected in message, message


def test_a_listed_script_runs_through_the_event_argument(tmp_path):
    """Liveness for the refusals above: the same copied dispatcher runs a script its list names."""
    marker = tmp_path / "ran"
    (tmp_path / "hooks").mkdir()
    dispatcher = _copied_dispatcher(tmp_path / "hooks", {"Stop": [{"script": "leave-marker.py"}]}, marker)
    proc = subprocess.run([sys.executable, str(dispatcher), "--event=Stop"],
                          input=json.dumps({"hook_event_name": "Stop"}).encode(),
                          capture_output=True, check=False, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert marker.exists()
    assert proc.stdout == b""


def test_report_mode_prints_each_scripts_result(tmp_path):
    payload = json.dumps({"hook_event_name": "PreToolUse"}).encode()
    proc = _dispatch(["no-such-hook.py"], payload, env=dict(os.environ, BITRANOX_DISPATCH_REPORT="1"))
    assert proc.returncode == 0
    [row] = json.loads(proc.stdout)
    assert (row["script"], row["rc"]) == ("no-such-hook.py", 1)



# --- loading a script from its bytecode ----------------------------------------------------


def test_a_script_loads_from_its_bytecode(tmp_path, monkeypatch):
    """The first run writes the script's .pyc; a later run executes it without compiling the source.

    runpy.run_path compiled the source on every call: 97 ms for repo-gate.py on the Windows VM,
    3.5 ms from its .pyc.
    """
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    path = _script(tmp_path, "print('ran')\n")
    assert run_script(path, b"").rc == 0
    assert Path(importlib.util.cache_from_source(str(path))).is_file()

    def no_compiling(*_args, **_kwargs):
        raise AssertionError("compiled the source although its bytecode was current")

    monkeypatch.setattr(importlib.machinery.SourceFileLoader, "source_to_code", no_compiling)
    run = run_script(path, b"")
    assert (run.rc, _nl(run.stdout)) == (0, "ran\n"), run.stderr


def test_a_script_runs_as_main_and_the_dispatchers_main_comes_back(tmp_path):
    path = _script(tmp_path, (
        "import dataclasses, sys\n"
        "@dataclasses.dataclass\n"
        "class Row:\n"
        "    x: int\n"
        "print(__name__, Row(1).x, sys.modules['__main__'].__dict__ is globals(), __spec__)\n"))
    before = sys.modules.get("__main__")
    run = run_script(path, b"")
    assert (run.rc, _nl(run.stdout)) == (0, "__main__ 1 True None\n"), run.stderr
    assert sys.modules.get("__main__") is before


def test_a_syntax_error_is_the_scripts_own_failure(tmp_path):
    run = run_script(_script(tmp_path, "def broken(:\n"), b"")
    assert run.rc == 1
    assert "SyntaxError" in run.stderr


# --- --when=A|B: a script that runs only on some tools, sources or triggers -----------------


@pytest.mark.parametrize("event,field_name", [
    ("PreToolUse", "tool_name"), ("PostToolUse", "tool_name"), ("PostToolUseFailure", "tool_name"),
    ("PermissionRequest", "tool_name"), ("SessionStart", "source"), ("PreCompact", "trigger"),
    ("PostCompact", "trigger"),
])
def test_when_matches_the_events_match_field_exactly(event, field_name):
    assert D.when_matches("Bash|Edit", event, {field_name: "Edit"})
    assert not D.when_matches("Bash|Edit", event, {field_name: "NotebookEdit"})
    assert not D.when_matches("Bash|Edit", event, {field_name: "Bas"})
    assert not D.when_matches("Bash|Edit", event, {})
    assert not D.when_matches("Bash|Edit", event, None)


@pytest.mark.parametrize("when", ["", "Bash.*", "Bash||Edit", "|Bash", "Bash|", "Bash Edit", "*"])
def test_a_when_that_is_not_a_plain_list_is_refused(when):
    with pytest.raises(ValueError, match="not a plain list"):
        D.when_matches(when, "PreToolUse", {"tool_name": "Bash"})


def test_a_when_on_an_event_without_a_match_field_is_refused():
    with pytest.raises(ValueError, match="has no match field"):
        D.when_matches("Bash", "Stop", {"tool_name": "Bash"})


def _report(args, event, **fields):
    payload = json.dumps({"hook_event_name": event, **fields}).encode()
    proc = _dispatch(args, payload, env=dict(os.environ, BITRANOX_DISPATCH_REPORT="1"))
    assert proc.returncode == 0, proc.stderr
    return [(row["script"], row["rc"], row["stderr"]) for row in json.loads(proc.stdout)]


def test_a_script_runs_only_when_its_when_names_the_tool():
    missing = "hook_dispatch: script not found: no-such-hook.py\n"
    assert _report(["--when=Edit|Write", "no-such-hook.py"], "PreToolUse", tool_name="Bash") == []
    assert _report(["--when=Edit|Bash", "no-such-hook.py"], "PreToolUse", tool_name="Bash") == [
        ("no-such-hook.py", 1, missing)]


def test_a_when_applies_to_the_next_script_only():
    rows = _report(["--when=Edit", "no-such-a.py", "no-such-b.py"], "PreToolUse", tool_name="Bash")
    assert [r[0] for r in rows] == ["no-such-b.py"]


@pytest.mark.parametrize("args,expected", [
    (["--when=Bash.*", "no-such-hook.py"], ("no-such-hook.py", "not a plain list")),
    (["no-such-hook.py", "--when=Bash"], ("hook_dispatch", "has no script after it")),
    (["--when=Edit", "--when=Bash", "no-such-hook.py"], ("hook_dispatch", "has no script after it")),
])
def test_an_unusable_when_fails_visibly_rather_than_silently_skipping(args, expected):
    rows = _report(args, "PreToolUse", tool_name="Bash")
    failed = [(script, stderr) for script, rc, stderr in rows if rc == 1]
    assert any(script == expected[0] and expected[1] in stderr for script, stderr in failed), rows


def test_a_when_on_stop_fails_and_is_named_in_the_answer():
    payload = json.dumps({"hook_event_name": "Stop"}).encode()
    proc = _dispatch(["--when=Bash", "no-such-hook.py"], payload)
    assert proc.returncode == 0
    message = json.loads(proc.stdout)["systemMessage"]
    assert "no-such-hook.py" in message and "has no match field" in message


# --- the registered groups, end to end ------------------------------------------------------


def _groups():
    return dispatch_groups()


def _runs_on(group, value):
    """The scripts of a group that run when the event's match field is ``value``, in argv order."""
    return [s for s, when in group.scripts if not when or value in when.split("|")]


def test_registered_groups_each_run_two_or_more_scripts_once():
    """A script listed twice in one group runs at most once per call: its `--when` sets do not overlap."""
    groups = _groups()
    assert len(groups) >= 6
    for g in groups:
        assert len(g.scripts) >= 2, g.event
        assert all((HOOKS_DIR / s).is_file() for s, _ in g.scripts), g.event
        seen = defaultdict(list)
        for script, when in g.scripts:
            seen[script].append(set(when.split("|")) if when else None)
        for script, sets in seen.items():
            if len(sets) > 1:
                assert None not in sets, (g.event, script)
                assert sum(len(s) for s in sets) == len(set().union(*sets)), (g.event, script)


def test_an_event_with_two_or_more_scripts_has_exactly_one_registration():
    """One interpreter per event: a script added as a new matcher group would start its own again.

    A new hook joins its event's dispatcher command, with a `--when=` naming what it runs on.
    """
    config = json.loads((HOOKS_DIR / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    by_event = defaultdict(set)
    for reg in registrations():
        by_event[reg.event].add(reg.script)
    for event, scripts in by_event.items():
        commands = [h for group in config[event] for h in group["hooks"]]
        if len(scripts) >= 2:
            assert len(commands) == 1, (event, len(commands))
            assert [g.event for g in _groups()].count(event) == 1, event


def test_every_registered_command_is_short():
    """Claude Code heads a PostToolUse or Stop block with the whole command, before the reason.

    With every script in the command that header was about 1200 characters; the list belongs in
    dispatch.json and the command names only the event.
    """
    config = json.loads((HOOKS_DIR / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    handlers = [h for groups in config.values() for group in groups for h in group["hooks"]]
    commands = [h["command"] for h in handlers if h["type"] == "command"]
    # The PreToolUse mcp_tool handler has no command; Claude Code names it `<server>/<tool>`.
    assert [h["type"] for h in handlers if h["type"] != "command"] == ["mcp_tool"]
    assert commands
    assert [c for c in commands if len(c) > 160] == []
    assert all(g.command_args == (f"--event={g.event}",) for g in _groups())


def test_every_dispatch_list_has_exactly_one_registration():
    """A list no registration reads never runs; a registration with no list runs nothing."""
    listed = json.loads(D.DISPATCH_LIST.read_text(encoding="utf-8"))
    assert sorted(listed) == sorted(g.event for g in _groups())


def test_a_when_filter_is_written_only_where_it_narrows_the_registration():
    for g in _groups():
        registered = set(g.matcher.split("|")) if g.matcher else None
        for script, when in g.scripts:
            if when and registered is not None:
                assert set(when.split("|")) < registered, (g.event, script, when)


def _events(tmp_path):
    md = tmp_path / "doc.md"
    md.write_text("| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
    bash = [{"command": "ls -la", "description": "List"},
            {"command": "ssh host 'pgrep -f myproc'", "description": "Check the process"},
            {"command": "sleep 45 && echo done", "description": "Wait"}]
    out = [("PreToolUse", "Bash", {"tool_input": t}) for t in bash]
    out.append(("PreToolUse", "Agent", {"tool_input": {"description": "d", "prompt": "Find the callers of f.",
                                                       "subagent_type": "general-purpose"}}))
    out.append(("PreToolUse", "Write", {"tool_input": {"file_path": str(md), "content": "x\n"}}))
    out.append(("PostToolUse", "Write", {"tool_input": {"file_path": str(md), "content": md.read_text()},
                                         "tool_response": {"filePath": str(md), "success": True}}))
    out.append(("PostToolUse", "Bash", {"tool_input": {"command": "ls"},
                                        "tool_response": {"stdout": "a\n", "stderr": "", "interrupted": False}}))
    out.append(("UserPromptSubmit", None, {"prompt": "list the files in this directory"}))
    out.append(("Stop", None, {"stop_hook_active": False, "last_assistant_message": "Listed them."}))
    out.append(("SessionStart", "startup", {"source": "startup"}))
    return out


def _env(home, cwd):
    # SessionStart and Stop start tmp-prune, which deletes the machine's session scratch dirs that no
    # live session in ~/.claude/sessions owns. Under this throwaway HOME that registry is empty, so
    # every scratch dir would look dead: switch the prune off before any hook reads the config.
    config = home / ".claude"
    config.mkdir(parents=True, exist_ok=True)
    (config / ".bitranox-memory.json").write_text('{"tmp_prune": "off"}', encoding="utf-8")
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CLAUDE_PLUGIN_ROOT=str(HOOKS_DIR.parent),
               CLAUDE_PROJECT_DIR=str(cwd), PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    for name in ("BITRANOX_DISPATCH_REPORT", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_TMPDIR"):
        env.pop(name, None)
    return env


def test_the_end_to_end_homes_switch_the_temp_prune_off(tmp_path):
    """Liveness for the guard above: tmp-prune-hook, run in such a HOME, claims no prune slot."""
    home, cwd = tmp_path / "home", tmp_path / "project"
    cwd.mkdir()
    payload = _payload("SessionStart", None, {"source": "startup"}, home, cwd)
    env = _env(home, cwd)
    proc = subprocess.run([sys.executable, str(HOOKS_DIR / "tmp-prune-hook.py")], input=payload,
                          capture_output=True, env=env, cwd=cwd, check=False, timeout=120)
    assert proc.returncode == 0
    assert not any((home / ".claude").rglob("*prune*")), sorted((home / ".claude").rglob("*"))


def _payload(event, tool, extra, home, cwd):
    base = {"session_id": "dispatch-test", "transcript_path": str(home / "t.jsonl"), "cwd": str(cwd),
            "permission_mode": "default", "hook_event_name": event}
    if event in ("PreToolUse", "PostToolUse"):
        base.update({"tool_name": tool, "tool_use_id": "toolu_dispatch_test"})
    return json.dumps({**base, **extra}).encode()


def _separately(scripts, payload, env, cwd):
    def one(script):
        p = subprocess.run([sys.executable, str(HOOKS_DIR / script)], input=payload, capture_output=True,
                           env=env, cwd=cwd, check=False, timeout=120)
        return script, (p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(one, scripts))


def _together(scripts, payload, env, cwd):
    p = _dispatch(scripts, payload, env=dict(env, BITRANOX_DISPATCH_REPORT="1"), cwd=cwd)
    assert p.returncode == 0, p.stderr
    return {r["script"]: (r["rc"], r["stdout"], r["stderr"]) for r in json.loads(p.stdout)}


def test_registered_groups_answer_as_separate_processes(tmp_path):
    """Every dispatched group, on events its matcher takes, gives each script's own rc/stdout/stderr.

    The two arms get separate HOMEs, because hooks keep per-session state there (a nudge shown once
    stays quiet the second time); a path naming either HOME is not a difference.
    """
    cwd = tmp_path / "project"
    cwd.mkdir()
    compared, fired, diffs, events_seen = 0, set(), [], set()
    for n, (event, tool, extra) in enumerate(_events(cwd)):
        for g, group in enumerate(_groups()):
            if group.event != event or (group.matcher and tool not in group.matcher.split("|")):
                continue
            scripts = _runs_on(group, tool)
            events_seen.add(event)
            # An index, not the matcher: Windows refuses "|" in a file name (WinError 123).
            homes = [tmp_path / f"home-{n}-{g}-{arm}" for arm in "ab"]
            for home in homes:
                home.mkdir(parents=True)
            a = _separately(scripts, _payload(event, tool, extra, homes[0], cwd), _env(homes[0], cwd), cwd)
            # The registered arguments (`--event=`): the dispatcher must read its list and pick these itself.
            b = _together(group.command_args, _payload(event, tool, extra, homes[1], cwd), _env(homes[1], cwd), cwd)
            assert sorted(b) == sorted(scripts), (event, tool)
            for script in scripts:
                compared += 1
                left = tuple(str(v).replace(str(homes[0]), "<HOME>") for v in a[script])
                right = tuple(str(v).replace(str(homes[1]), "<HOME>") for v in b[script])
                if left[0] != "0" or left[1].strip():
                    fired.add((script, left[0]))
                if left != right:
                    diffs.append((event, tool, script, left, right))
    assert compared >= 100
    assert events_seen == {"PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop", "SessionStart"}
    assert any(rc == "2" for _, rc in fired), fired  # liveness: a blocking guard did fire
    assert diffs == []


def test_a_registered_block_reaches_claude_code_as_a_json_deny_with_the_scripts_message(tmp_path):
    """The real answer, not the report: block-pgrep-self-match refuses, the group denies with its text."""
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    [group] = [g for g in _groups() if g.event == "PreToolUse"]
    payload = _payload("PreToolUse", "Bash", {"tool_input": {"command": "ssh host 'pgrep -f myproc'"}}, home, cwd)
    alone = subprocess.run([sys.executable, str(HOOKS_DIR / "block-pgrep-self-match.py")], input=payload,
                           capture_output=True, env=_env(home, cwd), cwd=cwd, check=False, timeout=120)
    assert alone.returncode == 2
    proc = _dispatch(group.command_args, payload, env=_env(home, cwd), cwd=cwd)
    assert proc.returncode == 0
    specific = json.loads(proc.stdout)["hookSpecificOutput"]
    assert specific["permissionDecision"] == "deny"
    assert alone.stderr.decode("utf-8").strip() in specific["permissionDecisionReason"]
