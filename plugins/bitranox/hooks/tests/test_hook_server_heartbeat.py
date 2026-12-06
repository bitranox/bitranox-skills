"""hook-server-heartbeat: warn once when a PreToolUse call ran without the hook server checking it.

Transcripts are built from the record shapes Claude Code writes (measured in the [87] spike and in
real sessions): an assistant tool_use, the user tool_result answering it, a typed prompt with
`origin.kind == "human"`, and the hook attachments `hook_success`, `hook_non_blocking_error` and
`hook_cancelled`. Heartbeats are written through hook_server's own writer, so the check reads what
the server writes.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import time
import tracemalloc
from datetime import UTC, datetime, timedelta

import pytest

import hook_server
import hook_server_heartbeat as H

SERVER = "plugin:bitranox:hooks"
SESSION = "sess-1"
# Real time, so a subagent file written now has an mtime after the prompt, as in a live turn.
T0 = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=30)


def _hooks_json(tmp_path, *, matcher="Bash|PowerShell|Edit", extra_mcp=False):
    handlers = [{"type": "mcp_tool", "server": SERVER, "tool": hook_server.TOOL_NAME,
                 "input": {"tool_name": "${tool_name}"}}]
    if extra_mcp:
        handlers.append({"type": "mcp_tool", "server": "plugin:other:srv", "tool": "check", "input": {}})
    path = tmp_path / "hooks.json"
    path.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": matcher, "hooks": handlers}]}}),
                    encoding="utf-8")
    return path


class Transcript:
    """A transcript file written one record at a time, each a second after the one before."""

    def __init__(self, path, start=T0, first_id=0):
        self.path = path
        self.clock = start
        self._n = first_id  # tool_use ids count up from here; give each file of one test its own range
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    def _stamp(self):
        self.clock += timedelta(seconds=1)
        return self.clock.isoformat().replace("+00:00", "Z")

    def _add(self, record):
        record.setdefault("timestamp", self._stamp())
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

    def prompt(self, text="do the thing"):
        self._add({"type": "user", "origin": {"kind": "human"},
                   "message": {"role": "user", "content": text}})

    def filler(self, size):
        """Assistant text records of about 4 KB, at least ``size`` bytes in all, sharing one timestamp."""
        record = json.dumps({"type": "assistant", "timestamp": self._stamp(),
                             "message": {"content": [{"type": "text", "text": "x" * 4000}]}}) + "\n"
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(record * (size // len(record) + 1))

    def queued(self, text="also this"):
        self._add({"type": "attachment", "attachment": {"type": "queued_command", "prompt": text,
                                                        "origin": {"kind": "human"}}})

    def text(self, text="ok"):
        self._add({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})

    def call(self, name="Bash", result="done"):
        self._n += 1
        tid = "toolu_%04d" % self._n
        self._add({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": tid, "name": name, "input": {"command": "ls"}}]}})
        if result is not None:
            self._add({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": tid, "content": result}]}})
        return tid

    def hook(self, kind, tid, name="Bash", **fields):
        attachment = {"type": kind, "hookName": "PreToolUse:" + name, "toolUseID": tid,
                      "hookEvent": "PreToolUse"}
        attachment.update(fields)
        self._add({"type": "attachment", "attachment": attachment})

    def checked(self, tid, name="Bash"):
        self.hook("hook_success", tid, name, stdout="{}", stderr="", exitCode=0,
                  command=SERVER + "/" + hook_server.TOOL_NAME)


def _beat(config, ids, status=hook_server.HeartbeatStatus.OK, pid=4242, session=SESSION):
    path = hook_server.heartbeat_path(session, config)
    beat = hook_server.Heartbeat(hook_server.HEARTBEAT_VERSION, pid, time.time(), status, tuple(ids))
    hook_server.write_atomically(path, beat.to_json())


@pytest.fixture
def env(tmp_path):
    config = tmp_path / "config"
    transcript = Transcript(tmp_path / "project" / (SESSION + ".jsonl"))
    hooks_json = _hooks_json(tmp_path)

    def check(event_name="UserPromptSubmit", session=SESSION, path=None, hooks=None):
        event = {"hook_event_name": event_name, "session_id": session,
                 "transcript_path": str(path or transcript.path)}
        return H.check(event, hooks_json=hooks or hooks_json, config=config, now=time.time())

    return config, transcript, check


def _assert_warns(message, count):
    assert message is not None
    assert message.startswith("bitranox guards inactive:")
    assert "%d tool call" % count in message
    assert SERVER in message
    assert message.isascii()


# --- per-tool_use evidence: the failure attachments -----------------------------------------------


def test_a_not_connected_attachment_warns_even_when_the_heartbeat_names_the_call(env):
    config, t, check = env
    t.prompt()
    tid = t.call("Bash")
    t.hook("hook_non_blocking_error", tid, stderr="MCP server '%s' not connected" % SERVER,
           stdout="", exitCode=1)
    t.text()
    _beat(config, [tid])
    _assert_warns(check(), 1)


def test_a_connection_closed_attachment_warns_when_the_plugin_has_no_other_mcp_tool_hook(env, tmp_path):
    config, t, check = env
    t.prompt()
    tid = t.call("Bash")
    t.hook("hook_non_blocking_error", tid, stderr="Connection closed", stdout="", exitCode=1)
    t.text()
    _beat(config, [tid])
    _assert_warns(check(), 1)


def test_a_connection_closed_attachment_is_not_attributed_when_another_mcp_tool_hook_could_own_it(env, tmp_path):
    config, t, check = env
    t.prompt()
    tid = t.call("Bash")
    t.hook("hook_non_blocking_error", tid, stderr="Connection closed", stdout="", exitCode=1)
    t.text()
    _beat(config, [tid])
    other = tmp_path / "other"
    other.mkdir()
    assert check(hooks=_hooks_json(other, extra_mcp=True)) is None


def test_a_cancelled_call_to_the_server_warns_and_a_cancelled_command_hook_does_not(env):
    config, t, check = env
    t.prompt()
    ours, theirs = t.call("Bash"), t.call("Bash")
    t.hook("hook_cancelled", ours, command=SERVER + "/" + hook_server.TOOL_NAME, durationMs=600059,
           timedOut=True, timeoutMs=600000)
    t.hook("hook_cancelled", theirs, command='bash "${CLAUDE_PLUGIN_ROOT}/hooks/x.py"', durationMs=600059,
           timedOut=True, timeoutMs=600000)
    t.text()
    _beat(config, [ours, theirs])
    _assert_warns(check(), 1)


# --- the heartbeat -------------------------------------------------------------------------------


def test_a_matched_call_missing_from_answered_ids_warns(env):
    config, t, check = env
    t.prompt()
    answered, missed = t.call("Bash"), t.call("Edit")
    t.text()
    _beat(config, [answered])
    message = check()
    _assert_warns(message, 1)
    assert "Edit" in message


def test_a_heartbeat_with_status_error_warns(env):
    config, t, check = env
    t.prompt()
    tid = t.call("Bash")
    t.text()
    _beat(config, [tid], status=hook_server.HeartbeatStatus.ERROR)
    message = check()
    assert message is not None and message.startswith("bitranox guards inactive:")
    assert "internal error" in message


def test_every_matched_call_answered_is_silent(env):
    config, t, check = env
    t.prompt()
    ids = [t.call("Bash"), t.call("Edit"), t.call("Read")]
    t.text()
    _beat(config, ids[:2])  # Read is not matched: the server is never asked about it
    assert check() is None


def test_a_server_killed_between_calls_and_restarted_is_silent(env):
    config, t, check = env
    t.prompt()
    first = t.call("Bash")
    t.checked(first)
    _beat(config, [first], pid=100)
    second = t.call("Bash")
    t.checked(second)
    _beat(config, [first, second], pid=200)  # the new server carried the old ids over
    t.text()
    assert check() is None


def test_a_hook_success_naming_the_server_counts_as_answered_without_a_heartbeat(env):
    config, t, check = env
    t.prompt()
    tid = t.call("Bash")
    t.checked(tid)
    t.text()
    assert check() is None


def test_a_call_that_failed_validation_never_ran_and_is_not_reported(env):
    config, t, check = env
    t.prompt()
    t.call("Edit", result="<tool_use_error>File has not been read yet. Read it first</tool_use_error>")
    t.text()
    _beat(config, [])
    assert check() is None


# The tool_result texts Claude Code 2.1.337 writes for a call that did not run, copied from the
# CLI binary (grep -a for '"[Tool call ' and '"[Request interrupted by user'), each in full.
_NOT_RUN_RESULTS = [
    "[Tool call skipped: the turn ended to deliver the message that follows before this call ran."
    " Nothing refused it; re-run it if still needed.]",
    "[Tool call skipped: the turn paused before this call ran. Nothing refused it and it had no"
    " effects; re-run it if still needed.]",
    "[Tool call skipped: the turn was stopped before this call ran, by the check whose denial is on"
    " another call in this batch. Nothing refused this call and it had no effects; re-run it if"
    " still needed.]",
    "[Request interrupted by user for tool use]",
    "[Tool call not run: a message from the user arrived first, so the user was not asked about"
    " this call. The call had no effects.]",
    "[Tool call not completed: an approval request expired with no answer, so the action awaiting"
    " approval did not run. Nobody refused it, so this is not the user's decision; ask again if it"
    " is still needed.]",
    "[Tool call not completed: an approval request was still unanswered when the message that"
    " follows arrived and was closed, so the action awaiting approval did not run. Nobody refused"
    " it, so this is not the user's decision; ask again if it is still needed.]",
    "[Tool call not completed: an approval request was still unanswered when the message that"
    " follows arrived, so the action awaiting approval has not run. Nobody refused it. The request"
    " is still open; a newer approval request in this conversation would replace it.]",
    "[Tool call not completed: a safety check did not clear the action awaiting approval and left"
    " the decision to a person. The approval request was closed with no answer, so the action did"
    " not run.]",
]


@pytest.mark.parametrize("result", _NOT_RUN_RESULTS, ids=range(len(_NOT_RUN_RESULTS)))
def test_a_call_claude_code_records_as_not_run_is_not_reported(env, result):
    config, t, check = env
    t.prompt()
    t.call("Bash", result=result)
    t.call("Bash", result=[{"type": "text", "text": result}])  # the list form of a tool_result
    t.text()
    _beat(config, [])
    assert check() is None


@pytest.mark.parametrize("result", [
    "[Tool call did not complete: the turn was ended to deliver the message that follows. Nothing"
    " refused it; re-run it if still needed.]",
    "[Tool call interrupted: the session ended before this call's result was recorded, so its"
    " outcome is unknown. Check whether it took effect before relying on it or running it again.]",
    "output\n[Tool call skipped: quoted later in a result that ran]",
], ids=["did-not-complete", "interrupted-unknown", "not-at-start"])
def test_a_call_that_may_have_run_is_still_reported(env, result):
    config, t, check = env
    t.prompt()
    t.call("Bash", result=result)
    t.text()
    _beat(config, [])
    _assert_warns(check(), 1)


def test_no_matched_call_since_the_last_prompt_is_silent(env):
    config, t, check = env
    t.prompt("first")
    t.call("Bash")  # unanswered, but in the turn before
    t.text()
    t.prompt("second")
    t.call("Read")
    t.text()
    _beat(config, [], status=hook_server.HeartbeatStatus.ERROR)
    assert check() is None


# --- a heartbeat directory that cannot be written ------------------------------------------------


def _unwritable_state_dir(config):
    """The heartbeat directory made unwritable for every user, root included: a FILE in its place."""
    path = H.state_dir(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not a directory\n", encoding="utf-8")
    return path


def _check_with_fallback(transcript, config, fallback, session=SESSION, event_name="UserPromptSubmit"):
    event = {"hook_event_name": event_name, "session_id": session, "transcript_path": str(transcript.path)}
    return H.check(event, hooks_json=_hooks_json(fallback.parent), config=config, now=time.time(),
                   fallback=fallback)


def test_an_unwritable_heartbeat_dir_is_named_once_per_session_instead_of_a_did_not_check_warning(env, tmp_path):
    config, t, _check = env
    state = _unwritable_state_dir(config)
    fallback = tmp_path / "fallback"
    t.prompt()
    t.call("Bash", result="[bitranox: block-unbounded-find.py] UNBOUNDED FIND")  # a deny: no hook_success
    t.text()
    message = _check_with_fallback(t, config, fallback, event_name="Stop")
    assert message is not None and message.startswith("bitranox guards state unknown:"), message
    assert str(state) in message and "cannot be written" in message, message
    assert "did not check" not in message, message
    assert message.isascii()
    assert _check_with_fallback(t, config, fallback) is None  # the next prompt reads the same turn
    t.prompt("next")
    t.call("Bash", result="denied again")
    t.text()
    assert _check_with_fallback(t, config, fallback) is None  # a later turn of the same session
    other = Transcript(tmp_path / "project" / "sess-2.jsonl", first_id=100)
    other.prompt()
    other.call("Bash", result="denied")
    other.text()
    assert "cannot be written" in (_check_with_fallback(other, config, fallback, session="sess-2") or "")


def test_an_unwritable_heartbeat_dir_still_reports_a_failure_record_once(env, tmp_path):
    config, t, _check = env
    _unwritable_state_dir(config)
    fallback = tmp_path / "fallback"
    t.prompt()
    tid = t.call("Bash")
    t.hook("hook_non_blocking_error", tid, stderr="MCP server '%s' not connected" % SERVER, stdout="",
           exitCode=1)
    t.text()
    message = _check_with_fallback(t, config, fallback, event_name="Stop")
    _assert_warns(message, 1)
    assert "cannot be written" in message, message
    assert _check_with_fallback(t, config, fallback) is None


# --- where the turn starts ----------------------------------------------------------------------


def test_the_new_prompt_already_on_disk_does_not_hide_the_turn_before_it(env):
    config, t, check = env
    t.prompt("first")
    t.call("Bash")
    t.text()
    t.prompt("second")  # UserPromptSubmit of "second": the record is written already
    _beat(config, [])
    _assert_warns(check(), 1)


def test_a_prompt_queued_mid_turn_does_not_cut_the_turn(env):
    config, t, check = env
    t.prompt()
    t.call("Bash")
    t.queued()
    t.call("Read")
    t.text()
    _beat(config, [])
    _assert_warns(check("Stop"), 1)


# --- subagents ------------------------------------------------------------------------------------


@pytest.mark.parametrize("layout", ["agent-a1.jsonl", "workflows/wf_1/agent-a1.jsonl"])
def test_an_unanswered_bash_call_in_a_subagent_of_this_turn_warns(env, layout):
    config, t, check = env
    t.prompt()
    t.call("Agent")
    sub = Transcript(t.path.with_suffix("") / "subagents" / layout, start=t.clock)
    sub.prompt("the brief")
    sub.call("Bash")
    sub.text()
    t.text()
    _beat(config, [])
    _assert_warns(check("Stop"), 1)


def test_a_subagent_call_from_an_earlier_turn_is_silent(env):
    config, t, check = env
    sub = Transcript(t.path.with_suffix("") / "subagents" / "agent-old.jsonl", start=T0 - timedelta(hours=1))
    sub.call("Bash")
    old = time.time() - 2 * 3600
    os.utime(sub.path, (old, old))
    t.prompt()
    t.text()
    _beat(config, [])
    assert check("Stop") is None


# --- reported once --------------------------------------------------------------------------------


def test_a_call_the_stop_check_reported_is_not_reported_again_on_the_next_prompt(env):
    config, t, check = env
    t.prompt("first")
    t.call("Bash")
    t.text()
    _beat(config, [])
    _assert_warns(check("Stop"), 1)
    t.prompt("second")
    assert check("UserPromptSubmit") is None
    t.call("Bash")  # a new unchecked call in the new turn is still reported, alone
    t.text()
    _assert_warns(check("Stop"), 1)


def test_a_status_error_is_reported_once(env):
    config, t, check = env
    t.prompt()
    tid = t.call("Bash")
    t.text()
    _beat(config, [tid], status=hook_server.HeartbeatStatus.ERROR)
    assert check("Stop") is not None
    assert check("Stop") is None


def test_the_reported_record_is_bounded_and_keeps_the_newest_keys(env):
    config, t, check = env
    record = hook_server.heartbeat_dir(config) / (SESSION + ".reported.json")
    full = H.Reported(tuple("old-%d" % i for i in range(H.MAX_REPORTED)))
    hook_server.write_atomically(record, full.to_json())
    t.prompt()
    tid = t.call("Bash")
    t.text()
    _beat(config, [])
    assert check("Stop") is not None
    kept = H.Reported.parse(record.read_text(encoding="utf-8"))
    assert kept is not None
    assert len(kept.keys) == H.MAX_REPORTED
    assert kept.keys[-1] == tid and "old-0" not in kept.keys


# --- never wedge, never build a path from an odd id ---------------------------------------------


@pytest.mark.parametrize("kind", ["missing", "directory", "binary"])
def test_an_unreadable_transcript_is_silent(env, tmp_path, kind):
    config, _t, check = env
    path = tmp_path / "odd"
    if kind == "directory":
        path.mkdir()
    elif kind == "binary":
        path.write_bytes(bytes(range(256)) * 64)
    _beat(config, [])
    assert check(path=path) is None


def test_a_session_id_that_is_not_a_plain_name_builds_no_path(env):
    config, t, check = env
    t.prompt()
    t.call("Bash")
    t.text()
    for odd in ("../escape", "a/b", "", "x" * 200):
        assert check("Stop", session=odd) is None
    assert not (config / "bitranox").exists()
    assert not (config.parent / "escape.reported.json").exists()


def test_heartbeat_files_older_than_7_days_are_pruned(env):
    config, t, check = env
    directory = hook_server.heartbeat_dir(config)
    directory.mkdir(parents=True)
    old, fresh = directory / "old.json", directory / "fresh.reported.json"
    old.write_text("{}", encoding="utf-8")
    fresh.write_text("{}", encoding="utf-8")
    eight_days = time.time() - 8 * 86400
    os.utime(old, (eight_days, eight_days))
    t.prompt()
    t.text()
    check()
    assert not old.exists()
    assert fresh.exists()


def test_a_50_mb_transcript_is_read_in_bounded_time_and_memory(env):
    config, t, check = env
    t.prompt()
    filler = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "x" * 4000}]}})
    with t.path.open("a", encoding="utf-8") as handle:
        handle.write((filler + "\n") * (50 * 1024 * 1024 // len(filler)))
    t.call("Bash")
    t.text()
    _beat(config, [])
    check(session="warm")  # warm imports and caches under another session: no record of SESSION's
    tracemalloc.start()
    started = time.perf_counter()
    try:
        message = check()
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    _assert_warns(message, 1)  # the prompt lies past the byte cap; the call after the filler is read
    assert elapsed < 10
    assert peak < 3 * H.READ_BLOCK + 4 * 1024 * 1024


def test_a_single_50_mb_line_is_read_in_bounded_memory(env):
    config, t, check = env
    t.prompt()
    with t.path.open("a", encoding="utf-8") as handle:
        handle.write('{"type": "assistant", "pad": "' + "y" * (50 * 1024 * 1024) + '"}\n')
    t.call("Bash")
    _beat(config, [])
    tracemalloc.start()
    try:
        message = check()
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    _assert_warns(message, 1)  # the call after the line is read before the cap cuts the line
    # Measured 16 MiB: the line's pieces up to the cap. A literal, so a raised cap cannot raise the
    # bound with it; reading the whole 50 MB line would hold it twice.
    assert peak < 40 * 1024 * 1024


def test_a_failure_record_past_the_byte_cap_warns_at_turn_end_and_the_next_prompt_stays_silent(env):
    config, t, check = env
    t.prompt()
    t.filler(H.TRANSCRIPT_BYTE_CAP + 2 * H.READ_BLOCK)
    tid = t.call("Bash")
    t.hook("hook_non_blocking_error", tid, stderr="MCP server '%s' not connected" % SERVER,
           stdout="", exitCode=1)
    t.text()
    _beat(config, [tid])
    _assert_warns(check("Stop"), 1)
    t.prompt("second")
    assert check("UserPromptSubmit") is None


def test_past_the_byte_cap_subagents_are_read_from_the_oldest_main_record_read(env):
    config, t, check = env
    subagents = t.path.with_suffix("") / "subagents"
    earlier = Transcript(subagents / "agent-earlier.jsonl", start=T0 - timedelta(hours=1), first_id=100)
    earlier.call("Bash")
    two_hours_ago = time.time() - 2 * 3600
    os.utime(earlier.path, (two_hours_ago, two_hours_ago))
    t.prompt()
    t.filler(H.TRANSCRIPT_BYTE_CAP + 2 * H.READ_BLOCK)
    t.call("Agent")
    sub = Transcript(subagents / "agent-now.jsonl", start=t.clock, first_id=200)
    sub.call("Bash")
    sub.text()
    t.text()
    _beat(config, [])
    _assert_warns(check("Stop"), 1)  # the subagent of this turn, not the one of an earlier turn


# --- the hook entry --------------------------------------------------------------------------------


def test_main_prints_one_system_message_and_exits_0(env, tmp_path, monkeypatch):
    config, t, _check = env
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    t.prompt()
    t.call("Bash")
    t.text()
    _beat(config, [])
    event = {"hook_event_name": "Stop", "session_id": SESSION, "transcript_path": str(t.path)}
    out = io.StringIO()
    assert H.main(stdin=io.BytesIO(json.dumps(event).encode()), stdout=out, hooks_json=_hooks_json(tmp_path)) == 0
    assert out.getvalue().endswith("\n")
    answer = json.loads(out.getvalue())
    assert set(answer) == {"systemMessage"}
    _assert_warns(answer["systemMessage"], 1)


@pytest.mark.parametrize("payload", [b"", b"not json", b"[1, 2]", b'{"session_id": 7}'])
def test_main_is_silent_on_input_it_cannot_read(tmp_path, payload):
    out = io.StringIO()
    assert H.main(stdin=io.BytesIO(payload), stdout=out, hooks_json=_hooks_json(tmp_path)) == 0
    assert out.getvalue() == ""


def test_the_check_is_dispatched_on_user_prompt_submit_and_on_stop():
    path = H.HOOKS_JSON.parent / "dispatch.json"
    dispatch = json.loads(path.read_text(encoding="utf-8"))
    for event in ("UserPromptSubmit", "Stop"):
        assert {"script": "hook-server-heartbeat.py"} in dispatch[event], event


# --- a hook server module that cannot be loaded -----------------------------------------------------

_BROKEN_SOURCES = {
    "SyntaxError": "def (\n",
    "RuntimeError": "raise RuntimeError('boom')\n",
    "ModuleNotFoundError": "import no_such_module_for_this_test\n",
}


def _broken_hooks(tmp_path, kind):
    """A copy of the hooks dir whose hook_server.py fails to import with ``kind`` (or is missing)."""
    copy = tmp_path / "hooks"
    shutil.copytree(H.HOOKS_JSON.parent, copy, ignore=shutil.ignore_patterns("tests", "__pycache__", "mods"))
    server = copy / "hook_server.py"
    if kind == "missing":
        server.unlink()
    else:
        server.write_text(_BROKEN_SOURCES[kind], encoding="utf-8", newline="\n")
    return copy


def _dispatch(hooks, config, session, event_name="UserPromptSubmit"):
    """What the dispatcher answers when it runs only the check, as Claude Code's hook command would."""
    event = {"hook_event_name": event_name, "session_id": session, "prompt": "hi",
             "transcript_path": str(config.parent / "absent.jsonl")}
    env = {key: value for key, value in os.environ.items() if not key.startswith("BITRANOX_")}
    env["CLAUDE_CONFIG_DIR"] = str(config)
    proc = subprocess.run([sys.executable, str(hooks / "hook_dispatch.py"), "hook-server-heartbeat.py"],
                          input=json.dumps(event).encode(), capture_output=True, env=env, check=False,
                          timeout=120)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    out = proc.stdout.decode("utf-8")
    return json.loads(out) if out.strip() else {}


@pytest.mark.parametrize("kind", [*_BROKEN_SOURCES, "missing"])
def test_a_hook_server_module_that_cannot_be_loaded_warns_once_per_session(tmp_path, kind):
    hooks, config = _broken_hooks(tmp_path, kind), tmp_path / "config"
    answer = _dispatch(hooks, config, SESSION)
    message = answer.get("systemMessage", "")
    assert message.startswith("bitranox guards inactive:"), answer
    assert "cannot be loaded" in message
    shown = "ModuleNotFoundError" if kind == "missing" else kind
    assert "(%s)" % shown in message
    assert SERVER in message
    assert "Traceback" not in message and "failed (exit" not in message
    assert message.isascii()
    assert _dispatch(hooks, config, SESSION, "Stop") == {}  # reported once for the session
    assert _dispatch(hooks, config, "sess-2").get("systemMessage", "").startswith("bitranox guards inactive:")


def test_a_broken_hook_server_module_is_silent_when_hooks_json_routes_nothing_to_a_server(tmp_path):
    hooks, config = _broken_hooks(tmp_path, "SyntaxError"), tmp_path / "config"
    (hooks / "hooks.json").write_text(json.dumps({"hooks": {}}), encoding="utf-8")
    assert _dispatch(hooks, config, SESSION) == {}


def test_the_state_dir_the_check_prunes_is_the_servers_heartbeat_dir(tmp_path):
    assert H.state_dir(tmp_path) == hook_server.heartbeat_dir(tmp_path)
