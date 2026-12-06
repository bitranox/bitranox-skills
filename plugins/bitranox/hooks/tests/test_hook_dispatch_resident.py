"""The resident runner gives every PreToolUse script the answer a fresh process gives.

`ResidentRunner` loads each script once as a module and runs only its `if __name__ == "__main__":`
block per event. These tests hold it to `run_script` (today's per-event path, the parity oracle)
and to the guard, reload and isolation semantics the module docstring's Decisions name.

Three layers: one script through `ResidentRunner.run` in this process (guard semantics, reload of
a tmp helper, serial execution); a driver subprocess that runs a plan of steps against the real
hooks dir or a copy of it (parity, a real helper edited, `__main__` kept, memory); and
`dispatch_event` itself.
"""

import importlib
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import hook_dispatch as D
import pytest
from hook_dispatch import ResidentRunner, merge_runs, run_script

HOOKS_DIR = Path(__file__).resolve().parent.parent

# A plan of steps run in ONE process against one hooks dir, so module state lives across them as
# it does in a resident server. Each step appends one JSON value to the printed list.
_DRIVER = r'''
import json, os, sys
from pathlib import Path

hooks = Path(sys.argv[1]).resolve()
plan = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
if str(hooks) not in sys.path:
    sys.path.insert(0, str(hooks))
import hook_dispatch as D

main_before = sys.modules["__main__"]
runner = D.ResidentRunner(hooks_dir=hooks)
out = []


def bump(path, by_ns):
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + by_ns))


def peak_rss():
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


for step in plan:
    op = step["op"]
    if op == "preload":
        runner.preload([hooks / name for name, _ in D.listed_scripts("PreToolUse")])
        out.append(None)
    elif op == "event":
        refreshed = runner.refresh()
        answer = D.dispatch_event(step["payload"].encode("utf-8"), runner=runner.run)
        out.append({"rc": answer.rc, "stdout": answer.stdout, "stderr": answer.stderr,
                    "changed": refreshed.changed, "restart": refreshed.restart})
    elif op == "append":
        path = hooks / step["file"]
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(step["text"])
        bump(path, 10**9)
        out.append(None)
    elif op == "touch":
        bump(hooks / step["file"], step.get("by_ns", 10**9))
        out.append(None)
    elif op == "rss":
        out.append(peak_rss())
    elif op == "syspath":
        out.append(list(sys.path))
    elif op == "main":
        out.append({"main_kept": sys.modules["__main__"] is main_before,
                    "dispatcher_kept": sys.modules.get("hook_dispatch") is D})
print(json.dumps(out))
'''


def _nl(text):
    return text.replace("\r\n", "\n")


def _script(directory, name, body):
    path = directory / name
    path.write_text(body, encoding="utf-8", newline="\n")
    return path


def _bump(path, by_ns=10**9):
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + by_ns))


def _env(home, cwd):
    config = home / ".claude"
    config.mkdir(parents=True, exist_ok=True)
    (config / ".bitranox-memory.json").write_text('{"tmp_prune": "off"}', encoding="utf-8")
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CLAUDE_PLUGIN_ROOT=str(HOOKS_DIR.parent),
               CLAUDE_PROJECT_DIR=str(cwd), PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    for name in ("BITRANOX_DISPATCH_REPORT", "BITRANOX_HOOKS_OFF", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_TMPDIR"):
        env.pop(name, None)
    return env


def _payload(tool, tool_input, home, cwd, use_id):
    return json.dumps({"session_id": "resident-test", "transcript_path": str(home / "t.jsonl"),
                       "cwd": str(cwd), "permission_mode": "default", "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_use_id": use_id, "tool_input": tool_input})


def _pre_tool_events(cwd):
    """(tool, tool_input) pairs, some refused, so two in a row differ in command and in verdict."""
    md = cwd / "doc.md"
    md.write_text("| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
    commands = ["ls -la", "ssh host 'pgrep -f myproc'", "sleep 45 && echo done", "find / -name x.conf",
                "git add a.txt; git commit -m wip", "cat README.md | head -5"]
    events = [("Bash", {"command": c, "description": "step"}) for c in commands]
    events.append(("Agent", {"description": "d", "prompt": "Find the callers of f.",
                             "subagent_type": "general-purpose"}))
    events.append(("Write", {"file_path": str(md), "content": "x\n"}))
    return events


def _drive(hooks, plan, env, cwd, tmp_path, driver_dir=None):
    driver = (driver_dir or tmp_path) / "_resident_driver.py"
    driver.write_text(_DRIVER, encoding="utf-8", newline="\n")
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(driver), str(hooks), str(plan_file)], capture_output=True,
                          env=env, cwd=cwd, check=False, timeout=600)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-4000:]
    return json.loads(proc.stdout)


def _hooks_copy(tmp_path):
    copy = tmp_path / "hooks"
    shutil.copytree(HOOKS_DIR, copy, ignore=shutil.ignore_patterns("tests", "__pycache__", "mods"))
    return copy


def _listed(tool):
    """The PreToolUse scripts dispatch.json itself runs for ``tool``, read straight from the file."""
    entries = json.loads((HOOKS_DIR / "dispatch.json").read_text(encoding="utf-8"))["PreToolUse"]
    return [e["script"] for e in entries if "when" not in e or tool in e["when"].split("|")]


# --- parity with today's per-event path ---------------------------------------------------------


def test_every_pretooluse_script_answers_as_the_process_path_twice_over_in_another_order(tmp_path):
    """Each event through the resident runner, against the same event through `hook_dispatch.py`.

    The process arm starts one dispatcher per event (fresh modules, today's command hook); the
    resident arm runs the whole sequence in ONE runner, then again in reverse order, so state a
    script kept from the previous command would show as a difference. The script list is the one
    dispatch.json gives, not the hooks.json command group. Separate HOMEs per arm; a path naming
    either HOME is not a difference.
    """
    cwd = tmp_path / "project"
    cwd.mkdir()
    homes = {arm: tmp_path / f"home-{arm}" for arm in ("process", "resident")}
    events = _pre_tool_events(cwd)
    sequence = list(enumerate(events)) + [(n + len(events), e) for n, e in enumerate(reversed(events))]
    env = {arm: dict(_env(home, cwd), BITRANOX_DISPATCH_REPORT="1") for arm, home in homes.items()}

    def payload(arm, n, tool, tool_input):
        return _payload(tool, tool_input, homes[arm], cwd, f"toolu_resident_{n}")

    process = []
    for n, (tool, tool_input) in sequence:
        proc = subprocess.run([sys.executable, str(HOOKS_DIR / "hook_dispatch.py"), "--event=PreToolUse"],
                              input=payload("process", n, tool, tool_input).encode("utf-8"),
                              capture_output=True, env=env["process"], cwd=cwd, check=False, timeout=120)
        assert proc.returncode == 0, proc.stderr
        process.append(json.loads(proc.stdout))
    plan = [{"op": "preload"}] + [{"op": "event", "payload": payload("resident", n, tool, tool_input)}
                                  for n, (tool, tool_input) in sequence]
    resident = [json.loads(step["stdout"]) for step in _drive(HOOKS_DIR, plan, env["resident"], cwd, tmp_path)[1:]]

    compared, blocked, diffs = 0, set(), []
    for (n, (tool, _)), left, right in zip(sequence, process, resident, strict=True):
        assert [r["script"] for r in right] == _listed(tool), (n, tool)
        assert [r["script"] for r in left] == _listed(tool), (n, tool)
        for a, b in zip(left, right, strict=True):
            compared += 1
            one = tuple(str(a[k]).replace(str(homes["process"]), "<HOME>") for k in ("rc", "stdout", "stderr"))
            two = tuple(str(b[k]).replace(str(homes["resident"]), "<HOME>") for k in ("rc", "stdout", "stderr"))
            if one[0] == "2":
                blocked.add(a["script"])
            if one != two:
                diffs.append((n, tool, a["script"], one, two))
        merged = [merge_runs("PreToolUse", [D.HookRun(r["script"], r["rc"], r["stdout"], r["stderr"]) for r in runs])
                  for runs in (left, right)]
        assert merged[0].rc == merged[1].rc
        assert merged[0].stdout.replace(str(homes["process"]), "<HOME>") == \
            merged[1].stdout.replace(str(homes["resident"]), "<HOME>"), (n, tool)
    assert compared >= 100
    assert blocked, "liveness: no guard refused, so a block could not have differed"
    assert diffs == []


# --- the guard block runs per event, with each script's own semantics ---------------------------


def test_a_guard_that_swallows_an_exception_answers_0_and_one_that_does_not_answers_1(tmp_path):
    body = "import sys\n\ndef main():\n    raise ValueError('boom from main')\n\n\n"
    swallow = _script(tmp_path, "rr-swallow.py", body + (
        "if __name__ == '__main__':\n    try:\n        sys.exit(main())\n    except Exception:\n        sys.exit(0)\n"))
    plain = _script(tmp_path, "rr-plain.py", body + "if __name__ == '__main__':\n    sys.exit(main())\n")
    raised = _script(tmp_path, "rr-raise.py", (
        "def main():\n    print('ran')\n    return 2\n\n\nif __name__ == '__main__':\n    raise SystemExit(main())\n"))
    runner = ResidentRunner(hooks_dir=tmp_path)
    assert runner.run(swallow, b"{}").rc == 0
    failed = runner.run(plain, b"{}")
    assert failed.rc == 1
    assert "ValueError: boom from main" in failed.stderr
    third = runner.run(raised, b"{}")
    assert (third.rc, _nl(third.stdout)) == (2, "ran\n")
    for path in (swallow, plain, raised):
        assert (runner.run(path, b"{}").rc, run_script(path, b"{}").rc) in ((0, 0), (1, 1), (2, 2))


def test_the_top_level_runs_once_and_the_guard_block_on_every_event(tmp_path):
    """Module state outlives an event: what keeps it from leaking is the parity test's job."""
    path = _script(tmp_path, "rr-once.py", (
        "import sys\nSEEN = []\n\ndef main():\n"
        "    SEEN.append(sys.stdin.read())\n    print(SEEN)\n    return 0\n\n\n"
        "if __name__ == '__main__':\n    sys.exit(main())\n"))
    runner = ResidentRunner(hooks_dir=tmp_path)
    assert [_nl(runner.run(path, p).stdout) for p in (b"a", b"b")] == ["['a']\n", "['a', 'b']\n"]


@pytest.mark.parametrize("body", [
    "print('top', __name__ == '__main__')\n",
    "import sys\nprint('loud top level')\n\ndef main():\n    return 0\n\n\nif __name__ == '__main__':\n    sys.exit(main())\n",
    "import sys\nNAME = __name__\n\ndef main():\n    print(NAME)\n\n\nif __name__ == '__main__':\n    sys.exit(main())\n",
], ids=["no-guard", "top-level-prints", "name-read-outside-the-guard"])
def test_a_script_the_runner_cannot_split_runs_the_process_path_every_event(tmp_path, body):
    path = _script(tmp_path, "rr-unsplit.py", body)
    runner = ResidentRunner(hooks_dir=tmp_path)
    expected = run_script(path, b"")
    for _ in range(2):
        run = runner.run(path, b"")
        assert (run.rc, _nl(run.stdout)) == (expected.rc, _nl(expected.stdout)), run.stderr


def test_a_future_annotations_dataclass_in_a_hook_module_runs(tmp_path):
    """The module is in sys.modules under its name before its top level runs, as an import does."""
    path = _script(tmp_path, "rr-dataclass.py", (
        "from __future__ import annotations\n\nimport dataclasses\nimport sys\nfrom typing import ClassVar\n\n\n"
        "@dataclasses.dataclass(frozen=True)\nclass Row:\n    LIMIT: ClassVar[int] = 3\n    x: int\n\n\n"
        "def main():\n    print(Row(1), Row.LIMIT, Row.__module__, sys.modules[Row.__module__].Row is Row)\n"
        "    return 0\n\n\n"
        "if __name__ == '__main__':\n    sys.exit(main())\n"))
    run = ResidentRunner(hooks_dir=tmp_path).run(path, b"")
    assert (run.rc, _nl(run.stdout)) == (0, "Row(x=1) 3 _bitranox_hook_rr-dataclass True\n"), run.stderr


def test_the_hook_sibling_ledger_and_the_helper_sibling_ledger_are_both_importable():
    runner = ResidentRunner(hooks_dir=HOOKS_DIR)
    runner.preload([HOOKS_DIR / "sibling-ledger.py"])
    import sibling_ledger  # noqa: PLC0415 - imported after the preload on purpose: the preload must not shadow it

    assert Path(sibling_ledger.__file__).name == "sibling_ledger.py"
    assert hasattr(sibling_ledger, "ledger_path")
    hook = sys.modules["_bitranox_hook_sibling-ledger"]
    assert Path(hook.__file__).name == "sibling-ledger.py"
    assert hook.sibling_ledger is sibling_ledger


# --- reload on a fingerprint change -------------------------------------------------------------


def test_a_broken_helper_fails_only_its_importers_each_named_and_they_recover_after_the_fix(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    helper = _script(tmp_path, "rr_helper_mod.py", "VALUE = 1\n")
    guard = "\n\nif __name__ == '__main__':\n    try:\n        sys.exit(main())\n    except Exception:\n        sys.exit(0)\n"
    importers = [_script(tmp_path, f"rr-user-{n}.py", (
        "import sys\nimport rr_helper_mod\n\ndef main():\n    print('value', rr_helper_mod.VALUE)\n" + guard))
        for n in (1, 2)]
    other = _script(tmp_path, "rr-other.py", "import sys\n\ndef main():\n    print('other')\n" + guard)
    runner = ResidentRunner(hooks_dir=tmp_path)
    runner.refresh()
    assert [_nl(runner.run(p, b"").stdout) for p in (*importers, other)] == ["value 1\n", "value 1\n", "other\n"]

    helper.write_text("VALUE = (\n", encoding="utf-8")
    _bump(helper)
    assert runner.refresh().changed
    for _ in range(2):  # replayed: the stored failure answers again until the next change
        runs = [runner.run(p, b"") for p in (*importers, other)]
        assert [r.rc for r in runs] == [1, 1, 0]
        assert all("SyntaxError" in r.stderr and "rr_helper_mod" in r.stderr for r in runs[:2])
        assert _nl(runs[2].stdout) == "other\n"
    message = json.loads(merge_runs("PreToolUse", runs).stdout)["systemMessage"]
    assert "rr-user-1.py" in message and "rr-user-2.py" in message and "rr-other.py" not in message

    helper.write_text("VALUE = 2\n", encoding="utf-8")
    _bump(helper, 2 * 10**9)
    assert runner.refresh().changed
    assert [_nl(runner.run(p, b"").stdout) for p in importers] == ["value 2\n", "value 2\n"]


def test_an_unchanged_hooks_dir_reports_no_change(tmp_path):
    _script(tmp_path, "rr-x.py", "print(1)\n")
    runner = ResidentRunner(hooks_dir=tmp_path)
    runner.refresh()
    assert runner.refresh() == D.RefreshResult(changed=False, restart=False, error=None)


def test_an_unreadable_hooks_dir_keeps_the_loaded_scripts_and_says_so(tmp_path):
    hooks = tmp_path / "h"
    hooks.mkdir()
    path = _script(hooks, "rr-kept.py", "import sys\n\ndef main():\n    print('kept')\n\n\n"
                   "if __name__ == '__main__':\n    sys.exit(main())\n")
    runner = ResidentRunner(hooks_dir=hooks)
    runner.refresh()
    assert _nl(runner.run(path, b"").stdout) == "kept\n"
    hooks.rename(tmp_path / "gone")
    result = runner.refresh()
    assert result.error and not result.changed
    assert _nl(runner.run(path, b"").stdout) == "kept\n"


def test_editing_a_real_helper_in_a_copy_of_the_hooks_dir_changes_the_next_answer(tmp_path):
    hooks = _hooks_copy(tmp_path)
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    event = _payload("Bash", {"command": "ls -la", "description": "list"}, home, cwd, "toolu_edit")
    edit = ("\n\ndef parse_pre_tool_use(*args, **kwargs):\n"
            "    sys.stderr.write('edited helper refuses')\n    raise SystemExit(2)\n")
    plan = [{"op": "preload"}, {"op": "event", "payload": event},
            {"op": "append", "file": "hook_event.py", "text": "\nimport sys" + edit},
            {"op": "event", "payload": event}]
    before, after = (r for r in _drive(hooks, plan, _env(home, cwd), cwd, tmp_path) if r is not None)
    assert "edited helper refuses" not in before["stdout"]
    assert not before["changed"] and after["changed"]
    specific = json.loads(after["stdout"])["hookSpecificOutput"]
    assert specific["permissionDecision"] == "deny"
    assert "[bitranox: block-unbounded-find.py] edited helper refuses" in specific["permissionDecisionReason"]


def test_a_change_to_the_dispatcher_keeps_main_and_the_dispatcher_and_asks_for_a_restart(tmp_path):
    hooks = _hooks_copy(tmp_path)
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    event = _payload("Bash", {"command": "ls -la", "description": "list"}, home, cwd, "toolu_main")
    plan = [{"op": "preload"}, {"op": "event", "payload": event}, {"op": "touch", "file": "hook_dispatch.py"},
            {"op": "touch", "file": "_resident_driver.py"}, {"op": "event", "payload": event}, {"op": "main"}]
    results = _drive(hooks, plan, _env(home, cwd), cwd, tmp_path, driver_dir=hooks)
    first, second, kept = results[1], results[4], results[5]
    assert not first["restart"]
    assert second["changed"] and second["restart"]
    assert kept == {"main_kept": True, "dispatcher_kept": True}
    assert second["stdout"] == first["stdout"]


def test_modules_a_process_loaded_before_the_runner_are_kept_and_their_change_asks_for_a_restart(
        tmp_path, monkeypatch):
    """What hook_server passes as `keep`: its own hooks-dir modules, computed from sys.modules
    before any script loads. A module loaded after that is evicted as usual."""
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for name in ("own_helper_m3", "later_helper_m3"):
        (hooks / f"{name}.py").write_text("VALUE = 1\n", encoding="utf-8", newline="\n")
    monkeypatch.syspath_prepend(str(hooks))
    monkeypatch.delitem(sys.modules, "own_helper_m3", raising=False)
    monkeypatch.delitem(sys.modules, "later_helper_m3", raising=False)
    own = importlib.import_module("own_helper_m3")
    keep = D.RESIDENT_KEEP | D.modules_loaded_from(hooks)
    assert keep - D.RESIDENT_KEEP == {"own_helper_m3"}
    runner = ResidentRunner(hooks_dir=hooks, keep=keep)
    importlib.import_module("later_helper_m3")
    target = hooks / "own_helper_m3.py"
    stat = target.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))
    result = runner.refresh()
    assert result.changed and result.restart
    assert sys.modules.get("own_helper_m3") is own
    assert "later_helper_m3" not in sys.modules


@pytest.mark.skipif(sys.platform == "win32", reason="peak RSS is read through resource.getrusage, which Windows lacks")
def test_peak_memory_levels_off_over_50_reloads(tmp_path):
    hooks = _hooks_copy(tmp_path)
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    event = _payload("Bash", {"command": "ls -la", "description": "list"}, home, cwd, "toolu_rss")
    plan = [{"op": "preload"}]
    for n in range(1, 51):
        plan += [{"op": "touch", "file": "shell_text.py", "by_ns": 10**6}, {"op": "event", "payload": event}]
        if n in (25, 50):
            plan.append({"op": "rss"})
    results = _drive(hooks, plan, _env(home, cwd), cwd, tmp_path)
    events = [r for r in results if isinstance(r, dict)]
    assert len(events) == 50 and all(r["changed"] for r in events)
    at_25, at_50 = (r for r in results if isinstance(r, int))
    assert at_50 <= at_25 * 1.10, (at_25, at_50)


def test_sys_path_is_unchanged_after_50_reloads(tmp_path):
    """A script that puts the hooks dir on sys.path at its top level does so once per load; the
    runner hands every script the sys.path it found, so a long-lived process does not grow it."""
    hooks = _hooks_copy(tmp_path)
    cwd = tmp_path / "project"
    cwd.mkdir()
    home = tmp_path / "home"
    event = _payload("Bash", {"command": "ls -la", "description": "list"}, home, cwd, "toolu_path")
    plan = [{"op": "preload"}, {"op": "event", "payload": event}, {"op": "syspath"}]
    for _ in range(50):
        plan += [{"op": "touch", "file": "shell_text.py", "by_ns": 10**6}, {"op": "event", "payload": event}]
    plan.append({"op": "syspath"})
    results = _drive(hooks, plan, _env(home, cwd), cwd, tmp_path)
    events = [r for r in results if isinstance(r, dict)]
    assert len(events) == 51 and all(r["changed"] for r in events[1:])
    before, after = (r for r in results if isinstance(r, list))
    assert after == before


# --- serial execution and the dispatch entry ----------------------------------------------------


def test_two_threads_never_run_scripts_at_the_same_time(tmp_path):
    log = tmp_path / "log.txt"
    path = _script(tmp_path, "rr-slow.py", (
        "import sys, time\n\ndef main():\n    log = sys.stdin.read()\n"
        "    with open(log, 'a', encoding='utf-8') as fh:\n        fh.write('in ')\n"
        "    time.sleep(0.2)\n    with open(log, 'a', encoding='utf-8') as fh:\n        fh.write('out ')\n\n\n"
        "if __name__ == '__main__':\n    sys.exit(main())\n"))
    runner = ResidentRunner(hooks_dir=tmp_path)
    runner.run(path, str(log).encode())
    log.unlink()
    threads = [threading.Thread(target=runner.run, args=(path, str(log).encode())) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert log.read_text(encoding="utf-8") == "in out in out "


def test_dispatch_event_is_public_and_main_answers_through_it():
    assert "dispatch_event" in D.__all__
    assert "ResidentRunner" in D.__all__
    assert "dispatch_event" in D.main.__code__.co_names


def test_dispatch_event_without_argv_runs_the_events_list_from_dispatch_json(tmp_path):
    cwd = tmp_path / "project"
    cwd.mkdir()
    payload = _payload("Bash", {"command": "ssh host 'pgrep -f myproc'"}, tmp_path, cwd, "toolu_d")
    answer = D.dispatch_event(payload.encode("utf-8"), runner=lambda script, _payload: D.HookRun(
        script.name, 2 if script.name == "block-pgrep-self-match.py" else 0, "", "seen\n"))
    assert answer.stdout, "no script ran"
    specific = json.loads(answer.stdout)["hookSpecificOutput"]
    assert specific["permissionDecision"] == "deny"
    assert specific["permissionDecisionReason"] == "[bitranox: block-pgrep-self-match.py] seen"
    assert answer.stderr.count("seen") == len(_listed("Bash")) - 1
