"""process_tree: a bounded run ends the whole tree it started."""

import os
import sys
import time
from pathlib import Path

import process_tree as PT
import pytest

SLEEPER = "import time; time.sleep(120)"
#: Starts a sleeping child, writes the child's pid, then sleeps itself.
PARENT = ("import subprocess, sys, time, pathlib; "
          "c = subprocess.Popen([sys.executable, '-c', %r]); "
          "p = pathlib.Path(sys.argv[1]); t = p.with_suffix('.tmp'); t.write_text(str(c.pid)); t.replace(p); "
          "time.sleep(120)" % SLEEPER)


def _gone(pid: int) -> bool:
    """Has ``pid`` ended (a zombie counts), within ten seconds?"""
    from process_liveness import pid_alive
    for _ in range(100):
        if not pid_alive(pid):
            return True
        try:
            stat = Path("/proc/%d/stat" % pid).read_text(encoding="utf-8")
        except OSError:  # gone since the check above, or no /proc on this system: ask again
            stat = ""
        if stat.rpartition(")")[2].split()[:1] == ["Z"]:
            return True
        time.sleep(0.1)
    return False


def test_a_finished_command_gives_its_exit_code_and_its_output(tmp_path):
    out = tmp_path / "out.txt"
    code = PT.run_bounded([sys.executable, "-c", "import sys; print('a'); print('b', file=sys.stderr); sys.exit(3)"],
                          cwd=str(tmp_path), env=None, output=out, timeout=60)
    assert code == 3
    assert set(out.read_text(encoding="utf-8").split()) == {"a", "b"}


def test_a_command_past_its_time_is_ended_with_its_children(tmp_path):
    pid_file = tmp_path / "pid"
    started = time.monotonic()
    code = PT.run_bounded([sys.executable, "-c", PARENT, str(pid_file)], cwd=str(tmp_path), env=None,
                          output=tmp_path / "out.txt", timeout=5)
    assert code is None
    assert 5 <= time.monotonic() - started < 40
    assert _gone(int(pid_file.read_text(encoding="utf-8")))


def test_a_command_that_cannot_start_raises(tmp_path):
    with pytest.raises(OSError):
        PT.run_bounded([str(tmp_path / "missing")], cwd=str(tmp_path), env=None,
                       output=tmp_path / "out.txt", timeout=5)


@pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX")
def test_the_child_stays_in_the_callers_process_group(tmp_path):
    out = tmp_path / "out.txt"
    PT.run_bounded([sys.executable, "-c", "import os; print(os.getpgrp())"], cwd=str(tmp_path), env=None,
                   output=out, timeout=60)
    assert int(out.read_text(encoding="utf-8")) == os.getpgrp()


def test_ending_a_process_that_is_gone_is_no_error():
    PT.end_tree(2 ** 22 + 1)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no ps")
def test_ps_is_asked_for_each_column_by_itself(monkeypatch):
    """BSD ps takes the rest of `-o pid=,ppid=` as one header and prints a single column."""
    asked = []

    def run(cmd, **kw):
        asked.append(cmd)
        raise OSError("stop here")

    monkeypatch.setattr(PT.subprocess, "run", run)
    PT.descendants(1)
    assert [cmd[cmd.index("-A") + 1:] for cmd in asked] == [["-o", "pid=", "-o", "ppid="]]
