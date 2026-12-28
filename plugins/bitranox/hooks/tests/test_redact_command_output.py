"""Tests for redact-command-output.py: no credential a command printed stays readable.

The hook runs as its own process or through the real dispatcher, the way Claude Code starts it.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import redact_command_output as rco

SECRET = "Xk9-planted-Value7"
HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "redact-command-output.py"


def _response(stdout="", stderr="", **more):
    return {"stdout": stdout, "stderr": stderr, "interrupted": False, "isImage": False,
            "noOutputExpected": False, **more}


def _run(event, *argv):
    done = subprocess.run([sys.executable, *(argv or (str(HOOK),))], input=json.dumps(event),
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout, done.stderr


def _post(response, tool="Bash"):
    return {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {"command": "x"},
            "session_id": "redact-test", "tool_response": response}


def _specific(event, *argv):
    return json.loads(_run(event, *argv)[0])["hookSpecificOutput"]


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_a_printed_password_is_replaced_and_every_other_field_is_kept(tool, stream):
    response = _response(**{stream: f"user: bob\npassword: {SECRET}\nport: 80"}, futureField=[1])
    specific = _specific(_post(response, tool))
    assert specific["updatedToolOutput"] == {
        **response, stream: "user: bob\npassword: [REDACTED]\nport: 80"}
    assert "1 value" in specific["additionalContext"]
    assert SECRET not in json.dumps(specific)


@pytest.mark.parametrize("response", [
    _response("all fine\nsrc/watch_pass.py:12: x = 1"), _response(), "plain text", None,
    {"stdout": 5}])
def test_output_without_a_credential_gets_no_answer(response):
    assert _run(_post(response)) == ("", "")


def test_unreadable_stdin_is_no_error():
    done = subprocess.run([sys.executable, str(HOOK)], input="{", capture_output=True, text=True,
                          timeout=60)
    assert (done.returncode, done.stdout) == (0, "")


def test_a_failed_command_gets_a_warning_without_the_value():
    event = {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "session_id": "r",
             "tool_input": {"command": "x"}, "error": f"Exit code 3\npassword: {SECRET}"}
    specific = _specific(event)
    assert "updatedToolOutput" not in specific
    assert "rotate" in specific["additionalContext"].lower()
    assert SECRET not in json.dumps(specific)


# --- the full copy Claude Code keeps of a long output ---

def _saved(tmp_path, text, folder="tool-results"):
    path = tmp_path / folder / "b1.txt"
    path.parent.mkdir()
    path.write_bytes(text.encode("utf-8"))
    return path


def test_the_saved_copy_of_a_long_output_is_redacted_too(tmp_path):
    path = _saved(tmp_path, f"start\r\npassword: {SECRET}\r\nend \u00e4\n")
    mode = path.stat().st_mode
    specific = _specific(_post(_response("start", persistedOutputPath=str(path))))
    assert path.read_bytes() == "start\r\npassword: [REDACTED]\r\nend \u00e4\n".encode()
    assert path.stat().st_mode == mode
    assert os.listdir(path.parent) == ["b1.txt"]
    assert "saved" in specific["additionalContext"]


def test_a_path_outside_tool_results_is_never_written(tmp_path):
    path = _saved(tmp_path, f"password: {SECRET}\n", folder="elsewhere")
    assert _run(_post(_response("start", persistedOutputPath=str(path)))) == ("", "")
    assert SECRET in path.read_text()


@pytest.mark.skipif(sys.platform == "win32", reason="creating a symlink needs a privilege there")
def test_a_symlink_in_tool_results_is_not_followed(tmp_path):
    target = tmp_path / "target.txt"
    target.write_text(f"password: {SECRET}\n")
    link = tmp_path / "tool-results" / "b1.txt"
    link.parent.mkdir()
    link.symlink_to(target)
    _run(_post(_response("start", persistedOutputPath=str(link))))
    assert SECRET in target.read_text() and link.is_symlink()


def test_a_saved_copy_too_long_to_scan_is_named_as_unscanned(tmp_path):
    path = _saved(tmp_path, "x" * (rco.MAX_SAVED_BYTES + 1))
    context = _specific(_post(_response(
        f"password: {SECRET}", persistedOutputPath=str(path))))["additionalContext"]
    assert "not scanned" in context


# --- through the registered dispatcher ---

@pytest.mark.parametrize("event", ["PostToolUse", "PostToolUseFailure"])
def test_the_registered_dispatcher_delivers_the_answer(event):
    payload = _post(_response(f"password: {SECRET}"))
    if event == "PostToolUseFailure":
        payload = {**payload, "hook_event_name": event, "error": f"password: {SECRET}"}
        del payload["tool_response"]
    specific = _specific(payload, str(HOOKS_DIR / "hook_dispatch.py"), f"--event={event}")
    assert ("updatedToolOutput" in specific) == (event == "PostToolUse")
    assert "credential" in specific["additionalContext"]
    assert SECRET not in json.dumps(specific)


def test_a_clean_output_whose_long_copy_was_not_scanned_says_so(tmp_path):
    path = _saved(tmp_path, "x" * (rco.MAX_SAVED_BYTES + 1))
    specific = _specific(_post(_response("clean", persistedOutputPath=str(path))))
    assert "not scanned" in specific["additionalContext"]
    assert "updatedToolOutput" not in specific


def test_a_saved_copy_that_cannot_be_read_says_so(tmp_path):
    missing = tmp_path / "tool-results" / "gone.txt"
    specific = _specific(_post(_response("clean", persistedOutputPath=str(missing))))
    assert "not scanned" in specific["additionalContext"]


@pytest.mark.parametrize("odd", ["\ud83d", "\udce4", "\U0001f600"])
def test_odd_characters_do_not_cost_the_redaction(odd):
    payload = _post(_response(f"{odd}\npassword: {SECRET}"))
    specific = _specific(payload, str(HOOKS_DIR / "hook_dispatch.py"), "--event=PostToolUse")
    assert specific["updatedToolOutput"]["stdout"] == f"{odd}\npassword: [REDACTED]"
