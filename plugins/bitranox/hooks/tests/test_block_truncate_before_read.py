"""block-truncate-before-read: a Python program that opens a file for writing before reading it."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import block_truncate_before_read as G

_HOOK = Path(__file__).resolve().parent.parent / "block-truncate-before-read.py"


def heredoc(program):
    return "python3 - <<'PY'\n" + program + "PY\n"


@pytest.mark.parametrize("program", [
    "open(p, 'w').write(open(p).read().upper())\n",
    "open(p,'w').write(open(S).read()+'\\n'+open(p).read())\n",       # the recorded prepend
    "open(p, mode='wb').write(fix(open(p, 'rb').read()))\n",
    "Path(p).open('w').write(Path(p).read_text())\n",
    "with open(p, 'w') as f:\n    f.write(open(p).read())\n",
    "with open(p, 'w') as f, open(p) as g:\n    f.write(g.read())\n",
])
def test_a_write_open_before_a_read_of_the_same_path_is_found(program):
    assert G.truncating_reads(program)


@pytest.mark.parametrize("program", [
    "Path(p).write_text(Path(p).read_text().upper())\n",     # arguments are read first
    "s = open(p).read()\nopen(p, 'w').write(s.upper())\n",
    "json.dump(json.load(open(p)), open(p, 'w'))\n",           # the load runs first
    "open(q, 'w').write(open(p).read())\n",                     # another path
    "open(p, 'a').write(open(p).read())\n",                     # append does not truncate
    "with open(p, 'w') as f:\n    f.write(s)\nprint(open(p).read())\n",   # read after the with
    "not python (\n",
])
def test_reading_first_or_another_path_is_let_through(program):
    assert not G.truncating_reads(program)


def test_a_python_c_program_is_judged_too():
    command = "python3 -c \"p='x.md'; open(p,'w').write(open(p).read().strip())\" && echo ok"
    assert G.assess(command) is not None


def test_a_script_authored_into_a_file_is_not_judged():
    assert G.assess("cat > f.py <<'PY'\nopen(p, 'w').write(open(p).read())\nPY\n") is None


def test_the_refusal_names_the_safe_shape():
    message = G.assess(heredoc("open(p, 'w').write(open(p).read())\n"))
    assert "read_text" in message and "write_text" in message


def _run(command, tool_name="Bash"):
    event = {"hook_event_name": "PreToolUse", "tool_name": tool_name,
             "tool_input": {"command": command}}
    return subprocess.run([sys.executable, str(_HOOK)], input=json.dumps(event),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_main_refuses_with_the_block_code():
    proc = _run(heredoc("open(p, 'w').write(open(p).read())\n"))
    assert proc.returncode == 2 and "BLOCKED" in proc.stderr


@pytest.mark.parametrize("stdin", ["", "not json", json.dumps({"tool_name": "Bash"})])
def test_main_passes_on_junk(stdin):
    proc = subprocess.run([sys.executable, str(_HOOK)], input=stdin, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0


def test_powershell_is_not_judged():
    assert _run("open(p, 'w').write(open(p).read())", tool_name="PowerShell").returncode == 0
