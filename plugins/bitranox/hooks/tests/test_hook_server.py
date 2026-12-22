"""hook_server.py answers PreToolUse over a real stdio pipe the way the process path does.

Every server test starts `hook_server.py` as its own process and talks JSON-RPC to it over the
pipes Claude Code would use. A copy of the hooks dir carries `zz-server-probe.py`, a PreToolUse
script whose behaviour is picked by a marker in the command (write to fd 1, start a child, read
stdin, echo the event to stderr, report the cwd or the pid), so the fd, cwd and leak properties are
tested through the server's real dispatch rather than through a stand-in. The parity tests compare
the server's answer with `hook_dispatch.py --event=PreToolUse` run as a process on the original
stdin event, after projecting that event through the mcp_tool input template the way Claude Code
substitutes it.

The Decisions block of hook_server.py names the test that pins each entry.
"""

import ast
import importlib.util
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import hook_server as S
import pytest


def _sibling(name):
    """A sibling test module: importlib import mode leaves the tests dir off sys.path."""
    spec = importlib.util.spec_from_file_location(f"_server_test_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_resident = _sibling("test_hook_dispatch_resident")
_env, _hooks_copy, _payload, _pre_tool_events = (
    _resident._env, _resident._hooks_copy, _resident._payload, _resident._pre_tool_events)

HOOKS_DIR = Path(__file__).resolve().parent.parent
REPLY_TIMEOUT = 60.0
EM_DASH = chr(0x2014)

_PROBE = r'''import json
import os
import subprocess
import sys
import time


def main():
    event = json.loads(sys.stdin.read() or "{}")
    command = (event.get("tool_input") or {}).get("command", "")
    context = []
    if "PROBE_FD1" in command:
        os.write(1, b"probe garbage on fd 1\n")
    if "PROBE_CHILD" in command:
        subprocess.run([sys.executable, "-c", "print('probe garbage from a child')"], check=False)
    if "PROBE_STDIN" in command:
        subprocess.run([sys.executable, "-c", "import sys; sys.stdin.buffer.read()"], check=False)
    if "PROBE_LEAK" in command:
        sys.stderr.write("probe saw " + json.dumps(event) + "\n")
    if "PROBE_CWD" in command:
        context.append("cwd=" + os.getcwd())
    if "PROBE_PID" in command:
        context.append("pid=" + str(os.getpid()))
    if "PROBE_ECHO" in command:
        context.append("command=" + command)
    if "PROBE_SLOW" in command:
        time.sleep(7)
    if context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "additionalContext": " ".join(context)}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

_GATE_STUB = r'''"""A slow stand-in for repo-gate.py: records the pid it ran in, then takes 3 s."""
import os
import sys
import time
from pathlib import Path


def entry():
    sys.stdin.read()
    Path(os.environ["PROBE_GATE_PID_FILE"]).write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(3)
    return 0
'''

_RAISING_DRIVER = r'''import sys
sys.path.insert(0, sys.argv[1])
import hook_server


def boom(call):
    raise RuntimeError("AKIA" + "IOSFODNN7EXAMPLE from " + call.event().get("tool_input", {}).get("command", ""))


sys.exit(hook_server.run_server(boom, neutral_dir=hook_server.neutral_dir()))
'''


_LARGE_ANSWER_DRIVER = r"""import json
import sys
sys.path.insert(0, sys.argv[1])
import hook_server
from hook_dispatch import Answer


def large(call):
    command = call.event().get("tool_input", {}).get("command", "")
    # A backslash is two bytes in the answer's JSON text and four on the wire, where that text is
    # escaped again: the bound must count the escaped size, not the text's own.
    filler = ("\\" if "ESCAPED" in command else "x") * int(command.rsplit(" ", 1)[-1])
    deny = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": filler}}
    return hook_server.Dispatched(Answer(0, json.dumps(deny), ""))


sys.exit(hook_server.run_server(large, neutral_dir=hook_server.neutral_dir()))
"""

# --- a server process and Claude Code's side of the pipe --------------------------------------


class Server:
    """One hook_server.py process; replies are collected by id from its stdout, stderr kept whole."""

    def __init__(self, argv, env, cwd):
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env, cwd=cwd)
        self.stdout_lines: list[bytes] = []
        self.stderr = bytearray()
        self._replies: queue.Queue = queue.Queue()
        self._pending: dict = {}
        self._next = 1000
        threading.Thread(target=self._read_stdout, daemon=True).start()
        self._stderr_reader = threading.Thread(target=self._read_stderr, daemon=True)
        self._stderr_reader.start()

    def _read_stdout(self):
        for line in self.proc.stdout:
            self.stdout_lines.append(line)
            try:
                self._replies.put(json.loads(line))
            except ValueError:
                self._replies.put({"_unparsable": line})
        self._replies.put({"_eof": True})

    def _read_stderr(self):
        for chunk in iter(lambda: self.proc.stderr.read1(65536), b""):
            self.stderr += chunk

    def send(self, message):
        # Raw UTF-8, not \u escapes: Claude Code's JSON.stringify writes non-ASCII text as it is.
        if not isinstance(message, bytes):
            message = json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n"
        data = message
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def send_request(self, method, params=None):
        self._next += 1
        message = {"jsonrpc": "2.0", "id": self._next, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        return self._next

    def reply(self, request_id, timeout=REPLY_TIMEOUT):
        deadline = time.monotonic() + timeout
        while request_id not in self._pending:
            left = deadline - time.monotonic()
            if left <= 0:
                raise AssertionError(f"no reply to {request_id} within {timeout}s; "
                                     f"stderr: {self.stderr_text()[-2000:]}")
            try:
                message = self._replies.get(timeout=left)
            except queue.Empty:
                continue
            assert "_unparsable" not in message, f"stdout carried a non-JSON line: {message['_unparsable']!r}"
            if "_eof" in message:
                self._replies.put(message)  # every later wait fails at once too
                raise AssertionError(f"server stdout ended before a reply to {request_id}; "
                                     f"stderr: {self.stderr_text()[-2000:]}")
            self._pending[message.get("id")] = message
        return self._pending.pop(request_id)

    def request(self, method, params=None, timeout=REPLY_TIMEOUT):
        return self.reply(self.send_request(method, params), timeout)

    def call(self, arguments, timeout=REPLY_TIMEOUT):
        reply = self.request("tools/call", {"name": S.TOOL_NAME, "arguments": arguments}, timeout)
        assert "result" in reply, reply
        return reply["result"]

    def stderr_text(self):
        if self.proc.poll() is not None:
            self._stderr_reader.join(timeout=10)  # the last chunk may still be in the pipe
        return bytes(self.stderr).decode("utf-8", "replace")

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=10)


def _project(event):
    """The mcp_tool `input` arguments Claude Code sends for this stdin event.

    Each `${path}` is the value at that path: a string as it is, an object as its compact JSON, an
    absent field as "" (measured, docs/plans/2026-12-05-mcp-tool-hook-spike.md, premise 7).
    """
    arguments = {}
    for name in S.INPUT_FIELDS:
        value = event.get(name)
        if value is None:
            arguments[name] = ""
        elif isinstance(value, str):
            arguments[name] = value
        else:
            arguments[name] = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return arguments


def _event(command, cwd, home, use_id="toolu_srv", session="server-test", **extra):
    event = json.loads(_payload("Bash", {"command": command, "description": "step"}, home, cwd, use_id))
    event["session_id"] = session
    event.update(extra)
    return event


def _text(result):
    assert result["content"][0]["type"] == "text", result
    return result["content"][0]["text"]


def _server_env(home, cwd, tmp_path, **extra):
    env = _env(home, cwd)
    env["CLAUDE_CONFIG_DIR"] = str(home / ".claude")
    env["CLAUDE_PLUGIN_DATA"] = str(tmp_path / "plugin-data")
    (tmp_path / "plugin-data").mkdir(exist_ok=True)
    env.pop("BITRANOX_HOOK_SERVER_DEBUG", None)
    env.update(extra)
    return env


def _start(hooks, env, cwd):
    server = Server([sys.executable, str(hooks / "hook_server.py")], env, cwd)
    reply = server.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                          "clientInfo": {"name": "test", "version": "0"}})
    assert "result" in reply, reply
    server.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    return server


def _probe_copy(tmp_path):
    hooks = _hooks_copy(tmp_path)
    (hooks / "zz-server-probe.py").write_text(_PROBE, encoding="utf-8", newline="\n")
    listing = json.loads((hooks / "dispatch.json").read_text(encoding="utf-8"))
    listing["PreToolUse"].append({"script": "zz-server-probe.py", "when": "Bash"})
    (hooks / "dispatch.json").write_text(json.dumps(listing, indent=2) + "\n", encoding="utf-8", newline="\n")
    return hooks


@pytest.fixture
def world(tmp_path):
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    return cwd, home


@pytest.fixture
def probe_server(tmp_path, world):
    cwd, home = world
    hooks = _probe_copy(tmp_path)
    server = _start(hooks, _server_env(home, cwd, tmp_path), cwd)
    yield server
    server.close()


@pytest.fixture
def real_server(tmp_path, world):
    cwd, home = world
    server = _start(HOOKS_DIR, _server_env(home, cwd, tmp_path), cwd)
    yield server
    server.close()


def _process_answer(event, env, cwd, hooks=HOOKS_DIR):
    proc = subprocess.run([sys.executable, str(hooks / "hook_dispatch.py"), "--event=PreToolUse"],
                          input=json.dumps(event, ensure_ascii=False).encode("utf-8"), capture_output=True,
                          env=env, cwd=cwd, check=False, timeout=300)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.decode("utf-8").strip() or "{}"


def _resident_pid(server, cwd, home):
    """The pid the resident dispatch runs in, asked of a probe copy's server; not `proc.pid`, which
    on Windows is a venv's launcher process rather than the interpreter it starts. The event has no
    tool_use_id, so it writes no heartbeat."""
    event = _event("echo PROBE_PID", cwd, home, session="pid-probe")
    del event["tool_use_id"]
    context = json.loads(_text(server.call(_project(event))))["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("pid="), context
    return int(context.removeprefix("pid="))


# --- the protocol ------------------------------------------------------------------------------


def test_initialize_tools_list_tools_call_and_ping(real_server, world):
    cwd, home = world
    tools = real_server.request("tools/list")["result"]["tools"]
    assert [t["name"] for t in tools] == [S.TOOL_NAME] == ["pretooluse"]
    assert tools[0]["description"] == "Internal: called by the bitranox PreToolUse hook. Never call it directly."
    assert set(tools[0]["inputSchema"]["properties"]) == set(S.INPUT_FIELDS)
    assert real_server.request("ping")["result"] == {}
    assert real_server.request("server/discover")["error"]["code"] == -32601
    result = real_server.call(_project(_event("echo hi", cwd, home)))
    assert result["isError"] is False


def test_initialize_echoes_a_string_protocol_version(tmp_path, world):
    cwd, home = world
    server = Server([sys.executable, str(HOOKS_DIR / "hook_server.py")], _server_env(home, cwd, tmp_path), cwd)
    try:
        result = server.request("initialize", {"protocolVersion": "2099-01-01"})["result"]
        assert result["protocolVersion"] == "2099-01-01"
        assert result["capabilities"] == {"tools": {}}
    finally:
        server.close()


def test_find_from_root_is_denied_and_echo_has_no_opinion(real_server, world):
    cwd, home = world
    denied = json.loads(_text(real_server.call(_project(_event("find / -name x", cwd, home)))))
    specific = denied["hookSpecificOutput"]
    assert specific["permissionDecision"] == "deny"
    assert specific["permissionDecisionReason"].startswith("[bitranox: block-unbounded-find.py]")
    assert _text(real_server.call(_project(_event("echo hi", cwd, home)))) == "{}"


def test_a_malformed_line_is_ignored_and_a_notification_gets_no_reply(real_server):
    real_server.send(b"{this is not json\n")
    real_server.send(b"[1, 2, 3]\n")
    real_server.send({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
    request_id = real_server.send_request("ping")
    reply = real_server._replies.get(timeout=REPLY_TIMEOUT)
    assert reply.get("id") == request_id, reply
    assert real_server.proc.poll() is None


def test_closing_stdin_ends_the_process_within_2_s(real_server):
    real_server.proc.stdin.close()
    assert real_server.proc.wait(timeout=2) == 0


# --- failures are visible but never block ------------------------------------------------------


def test_a_raising_dispatch_answers_is_error_and_one_stderr_line_without_the_payload(tmp_path, world):
    cwd, home = world
    driver = tmp_path / "raising_driver.py"
    driver.write_text(_RAISING_DRIVER, encoding="utf-8", newline="\n")
    env = _server_env(home, cwd, tmp_path)
    server = Server([sys.executable, str(driver), str(HOOKS_DIR)], env, cwd)
    try:
        result = server.call(_project(_event("echo hunter2-SECRET-TOKEN", cwd, home, use_id="toolu_raise",
                                             session="raise-session")))
        assert result["isError"] is True
        assert _text(result) == "bitranox hook server: RuntimeError in dispatch"
        server.proc.stdin.close()
        server.proc.wait(timeout=10)
        lines = [line for line in server.stderr_text().splitlines() if line.strip()]
        assert lines == ["bitranox hook server: RuntimeError in dispatch"]
        heartbeat = S.parse_heartbeat((home / ".claude/bitranox/hook-server/raise-session.json")
                                      .read_text(encoding="utf-8"))
        assert heartbeat is not None and heartbeat.status is S.HeartbeatStatus.ERROR
        assert "toolu_raise" not in heartbeat.answered_ids
    finally:
        server.close()


@pytest.mark.parametrize("event_name", ["Stop", "PostToolUse", "UserPromptSubmit", "pretooluse", ""])
def test_a_call_naming_an_event_other_than_pretooluse_is_refused_without_running_anything(
        tmp_path, world, event_name):
    """The tool is in the model's tool list: arguments naming Stop would run Stop's scripts in the
    server. The raising driver answers "RuntimeError in dispatch" whenever the dispatch runs; "" is
    an absent hook_event_name (hooks.json always sends it)."""
    cwd, home = world
    driver = tmp_path / "raising_driver.py"
    driver.write_text(_RAISING_DRIVER, encoding="utf-8", newline="\n")
    server = Server([sys.executable, str(driver), str(HOOKS_DIR)], _server_env(home, cwd, tmp_path), cwd)
    try:
        event = _event("echo hunter2-SECRET-TOKEN", cwd, home, use_id="toolu_other_event",
                       session="other-event", hook_event_name=event_name)
        result = server.call(_project(event))
        assert result["isError"] is True
        assert _text(result) == "bitranox hook server: only PreToolUse is served"
        server.proc.stdin.close()
        server.proc.wait(timeout=10)
        lines = [line for line in server.stderr_text().splitlines() if line.strip()]
        assert lines == ["bitranox hook server: only PreToolUse is served in arguments"]  # stderr names the stage
        assert not (home / ".claude/bitranox/hook-server/other-event.json").exists()
    finally:
        server.close()


def test_an_answer_over_the_cap_answers_is_error_instead_of_a_message_claude_code_refuses(tmp_path, world):
    cwd, home = world
    driver = tmp_path / "large_driver.py"
    driver.write_text(_LARGE_ANSWER_DRIVER, encoding="utf-8", newline="\n")
    server = Server([sys.executable, str(driver), str(HOOKS_DIR)], _server_env(home, cwd, tmp_path), cwd)
    try:
        small = server.call(_project(_event("echo 1048576", cwd, home, use_id="toolu_small", session="big")))
        assert small["isError"] is False
        assert len(json.loads(_text(small))["hookSpecificOutput"]["permissionDecisionReason"]) == 1024 * 1024
        for command, use_id in ((f"echo {S.MAX_ANSWER_BYTES}", "toolu_raw"),
                                (f"echo ESCAPED {S.MAX_ANSWER_BYTES // 3}", "toolu_escaped")):
            result = server.call(_project(_event(command, cwd, home, use_id=use_id, session="big")))
            assert result["isError"] is True
            assert _text(result) == "bitranox hook server: answer too large to send"
        assert max(len(line) for line in server.stdout_lines) < S.MAX_ANSWER_BYTES
        heartbeat = S.parse_heartbeat((home / ".claude/bitranox/hook-server/big.json").read_text(encoding="utf-8"))
        assert heartbeat is not None and heartbeat.status is S.HeartbeatStatus.ERROR
        assert "toolu_small" in heartbeat.answered_ids and "toolu_escaped" not in heartbeat.answered_ids
    finally:
        server.close()


def test_the_answer_cap_stays_below_the_message_size_claude_code_was_measured_to_refuse():
    assert S.MAX_ANSWER_BYTES + 4096 < 16 * 1024 * 1024

def test_hooks_off_answers_no_opinion(tmp_path, world):
    cwd, home = world
    server = _start(HOOKS_DIR, _server_env(home, cwd, tmp_path, BITRANOX_HOOKS_OFF="1"), cwd)
    try:
        assert _text(server.call(_project(_event("find / -name x", cwd, home)))) == "{}"
    finally:
        server.close()


def test_a_request_line_over_the_cap_answers_is_error_without_growing_past_it(tmp_path, world):
    cwd, home = world
    server = _start(HOOKS_DIR, _server_env(home, cwd, tmp_path), cwd)
    try:
        status = Path(f"/proc/{server.proc.pid}/status")
        rss_before = _status_kib(status, "VmRSS") if status.exists() else None
        # 160 MiB, sent in 1 MiB pieces: a server that held the line would grow past the bound below.
        head = b'{"method":"tools/call","params":{"name":"pretooluse","arguments":{"tool_input":"'
        piece = b"x" * (1024 * 1024)
        tail = b'"}},"jsonrpc":"2.0","id":77}\n'

        def write_line():
            server.send(head)
            for _ in range(160):
                server.send(piece)
            server.send(tail)

        writer = threading.Thread(target=write_line, daemon=True)
        writer.start()
        result = server.reply(77, timeout=120)["result"]
        writer.join(timeout=60)
        assert result["isError"] is True
        assert _text(result) == "bitranox hook server: event too large to check"
        if rss_before is not None:  # Linux: the high-water mark since start, in KiB
            grown_mib = (_status_kib(status, "VmHWM") - rss_before) / 1024
            assert grown_mib < 96, grown_mib
        assert server.request("ping")["result"] == {}
    finally:
        server.close()


def _status_kib(status, field):
    for row in status.read_text(encoding="utf-8").splitlines():
        if row.startswith(field + ":"):
            return int(row.split()[1])
    raise AssertionError(f"{field} not in {status}")


def test_a_secret_in_the_event_never_reaches_server_stderr_unless_debug_is_set(tmp_path, world):
    cwd, home = world
    hooks = _probe_copy(tmp_path)
    secret = "hunter2-SECRET-TOKEN"
    seen = {}
    for debug in (None, "1"):
        extra = {"BITRANOX_HOOK_SERVER_DEBUG": debug} if debug else {}
        server = _start(hooks, _server_env(home, cwd, tmp_path, **extra), cwd)
        try:
            server.call(_project(_event(f"echo PROBE_LEAK password={secret}", cwd, home)))
            server.call({"tool_input": "not json"})
            server.proc.stdin.close()
            server.proc.wait(timeout=10)
            seen[debug] = server.stderr_text()
        finally:
            server.close()
    assert secret not in seen[None], seen[None]
    assert "bitranox hook server: ValueError in arguments" in seen[None]
    assert secret in seen["1"], "liveness: with the debug variable the probe's stderr must show"


# --- fd 0 and fd 1 belong to the protocol ------------------------------------------------------


@pytest.mark.parametrize("marker", ["PROBE_FD1", "PROBE_CHILD"])
def test_output_on_fd_1_does_not_corrupt_the_json_rpc_stream(probe_server, world, marker):
    cwd, home = world
    result = probe_server.call(_project(_event(f"echo {marker}", cwd, home)))
    assert result["isError"] is False
    assert probe_server.request("ping")["result"] == {}
    for line in probe_server.stdout_lines:
        json.loads(line)
    assert all(b"garbage" not in line for line in probe_server.stdout_lines)
    time.sleep(0.5)
    assert "garbage" in probe_server.stderr_text(), "liveness: the probe's output went somewhere"


def test_a_child_reading_stdin_to_eof_does_not_hold_the_next_request(probe_server, world):
    cwd, home = world
    probe_server.call(_project(_event("echo PROBE_STDIN", cwd, home)), timeout=30)
    start = time.monotonic()
    assert probe_server.request("ping", timeout=2)["result"] == {}
    assert time.monotonic() - start < 2


# --- the event as the scripts see it -----------------------------------------------------------


def test_the_event_cwd_is_applied_a_removed_one_falls_back_and_the_server_waits_in_the_neutral_dir(
        probe_server, world, tmp_path):
    cwd, home = world
    answer = json.loads(_text(probe_server.call(_project(_event("echo PROBE_CWD", cwd, home)))))
    assert answer["hookSpecificOutput"]["additionalContext"] == f"cwd={cwd}"
    gone = tmp_path / "gone" / "deeper"
    answer = json.loads(_text(probe_server.call(_project(_event("echo PROBE_CWD", gone, home)))))
    assert answer["hookSpecificOutput"]["additionalContext"] == f"cwd={tmp_path}"
    if sys.platform.startswith("linux"):
        assert os.readlink(f"/proc/{probe_server.proc.pid}/cwd") == str(tmp_path / "plugin-data")


def test_non_ascii_commands_answer_as_the_process_path(tmp_path, world):
    """Non-ASCII text through both paths. The PROBE_ECHO commands put the command into the answer,
    so a server that decoded the request with the wrong codec differs; the `git commit` one is a
    gated event, so it also crosses the child dispatcher's stdin."""
    cwd, _home = world
    hooks = _probe_copy(tmp_path)
    homes = {arm: tmp_path / f"home-{arm}" for arm in ("process", "server")}
    word = f"Gr{chr(0x00F6)}{chr(0x00DF)}e {EM_DASH} {chr(0x5927)}"
    commands = [f'git commit -m "{word}"', f'echo "a {EM_DASH} b" > notes.md',
                f"echo PROBE_ECHO {word}", f'git commit -m "PROBE_ECHO {word}"']
    server = _start(hooks, _server_env(homes["server"], cwd, tmp_path), cwd)
    try:
        for n, command in enumerate(commands):
            events = {arm: _event(command, cwd, homes[arm], use_id=f"toolu_utf_{n}") for arm in homes}
            by_server = _text(server.call(_project(events["server"])))
            by_process = _process_answer(events["process"], _env(homes["process"], cwd), cwd, hooks)
            assert by_server.replace(str(homes["server"]), "<HOME>") == \
                by_process.replace(str(homes["process"]), "<HOME>"), command
            if "PROBE_ECHO" in command:
                context = json.loads(by_server)["hookSpecificOutput"]["additionalContext"]
                assert f"command={command}" in context, "liveness: the echo must carry the text unchanged"
    finally:
        server.close()


def test_an_absent_field_gives_a_rebuilt_event_with_the_same_keys(world):
    cwd, home = world
    original = _event("ls", cwd, home)
    del original["tool_use_id"]
    rebuilt = S.HookCallInput.from_arguments(_project(original)).event()
    assert set(rebuilt) == set(original)
    assert rebuilt == original
    with_agent = dict(original, agent_id="a1b2", agent_type="general-purpose")
    assert S.HookCallInput.from_arguments(_project(with_agent)).event() == with_agent


@pytest.mark.parametrize("arguments", [{"tool_input": "not json"}, {"tool_input": "[1, 2]"},
                                       {"tool_name": 5}, "not an object"])
def test_arguments_that_are_not_what_claude_code_sends_are_refused(arguments):
    with pytest.raises(ValueError):
        S.HookCallInput.from_arguments(arguments)


# --- heartbeat ---------------------------------------------------------------------------------


def test_the_heartbeat_is_written_only_for_a_pretooluse_request_with_a_tool_use_id(probe_server, world):
    cwd, home = world
    server = probe_server
    server_pid = _resident_pid(server, cwd, home)
    beats = home / ".claude" / "bitranox" / "hook-server"
    server.call(_project(_event("echo hi", cwd, home, use_id="toolu_hb_1", session="hb-one")))
    server.call(_project(_event("echo hi", cwd, home, use_id="toolu_hb_2", session="hb-one")))
    beat = S.parse_heartbeat((beats / "hb-one.json").read_text(encoding="utf-8"))
    assert beat is not None
    assert (beat.version, beat.status, beat.pid) == (S.HEARTBEAT_VERSION, S.HeartbeatStatus.OK, server_pid)
    assert beat.answered_ids == ("toolu_hb_1", "toolu_hb_2")
    no_id = _event("echo hi", cwd, home, session="hb-two")
    del no_id["tool_use_id"]
    server.call(_project(no_id))
    other_event = _event("echo hi", cwd, home, use_id="toolu_hb_3", session="hb-three",
                         hook_event_name="PostToolUse")
    server.call(_project(other_event))
    server.call(_project(_event("echo hi", cwd, home, use_id="toolu_hb_4", session="../escape")))
    assert sorted(p.name for p in beats.iterdir()) == ["hb-one.json"]
    assert not (home / ".claude" / "bitranox" / "escape.json").exists()


@pytest.mark.parametrize("session", ["../x", "a/b", "", "with space", "x" * 300])
def test_a_session_id_that_is_not_a_plain_name_builds_no_heartbeat_path(session):
    assert S.heartbeat_path(session) is None


def test_the_heartbeat_parser_refuses_a_record_of_another_shape():
    good = {"version": S.HEARTBEAT_VERSION, "pid": 7, "at_epoch": 1.5, "status": "ok", "answered_ids": ["t1"]}
    assert S.parse_heartbeat(json.dumps(good)).answered_ids == ("t1",)
    for bad in ["", "[]", json.dumps(dict(good, version=99)), json.dumps(dict(good, status="maybe")),
                json.dumps(dict(good, answered_ids=[1])), json.dumps({k: v for k, v in good.items() if k != "pid"})]:
        assert S.parse_heartbeat(bad) is None, bad


# --- concurrency: worker threads, one lock, a child process for long events --------------------


def test_a_gated_event_runs_in_a_child_process_while_a_second_request_is_answered(tmp_path, world):
    cwd, home = world
    hooks = _probe_copy(tmp_path)
    (hooks / "repo-gate.py").write_text(_GATE_STUB, encoding="utf-8", newline="\n")
    pid_file = tmp_path / "gate.pid"
    server = _start(hooks, _server_env(home, cwd, tmp_path, PROBE_GATE_PID_FILE=str(pid_file)), cwd)
    try:
        gated = server.send_request("tools/call", {"name": S.TOOL_NAME, "arguments": _project(
            _event("git commit -m x", cwd, home, use_id="toolu_gated"))})
        time.sleep(0.5)
        start = time.monotonic()
        quick = server.call(_project(_event("echo hi", cwd, home, use_id="toolu_quick")), timeout=10)
        assert time.monotonic() - start < 2
        assert quick["isError"] is False
        assert gated not in server._pending, "the gated call answered before the quick one"
        assert server.reply(gated, timeout=60)["result"]["isError"] is False
        assert int(pid_file.read_text(encoding="utf-8")) != _resident_pid(server, cwd, home)
    finally:
        server.close()


def test_an_event_that_cannot_take_the_lock_in_time_runs_in_a_child_process(probe_server, world):
    cwd, home = world
    server_pid = _resident_pid(probe_server, cwd, home)  # before the slow call takes the lock
    slow = probe_server.send_request("tools/call", {"name": S.TOOL_NAME, "arguments": _project(
        _event("echo PROBE_SLOW", cwd, home, use_id="toolu_slow"))})
    time.sleep(0.5)
    start = time.monotonic()
    other = probe_server.call(_project(_event("echo PROBE_PID", cwd, home, use_id="toolu_other")), timeout=30)
    waited = time.monotonic() - start
    context = json.loads(_text(other))["hookSpecificOutput"]["additionalContext"]
    assert context != f"pid={server_pid}"
    assert context.startswith("pid=")
    assert S.LOCK_WAIT_SECONDS <= waited < 7, waited
    assert slow not in probe_server._pending
    probe_server.reply(slow, timeout=30)


def _touch(path):
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))


@pytest.mark.parametrize("module", ["hook_server.py", "hook_dispatch.py", "claude_paths.py", "hook_registrations.py"])
def test_a_changed_server_module_or_server_helper_answers_then_exits(tmp_path, world, module):
    """hook_server.py, hook_dispatch.py and the helpers the server process itself imports: none is
    evicted on a change, so only a new process runs the new code."""
    cwd, home = world
    hooks = _hooks_copy(tmp_path)
    server = _start(hooks, _server_env(home, cwd, tmp_path), cwd)
    try:
        assert _text(server.call(_project(_event("echo hi", cwd, home)))) == "{}"
        _touch(hooks / module)
        assert _text(server.call(_project(_event("echo hi", cwd, home)))) == "{}"
        assert server.proc.wait(timeout=15) == 0
    finally:
        server.close()


def test_a_changed_helper_only_the_scripts_import_reloads_without_a_restart(tmp_path, world):
    cwd, home = world
    hooks = _hooks_copy(tmp_path)
    server = _start(hooks, _server_env(home, cwd, tmp_path), cwd)
    try:
        assert _text(server.call(_project(_event("echo hi", cwd, home)))) == "{}"
        _touch(hooks / "shell_text.py")
        assert _text(server.call(_project(_event("echo hi", cwd, home)))) == "{}"
        time.sleep(1)  # a restart-flagged answer exits within the grace period; one call was in flight
        assert server.proc.poll() is None
        assert _text(server.call(_project(_event("echo hi", cwd, home)))) == "{}"
    finally:
        server.close()


# --- parity with the process path, through the input template ---------------------------------


def test_every_sample_event_projected_through_the_template_answers_as_the_process_path(tmp_path, world):
    """Task 1's sample events, forward then reversed, each with the two stdin keys the template
    does not carry (`prompt_id`, `effort`): process dispatch of the original event against the
    server's answer for its projection. Separate HOMEs per arm."""
    cwd, _home = world
    homes = {arm: tmp_path / f"home-{arm}" for arm in ("process", "server")}
    events = _pre_tool_events(cwd)
    sequence = list(enumerate(events)) + [(n + len(events), e) for n, e in enumerate(reversed(events))]
    server = _start(HOOKS_DIR, _server_env(homes["server"], cwd, tmp_path), cwd)
    denied = 0
    try:
        for n, (tool, tool_input) in sequence:
            originals = {arm: dict(json.loads(_payload(tool, tool_input, homes[arm], cwd, f"toolu_e2e_{n}")),
                                   prompt_id="p-1", effort={"level": "medium"}) for arm in homes}
            by_server = _text(server.call(_project(originals["server"])))
            by_process = _process_answer(originals["process"], _env(homes["process"], cwd), cwd)
            assert by_server.replace(str(homes["server"]), "<HOME>") == \
                by_process.replace(str(homes["process"]), "<HOME>"), (n, tool, tool_input)
            denied += '"deny"' in by_server
    finally:
        server.close()
    assert denied, "liveness: no event was refused, so a lost deny could not have shown"


# --- every key a PreToolUse script reads is carried by the template ----------------------------


_EVENT_SOURCES = ("stdin", "parse_pre_tool_use", "parse_hook_event")
_EVENT_PARAMS = frozenset({"event", "hook_input", "fields"})
_FIELD_READERS = frozenset({"_text", "_flag"})


def _event_names(scope):
    """Names in ``scope`` that hold the hook event: read from stdin or a hook_event parser, or a
    parameter called event / hook_input / fields."""
    names = set()
    if not isinstance(scope, ast.Module):
        names |= {a.arg for a in ast.walk(scope.args) if isinstance(a, ast.arg) and a.arg in _EVENT_PARAMS}
    for node in ast.walk(scope):
        target = value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)):
            target, value = node.target, node.value
        if isinstance(target, ast.Name) and value is not None and any(s in ast.dump(value) for s in _EVENT_SOURCES):
            names.add(target.id)
    return names


def _keys_read(scope, names):
    keys = set()
    for node in ast.walk(scope):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and isinstance(node.func.value, ast.Name) and node.func.value.id in names and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            keys.add(node.args[0].value)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FIELD_READERS
              and len(node.args) == 2 and isinstance(node.args[0], ast.Name) and node.args[0].id in names
              and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)):
            keys.add(node.args[1].value)
        elif (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in names
              and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
            keys.add(node.slice.value)
    return keys


def _pretooluse_sources(hooks):
    """Every PreToolUse script in dispatch.json and every hooks-dir module they import, transitively."""
    listing = json.loads((hooks / "dispatch.json").read_text(encoding="utf-8"))["PreToolUse"]
    todo, seen = [hooks / entry["script"] for entry in listing], set()
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        for node in ast.walk(ast.parse(path.read_bytes())):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                modules = [node.module]
            todo += [hooks / f"{m}.py" for m in modules if (hooks / f"{m}.py").is_file()]
    return seen


def _other_event_keys(hooks):
    """Keys hook_event.py declares for events other than PreToolUse: absent from a PreToolUse event in
    both paths, so a shared script reading them sees the same None either way."""
    tree = ast.parse((hooks / "hook_event.py").read_bytes())
    fields, bases = {}, {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            fields[node.name] = {s.target.id for s in node.body
                                 if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name)}
            bases[node.name] = [b.id for b in node.bases if isinstance(b, ast.Name)]

    def closure(name):
        return fields.get(name, set()).union(*(closure(b) for b in bases.get(name, [])))

    events = [n for n in fields if "HookEventBase" in bases[n] or any(b in fields for b in bases[n])]
    events = [n for n in events if n.endswith("Event")]
    return set().union(*(closure(n) for n in events)) - closure("PreToolUseEvent")


def _event_keys_read(hooks):
    keys = set()
    for path in _pretooluse_sources(hooks):
        tree = ast.parse(path.read_bytes())
        for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))]:
            keys |= _keys_read(scope, _event_names(scope))
    return keys - _other_event_keys(hooks)


def test_every_event_key_a_pretooluse_script_reads_is_in_the_input_list():
    read = _event_keys_read(HOOKS_DIR)
    core = {"tool_name", "tool_input", "cwd", "session_id", "tool_use_id"}
    assert core <= read, "liveness: the scan finds the core keys"
    assert read <= set(S.INPUT_FIELDS), sorted(read - set(S.INPUT_FIELDS))


def test_the_key_scan_reports_a_script_reading_a_key_the_list_does_not_carry(tmp_path):
    hooks = _hooks_copy(tmp_path)
    (hooks / "zz-reads-prompt-id.py").write_text(
        "import json\nimport sys\n\n\ndef main():\n    event = json.load(sys.stdin)\n"
        "    return 0 if event.get(\"prompt_id\") else 0\n\n\nif __name__ == \"__main__\":\n    sys.exit(main())\n",
        encoding="utf-8", newline="\n")
    listing = json.loads((hooks / "dispatch.json").read_text(encoding="utf-8"))
    listing["PreToolUse"].append({"script": "zz-reads-prompt-id.py"})
    (hooks / "dispatch.json").write_text(json.dumps(listing), encoding="utf-8", newline="\n")
    assert _event_keys_read(hooks) - set(S.INPUT_FIELDS) == {"prompt_id"}


# --- a child that runs out of time -------------------------------------------------------------


def _slow_dispatcher(tmp_path, body, child_timeout):
    """A dispatcher over the real hooks whose child process runs ``body`` instead of the dispatch."""
    hooks = _hooks_copy(tmp_path)
    (hooks / "hook_dispatch.py").write_text(body, encoding="utf-8", newline="\n")
    neutral = tmp_path / "neutral"
    neutral.mkdir()
    return S.ResidentDispatcher(neutral=neutral, hooks_dir=hooks, child_timeout=child_timeout)


def _hook_call(command, cwd, home):
    return S.HookCallInput.from_arguments(_project(_event(command, cwd, home)))


def test_a_gated_child_past_its_time_answers_deny(tmp_path, world):
    cwd, home = world
    dispatcher = _slow_dispatcher(tmp_path, "import time\ntime.sleep(120)\n", 2.0)
    started = time.monotonic()
    answer = dispatcher(_hook_call("git commit -F msg.txt", cwd, home)).answer
    assert time.monotonic() - started < 60
    said = json.loads(answer.stdout)["hookSpecificOutput"]
    assert (said["hookEventName"], said["permissionDecision"]) == ("PreToolUse", "deny")
    assert "did not finish within 2 s" in said["permissionDecisionReason"]
    assert "bash githooks/pre-push < /dev/null" in said["permissionDecisionReason"]


def test_an_ungated_child_past_its_time_still_answers_is_error(tmp_path, world):
    """The lock is held, so an ordinary command lands in a child as well."""
    cwd, home = world
    dispatcher = _slow_dispatcher(tmp_path, "import time\ntime.sleep(120)\n", 2.0)
    dispatcher._lock_wait = 0.1
    dispatcher._gate = dispatcher._load_gate()
    with dispatcher._lock, pytest.raises(S.ChildTimedOut):
        dispatcher(_hook_call("ls", cwd, home))


def test_a_gated_child_past_its_time_is_refused_while_the_lock_is_busy(tmp_path, world):
    cwd, home = world
    dispatcher = _slow_dispatcher(tmp_path, "import time\ntime.sleep(120)\n", 2.0)
    dispatcher._lock_wait = 0.1
    dispatcher._gate = dispatcher._load_gate()
    with dispatcher._lock:
        assert '"deny"' in dispatcher(_hook_call("git push", cwd, home)).answer.stdout


def test_a_gated_child_that_crashes_still_answers_is_error(tmp_path, world):
    cwd, home = world
    dispatcher = _slow_dispatcher(tmp_path, "raise SystemExit(3)\n", 60.0)
    with pytest.raises(S.ChildDispatchFailed, match="exit 3"):
        dispatcher(_hook_call("git commit -F msg.txt", cwd, home))


def test_a_restart_waits_as_long_as_a_gated_child_may_run():
    """A server that exits earlier drops the gate's call, and its commit runs unchecked."""
    assert S._RESTART_GRACE_SECONDS >= S.CHILD_TIMEOUT_SECONDS


def test_only_one_worker_waits_for_a_restart(monkeypatch):
    ended = []
    monkeypatch.setattr(S.os, "_exit", ended.append)
    server = object.__new__(S._Server)
    server._active_lock, server._active, server._exiting = threading.Lock(), 1, True
    server._exit_when_idle()
    assert ended == []
    server._exiting = False
    server._exit_when_idle()
    assert ended == [0]
