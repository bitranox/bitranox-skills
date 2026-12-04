"""hook_dispatch runs a matcher group's scripts in one process and answers as they would have.

Three layers, cheapest first: `merge_runs` (how per-script answers become the group's answer),
`run_script` (one script runs as if it were its own process), and an end-to-end comparison that
runs every dispatcher group hooks.json registers, once through the dispatcher and once as separate
processes, on a few real-shaped events.
"""

import concurrent.futures as cf
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

import hook_dispatch as D
from hook_dispatch import HookRun, merge_runs, run_script
from hook_registrations import registrations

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


def test_report_mode_prints_each_scripts_result(tmp_path):
    payload = json.dumps({"hook_event_name": "PreToolUse"}).encode()
    proc = _dispatch(["no-such-hook.py"], payload, env=dict(os.environ, BITRANOX_DISPATCH_REPORT="1"))
    assert proc.returncode == 0
    [row] = json.loads(proc.stdout)
    assert (row["script"], row["rc"]) == ("no-such-hook.py", 1)


# --- the registered groups, end to end ------------------------------------------------------


def _groups():
    found = defaultdict(list)
    for reg in registrations():
        if reg.dispatched:
            found[(reg.event, reg.matcher)].append(reg.script)
    return dict(found)


def test_registered_groups_each_run_two_or_more_scripts_once():
    groups = _groups()
    assert len(groups) >= 6
    for key, scripts in groups.items():
        assert len(scripts) >= 2, key
        assert len(scripts) == len(set(scripts)), key
        assert all((HOOKS_DIR / s).is_file() for s in scripts), key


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
    return out


def _env(home, cwd):
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CLAUDE_PLUGIN_ROOT=str(HOOKS_DIR.parent),
               CLAUDE_PROJECT_DIR=str(cwd), PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env.pop("BITRANOX_DISPATCH_REPORT", None)
    return env


def _payload(event, tool, extra, home, cwd):
    return json.dumps({"session_id": "dispatch-test", "transcript_path": str(home / "t.jsonl"), "cwd": str(cwd),
                       "permission_mode": "default", "hook_event_name": event, "tool_name": tool,
                       "tool_use_id": "toolu_dispatch_test", **extra}).encode()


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
    compared, fired, diffs = 0, set(), []
    for n, (event, tool, extra) in enumerate(_events(cwd)):
        for g, ((g_event, matcher), scripts) in enumerate(_groups().items()):
            if g_event != event or tool not in matcher.split("|"):
                continue
            # An index, not the matcher: Windows refuses "|" in a file name (WinError 123).
            homes = [tmp_path / f"home-{n}-{g}-{arm}" for arm in "ab"]
            for home in homes:
                home.mkdir(parents=True)
            a = _separately(scripts, _payload(event, tool, extra, homes[0], cwd), _env(homes[0], cwd), cwd)
            b = _together(scripts, _payload(event, tool, extra, homes[1], cwd), _env(homes[1], cwd), cwd)
            for script in scripts:
                compared += 1
                left = tuple(str(v).replace(str(homes[0]), "<HOME>") for v in a[script])
                right = tuple(str(v).replace(str(homes[1]), "<HOME>") for v in b[script])
                if left[0] != "0" or left[1].strip():
                    fired.add((script, left[0]))
                if left != right:
                    diffs.append((event, tool, script, left, right))
    assert compared >= 100
    assert any(rc == "2" for _, rc in fired), fired  # liveness: a blocking guard did fire
    assert diffs == []


def test_a_registered_block_reaches_claude_code_as_a_json_deny_with_the_scripts_message(tmp_path):
    """The real answer, not the report: block-pgrep-self-match refuses, the group denies with its text."""
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    scripts = _groups()[("PreToolUse", next(m for e, m in _groups() if e == "PreToolUse" and "Bash" in m.split("|")))]
    payload = _payload("PreToolUse", "Bash", {"tool_input": {"command": "ssh host 'pgrep -f myproc'"}}, home, cwd)
    alone = subprocess.run([sys.executable, str(HOOKS_DIR / "block-pgrep-self-match.py")], input=payload,
                           capture_output=True, env=_env(home, cwd), cwd=cwd, check=False, timeout=120)
    assert alone.returncode == 2
    proc = _dispatch(scripts, payload, env=_env(home, cwd), cwd=cwd)
    assert proc.returncode == 0
    specific = json.loads(proc.stdout)["hookSpecificOutput"]
    assert specific["permissionDecision"] == "deny"
    assert alone.stderr.decode("utf-8").strip() in specific["permissionDecisionReason"]
