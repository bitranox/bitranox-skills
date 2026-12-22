"""Tests for toolbox-nudge.py (PreToolUse nudge on Bash, PowerShell, Edit, Write, MultiEdit and NotebookEdit toward a local toolbox tool). ASCII only."""
import ast
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

import shell_text
import toolbox_nudge as N
from hook_registrations import registrations


# ---- the pure matcher ---------------------------------------------------------------------------
def test_match_conflict_scan():
    assert N.match_tool("grep -rn '^<<<<<<<' .")[0] == "conflict_scan"


def test_match_jsonl_parse():
    assert N.match_tool('python3 -c "import json;[json.loads(l) for l in open(\'x.jsonl\')]"')[0] == "jsonl_grep"


def test_match_ssh_fleet():
    assert N.match_tool("ssh -o StrictHostKeyChecking=no -i k host uptime")[0] == "fleet_ssh"


@pytest.mark.parametrize("tool_name", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
def test_an_ssh_one_liner_inside_authored_text_is_not_a_fleet_ssh_chore(tool_name):
    """A pytest file whose string literals hold `ssh -o BatchMode=yes host python3 ...` commands is
    test DATA, not a one-liner being built (false positive observed 2026-10-19)."""
    text = 'CMD = "ssh -o BatchMode=yes -i ~/.ssh/k host python3 /tmp/x.py"\n'
    hit = N.match_tool(text, tool_name)
    assert hit is None or hit[0] != "fleet_ssh"


def test_the_same_one_liner_typed_as_a_command_still_nudges():
    assert N.match_tool("ssh -o BatchMode=yes -i ~/.ssh/k host uptime", "Bash")[0] == "fleet_ssh"


def test_match_ci_triage():
    assert N.match_tool("cargo build 2>&1 | grep error")[0] == "ci_triage"


def test_match_git_state():
    assert N.match_tool("git rev-parse --abbrev-ref HEAD")[0] == "git_state"


# A sweep over REPOS is recognised by the loop variable being the `git -C` target, not by the
# subcommand: before, only a sweep that ran `status` was seen, so the same sweep asking for the
# branch, the ahead/behind count or the last commit went un-nudged.
@pytest.mark.parametrize("command", [
    'for r in ~/a ~/b; do git -C "$r" status -s; done',
    'for r in ~/a ~/b; do git -C "$r" log --oneline @{u}..; done',
    'for r in ~/a ~/b; do echo "$r: $(git -C "$r" rev-parse --abbrev-ref HEAD)"; done',
    'for repo in a b; do git -C "${repo}" rev-list --count HEAD..@{u}; done',
    'for r in a b; do git -C "$ROOT/$r" branch --show-current; done',
    'for r in a b\ndo\n  git -C "$r" rev-list --left-right --count HEAD...@{u}\ndone',
    'while read -r d; do git -C "$d" status --porcelain; done < repos.txt',
    'for r in a b; do git -C $r symbolic-ref --short HEAD; done',
    # the target is derived from the loop variable first - the commonest real spelling
    'for r in a b; do d=/srv/$r; git -C $d status --porcelain; done',
    'for a in x y; do w=agent-$a; n=$(git -C $w rev-list --count base..HEAD); echo $n; done',
])
def test_git_state_fires_on_a_loop_over_repos_whatever_it_asks(command):
    assert N.match_tool(command, "Bash")[0] == "git_state"


@pytest.mark.parametrize("command", [
    # the loop runs over COMMITS or FILES inside one repo: not the chore
    'for c in $(git rev-list HEAD~5..HEAD); do git -C /repo show --stat "$c"; done',
    'for f in *.py; do git -C . log -1 --format=%h -- "$f"; done',
    'for f in a b; do git -C /repo status --short -- "$f"; done',
    # a loop variable that merely shares a prefix with the target's variable
    'for r in a b; do git -C "$root" log -1; done',
    # a sweep over repos asking something git_state does not report: history, remotes
    'for R in a b; do git -C $R log --all -p | grep -c token; done',
    'for d in a b; do git -C "$d" remote -v; done',
    # "which repo is this" is not branch/sync/dirty
    'for d in a b; do git -C "$d/memory" rev-parse --show-toplevel || echo NO; done',
    'for d in a b; do git -C "$P/$d" rev-parse --absolute-git-dir; done',
    # an ellipsis is not a revision range
    'for r in a b; do git -C "$r" log -1 --format="%h ..."; done',
])
def test_git_state_silent_on_a_loop_inside_one_repo(command):
    matched = N.match_tool(command, "Bash")
    assert matched is None or matched[0] != "git_state"


def test_a_loop_pushing_every_repo_still_gets_pushcheck():
    # git_state's rules run before the shell-only ones, so a sweep rule keyed on the loop variable
    # alone would take a push loop away from pushcheck - and "is this repo public" is the question
    # a multi-repo push has to answer first.
    assert N.match_tool('for r in a b; do git -C "$r" push; done', "Bash")[0] == "pushcheck"
    # the same holds when the push loop ALSO reads state - replayed, 4 recorded push loops did
    both = 'for r in a b; do git -C "$r" push -q origin HEAD; git -C "$r" rev-list --count @{u}..HEAD; done'
    assert N.match_tool(both, "Bash")[0] == "pushcheck"


def test_a_repo_sweep_outranks_an_incidental_grep_count():
    # replayed: three real sweeps carried a `grep -c` for some other count, and claim_check's
    # answer is not what a dirty/ahead table across repos needs
    command = ('for r in . a b; do printf "%s dirty=%s\\n" "$r" "$(git -C "$r" status --porcelain | wc -l)"; '
               'done; grep -c "^- \\[ \\]" OPEN-WORK.md')
    assert N.match_tool(command, "Bash")[0] == "git_state"


def test_a_loop_polling_ci_per_repo_still_gets_ci_wait():
    command = ('while read -r repo sha; do slug=$(git -C "$repo" rev-parse --show-toplevel); '
               'gh run list -R "$slug" --commit "$sha"; done < pushed.txt')
    assert N.match_tool(command, "Bash")[0] == "ci_wait"


def test_match_procsig_pkill():
    assert N.match_tool("pkill -f 'vm-79099-disk-0'")[0] == "procsig"


def test_match_procsig_pgrep():
    assert N.match_tool("pgrep -af openvmm -f")[0] == "procsig"


def test_match_guestip_ip_neigh():
    assert N.match_tool("ip neigh show dev vmbr0 | grep bc:24")[0] == "guestip"


def test_match_guestip_getent_ovm():
    assert N.match_tool("getent hosts OVM-64000")[0] == "guestip"


def test_match_ovmlog():
    assert N.match_tool("tail -100 /var/log/openvmm/79099.log")[0] == "ovmlog"


def test_no_match_on_plain_commands():
    assert N.match_tool("ls -la /tmp") is None
    assert N.match_tool("echo hello && cat file.py") is None


# ---- the pure text extractor (which field each tool hides the chore in) --------------------------
def test_extract_text_bash_is_the_command():
    assert N.extract_text("Bash", {"command": "ls -la"}) == "ls -la"


def test_extract_text_write_is_the_content():
    assert N.extract_text("Write", {"file_path": "/tmp/x.py", "content": "print(1)"}) == "print(1)"


def test_extract_text_edit_is_the_new_string():
    assert N.extract_text("Edit", {"old_string": "a", "new_string": "print(1)"}) == "print(1)"


def test_extract_text_multiedit_joins_new_strings():
    txt = N.extract_text("MultiEdit", {"edits": [{"new_string": "alpha"}, {"new_string": "beta"}]})
    assert "alpha" in txt and "beta" in txt


def test_extract_text_unscanned_tool_is_none():
    assert N.extract_text("Read", {"file_path": "x"}) is None


# ---- the main() hook behavior -------------------------------------------------------------------
@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    return h


def _feed(monkeypatch, ev):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(ev)))


def _ev(cmd, session="s1"):
    return {"tool_name": "Bash", "session_id": session, "tool_input": {"command": cmd}}


def _no_shipped_tree(root):
    """A shipped-scripts dir that does not exist, inside a skills tree this test owns.

    The resolver also searches SIBLING skills, at `_shipped_dir().parent.parent`. A fake placed
    directly in `tmp_path` puts that search at pytest's shared temp root, where every other test's
    tmp_path sits - so a test that writes `<its tmp>/scripts/procsig.py` makes the tool "exist",
    and this test's verdict depends on which tests ran before it."""
    return root / "no-plugin" / "skills" / "compuse-toolbox" / "scripts"


def _with_tool(home, name="git_state"):
    tools = home / ".claude" / "skills" / "toolbox" / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    (tools / (name + ".py")).write_text("x", encoding="utf-8")


def test_main_nudges_when_tool_present(home, monkeypatch, capsys):
    _with_tool(home)
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD"))
    assert N.main() == 0
    out = capsys.readouterr().out
    assert "git_state" in out and "additionalContext" in out


def test_main_falls_back_to_the_shipped_copy_when_the_local_one_is_absent(home, monkeypatch, capsys):
    """An empty local toolbox is no longer silence: git_state ships with the plugin.

    This test used to assert silence, which encoded the old local-only contract. Retiring a local
    tool after contributing it upstream is now the norm, so silence there would lose the guard for
    exactly the tools broadly useful enough to ship.
    """
    (home / ".claude" / "skills" / "toolbox" / "tools").mkdir(parents=True)   # empty, no git_state.py
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s2"))
    N.main()
    out = capsys.readouterr().out.strip()
    assert "compuse-toolbox" in out and "git_state" in out


def test_main_silent_when_the_tool_exists_neither_locally_nor_shipped(home, monkeypatch, capsys):
    (home / ".claude" / "skills" / "toolbox" / "tools").mkdir(parents=True)
    monkeypatch.setattr(N, "_shipped_dir", lambda: _no_shipped_tree(home))
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s2b"))
    N.main()
    assert capsys.readouterr().out.strip() == ""


def test_main_silent_on_plain_command(home, monkeypatch, capsys):
    _with_tool(home)
    _feed(monkeypatch, _ev("ls -la", "s3"))
    N.main()
    assert capsys.readouterr().out.strip() == ""


def test_main_dedup_second_time_is_silent(home, monkeypatch, capsys):
    _with_tool(home)
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s4"))
    N.main()
    assert "git_state" in capsys.readouterr().out
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s4"))
    N.main()
    assert capsys.readouterr().out.strip() == ""


def test_a_repeat_match_resolves_and_parses_no_tool(home, monkeypatch, capsys):
    """A tool already nudged this session is answered by the dedup alone: finding the tool and
    parsing its source for the launch line is work whose only use is the message never sent."""
    _with_tool(home)
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s4r"))
    N.main()
    assert "git_state" in capsys.readouterr().out
    watched = {N._tool_invocation.__code__, N.launch_command.__code__}
    calls = []

    def observe(frame, event, _arg):
        if event == "call" and frame.f_code in watched:
            calls.append(frame.f_code.co_name)

    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s4r"))
    sys.setprofile(observe)
    try:
        N.main()
    finally:
        sys.setprofile(None)
    assert capsys.readouterr().out.strip() == ""
    assert calls == []


def test_a_match_with_no_tool_anywhere_does_not_spend_the_nudge(home, monkeypatch, capsys):
    """No tool to point at says nothing and records nothing: once the tool exists, the first
    matching call still nudges."""
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s4n"))
    # the plugin's install location is the one seam the module offers for "not shipped"
    monkeypatch.setattr(N, "_shipped_dir", lambda: _no_shipped_tree(home))
    N.main()
    assert capsys.readouterr().out.strip() == ""
    _with_tool(home)
    _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "s4n"))
    N.main()
    assert "git_state" in capsys.readouterr().out


def _monitor(cmd, session):
    return {"tool_name": "Monitor", "session_id": session, "tool_input": {"command": cmd}}


def test_main_nudges_a_monitor_that_follows_a_log_through_grep(home, monkeypatch, capsys):
    """A Monitor stream is where a marker follow is written: 45 of 399 recorded Monitor calls."""
    _feed(monkeypatch, _monitor("tail -n 0 -F run.log | grep --line-buffered -i FAIL", "m1"))
    assert N.main() == 0
    assert "markerwatch" in capsys.readouterr().out


def test_main_leaves_an_ordinary_monitor_wait_loop_alone(home, monkeypatch, capsys):
    """A Monitor IS the wait mechanism: the shell rules (backstop first) must not run on it."""
    _feed(monkeypatch, _monitor("until [ -s out.jsonl ]; do sleep 5; done; echo ready", "m2"))
    assert N.main() == 0
    assert capsys.readouterr().out.strip() == ""
    assert N.match_tool("until [ -s out.jsonl ]; do sleep 5; done", "Monitor") is None


def test_the_hooks_json_routes_monitor_to_the_nudge():
    routed = [r.tools for r in registrations() if r.event == "PreToolUse" and r.script == "toolbox-nudge.py"]
    assert any("Monitor" in tools for tools in routed), routed


def test_main_nudges_on_hand_rolled_write(home, monkeypatch, capsys):
    """The blind spot: a chore hand-rolled by WRITING a script file, not a Bash one-liner."""
    _with_tool(home, "jsonl_grep")
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "w1",
                        "tool_input": {"file_path": "/tmp/scratch.py",
                                       "content": 'import json\n[json.loads(l) for l in open("t.jsonl")]'}})
    assert N.main() == 0
    out = capsys.readouterr().out
    assert "jsonl_grep" in out and "additionalContext" in out


def test_main_nudges_on_edit_new_string(home, monkeypatch, capsys):
    # A rule that applies to authored text too; fleet_ssh is shell-only.
    _with_tool(home, "git_state")
    _feed(monkeypatch, {"tool_name": "Edit", "session_id": "e1",
                        "tool_input": {"file_path": "/tmp/f.sh", "old_string": "x",
                                       "new_string": "b=$(git rev-parse --abbrev-ref HEAD)"}})
    assert N.main() == 0
    assert "git_state" in capsys.readouterr().out


def test_main_silent_on_write_without_matching_content(home, monkeypatch, capsys):
    _with_tool(home)
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "w2",
                        "tool_input": {"file_path": "/tmp/x.py", "content": "print('hello world')"}})
    N.main()
    assert capsys.readouterr().out.strip() == ""


def test_main_ignores_unscanned_tool(home, monkeypatch, capsys):
    _with_tool(home)
    _feed(monkeypatch, {"tool_name": "Read", "session_id": "r1", "tool_input": {"file_path": "x"}})
    N.main()
    assert capsys.readouterr().out.strip() == ""


# ---- claim_check: a presence check whose NEGATIVE answer cannot be trusted ------------------------

def test_match_claim_check_on_grep_count():
    """`grep -c` decides "is it there?" - and returns file:count under -r, exits 1 on zero.

    Both shapes produced a confident false ABSENT in one session, twice.
    """
    assert N.match_tool('grep -c "LC_ALL=C" skill.md')[0] == "claim_check"
    assert N.match_tool('grep -ric "pattern" file.md')[0] == "claim_check"


def test_match_claim_check_on_file_listing():
    assert N.match_tool('grep -l "needle" *.md')[0] == "claim_check"
    assert N.match_tool('grep -rL "needle" src/')[0] == "claim_check"


def test_claim_check_does_not_hijack_an_ordinary_grep():
    """A plain search is not a presence CHECK; nudging on every grep would get the hook ignored."""
    for cmd in ('grep -rn "needle" src/', 'grep -i pattern file', "grep --color=auto x y"):
        matched = N.match_tool(cmd)
        assert matched is None or matched[0] != "claim_check", cmd


# ---- suite_busy: is a test suite already running in this checkout? ------------------------------

@pytest.mark.parametrize("cmd", [
    "pgrep -af pytest",
    "pgrep -x pytest >/dev/null && echo busy",
    'pgrep -f "[b]mk test"',
    "ps -eo args | grep -c '[r]epo/.venv/bin/python -m pytest'",
    "ps aux | grep -i pytest",
])
def test_match_suite_busy_on_a_hand_rolled_running_suite_check(cmd):
    """Every recorded firing of this shape was a check for a running pytest, bmk or make gate,
    and the `-f` and `-c` spellings must not be lost to procsig or claim_check listed after it."""
    assert N.match_tool(cmd, tool_name="Bash")[0] == "suite_busy"


@pytest.mark.parametrize("cmd, other", [
    ("pkill -f pytest", "procsig"),
    ("pgrep -f openvmm", "procsig"),
])
def test_suite_busy_leaves_killing_and_other_processes_to_procsig(cmd, other):
    assert N.match_tool(cmd, tool_name="Bash")[0] == other


def test_suite_busy_does_not_fire_on_running_a_suite():
    for cmd in ("python -m pytest -q", "make test", "bmk test", "grep -rn pytest docs/"):
        matched = N.match_tool(cmd, tool_name="Bash")
        assert matched is None or matched[0] != "suite_busy", cmd


# ---- redaction_scan: a diff grepped against a private name list ----------------------------------

@pytest.mark.parametrize("cmd", [
    "git diff origin/main..HEAD | grep -iFf tools/names-private.txt",
    "git diff HEAD > d.txt; grep -icFf pats.txt d.txt",
    "grep -c -F -f tools/redactions.txt out.log",
    "git log -p -3 | grep --fixed-strings --file=names.txt",
])
def test_match_redaction_scan_on_a_hand_rolled_list_grep(cmd):
    """The `-c` spellings must reach this rule, not claim_check listed after it."""
    assert N.match_tool(cmd, tool_name="Bash")[0] == "redaction_scan"


@pytest.mark.parametrize("cmd", [
    "grep -vxFf tpl_files.txt changed.txt; git diff --stat",
    "grep -xFf a.txt b.txt; git diff",
    "grep -Ff names.txt notes.md",
    "git diff | grep -i needle",
])
def test_redaction_scan_does_not_fire_on_a_set_difference_or_a_plain_grep(cmd):
    """`-v`/`-x` with -Ff is a set difference between file lists; with no diff and no list name
    beside it, `-Ff` is an ordinary fixed-string search."""
    matched = N.match_tool(cmd, tool_name="Bash")
    assert matched is None or matched[0] != "redaction_scan", cmd


def test_conflict_scan_still_wins_its_own_shape():
    """conflict_scan's rule is listed first and uses -rn, so the new rule must not shadow it."""
    assert N.match_tool("grep -rn '^<<<<<<<' .")[0] == "conflict_scan"


# --- a hand-rolled conflict RESOLVER: the three markers in one pattern, then a write --------------
# Markers are built with "<" * 7 so this file never carries a line-start marker of its own.
_LT, _EQ, _GT = "<" * 7, "=" * 7, ">" * 7
_RESOLVER = ("import re\n"
             "s = open(p).read()\n"
             "pat = re.compile(r'%s app\\n(.*?)%s\\n(.*?)%s template\\n', re.S)\n"
             "open(p, 'w').write(pat.sub(lambda m: m.group(2), s))\n" % (_LT, _EQ, _GT))


def test_a_resolver_authored_in_a_heredoc_is_routed_to_conflict_resolve():
    cmd = "cd /w && python3 - %s\n%sPY\n" % ("<<" + "'PY'", _RESOLVER)
    assert N.match_authored(shell_text.heredoc_bodies(cmd))[0] == "conflict_resolve"


def test_a_resolver_written_to_a_file_is_routed_to_conflict_resolve_not_conflict_scan():
    assert N.match_tool(_RESOLVER, tool_name="Write")[0] == "conflict_resolve"


def test_a_marker_grep_with_all_three_markers_stays_conflict_scan():
    # one line names all three markers, but nothing is written: that is a scan
    cmd = "grep -n '^%s \\|^%s$\\|^%s ' f.py" % (_LT, _EQ, _GT)
    assert N.match_tool(cmd, tool_name="Bash")[0] == "conflict_scan"


def test_a_resolver_that_already_uses_the_jig_is_not_nudged_toward_it():
    text = _RESOLVER + "# then: conflict_resolve.py f --list\n"
    hit = N.match_tool(text, tool_name="Write")
    assert hit is None or hit[0] != "conflict_resolve"


# --- a heredoc body is DATA, not a command ------------------------------------------------------

def test_a_tool_name_inside_a_heredoc_body_does_not_nudge():
    """Writing prose that MENTIONS a chore must not fire the nudge for it.

    A fact body containing the word pgrep, written with `cat > f <<'EOF' ... EOF`, fired the
    procsig nudge: the heredoc body is data being written, not a command being run. Same family
    as the git-footgun and shell-prefix guards, which already strip heredoc bodies."""
    command = (
        "cat > /tmp/body.md <<'EOF'\n"
        "Same root as the pgrep -f \"X\" self-match trap, where a keyword that also appears in\n"
        "your own command line makes the check match itself.\n"
        "EOF\n"
        "echo done\n"
    )
    assert N.match_tool(N.extract_text("Bash", {"command": command})) is None


def test_a_real_invocation_outside_the_heredoc_still_nudges():
    """The control: stripping data must not disarm the guard for an actual command."""
    command = (
        "cat > /tmp/body.md <<'EOF'\n"
        "just some prose\n"
        "EOF\n"
        "pgrep -f openvmm\n"
    )
    matched = N.match_tool(N.extract_text("Bash", {"command": command}))
    assert matched is not None and matched[0] == "procsig"


# ---- a tool that moved upstream must still be nudged, pointing at the shipped copy ---------------

def _event(cmd, session="s1"):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": session}


def _run(event, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    N.main()
    out = capsys.readouterr().out.strip()
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else None


def test_nudge_points_at_the_shipped_copy_when_there_is_no_local_one(tmp_path, monkeypatch, capsys):
    """Retiring a local tool after contributing it upstream must not silence its nudge.

    The tools most worth nudging about are exactly the ones broadly useful enough to ship, so
    keying the nudge on the LOCAL file alone turns a successful contribution into a lost guard.
    """
    monkeypatch.setenv("HOME", str(tmp_path))          # no local toolbox at all
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    msg = _run(_event("pkill -f myserver"), monkeypatch, capsys)
    assert msg is not None, "nudge went silent for a tool that ships with the plugin"
    assert "compuse-toolbox" in msg and "procsig" in msg


def test_a_local_tool_still_wins(tmp_path, monkeypatch, capsys):
    """Local-only tools (no shipped twin) keep working, and a local copy is preferred if present."""
    tools = tmp_path / ".claude" / "skills" / "toolbox" / "tools"
    tools.mkdir(parents=True)
    (tools / "procsig.py").write_text("# local\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    msg = _run(_event("pkill -f myserver", session="s2"), monkeypatch, capsys)
    assert msg is not None and "skills/toolbox/tools/procsig.py" in msg


def test_still_silent_for_a_tool_that_exists_nowhere(tmp_path, monkeypatch, capsys):
    """Must-not-break: a match for a tool neither local nor shipped stays silent."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(N, "_shipped_dir", lambda: _no_shipped_tree(tmp_path))
    assert _run(_event("pkill -f myserver", session="s3"), monkeypatch, capsys) is None


def test_a_single_quoted_commit_message_is_not_a_tool_invocation():
    """A commit message DESCRIBING a trap is not an instance of it. The message is single-quoted,
    so nothing in it runs, and nudging there blocks the writing of the very guidance. The blanking
    lives in extract_text, which is what main() feeds match_tool - match_tool itself takes raw
    text, so driving it directly would bypass the fix and assert nothing."""
    text = N.extract_text("Bash", {"command":
        "git commit -m 'docs: warn about the p" + "grep -f self-match trap'"})
    assert N.match_tool(text) is None


def test_a_flag_from_a_later_statement_is_not_greps():
    """`grep -rn "needle" src/ && ls -la` - the `-l` is ls's. The pattern stopped at a pipe or a
    semicolon but not at an &&, so it read across into the next command."""
    assert N.match_tool('grep -rn "needle" src/ && ls -la') is None


def test_a_real_grep_count_flag_is_still_nudged():
    """The direction where it must NOT apply."""
    assert N.match_tool('grep -c "needle" src/') is not None


# ---- rules for the tools that shipped without one ------------------------------------------------
# Every pattern below was priced over a frozen corpus of 79,052 authored calls from 493 sessions
# and adjudicated against the calls it fires on, never against its own match count. The bar is the
# shipped claim_check rule, which already speaks in 57.6% of sessions: what disqualifies a rule
# here is precision, not volume.

def test_match_pushcheck_on_a_real_push():
    """The moment to ask "does this repo publish something private" is the push itself."""
    assert N.match_tool("git push origin main", "Bash")[0] == "pushcheck"
    assert N.match_tool("cd /repo && make push", "Bash")[0] == "pushcheck"


def test_pushcheck_is_shell_only_so_authoring_a_script_is_not_a_push():
    """A Write body containing `git push` is a script being AUTHORED, not a push being run.

    Measured: this shape dominated the rule's firings before it was scoped, so the nudge would
    have spoken while writing a release doc and stayed useful only by accident."""
    body = "#!/usr/bin/env bash\nset -e\ngit push origin main\n"
    matched = N.match_tool(N.extract_text("Write", {"content": body}), "Write")
    assert matched is None or matched[0] != "pushcheck"


def test_match_ci_wait_on_a_run_poll():
    assert N.match_tool("gh run list --limit 1", "Bash")[0] == "ci_wait"
    assert N.match_tool("gh pr checks 12", "Bash")[0] == "ci_wait"


def test_match_gate_when_a_pipe_hides_the_exit_status():
    """`pytest ... | tail` reports the FILTER's status; that is the whole point of `gate`."""
    assert N.match_tool("pytest tests/ -q 2>&1 | tail -15", "Bash")[0] == "gate"
    assert N.match_tool("make test && ./deploy.sh", "Bash")[0] == "gate"


def test_a_gated_push_routes_to_pushcheck_not_gate():
    """`make test && git push` carries both shapes. The push is the irreversible half - what it
    publishes cannot be unpublished - so pushcheck is listed first and wins."""
    assert N.match_tool("make test && git push", "Bash")[0] == "pushcheck"


def test_match_backstop_on_a_hand_rolled_wait_loop():
    assert N.match_tool("sleep 300; cat /tmp/job.log", "Bash")[0] == "backstop"
    assert N.match_tool("nohup ./long-job.sh &", "Bash")[0] == "backstop"


def test_a_ci_poll_loop_routes_to_ci_wait_not_backstop():
    """Both shapes sit in `for ...; do sleep 30; gh run list; done`, and the tool answering the
    actual question - did CI finish on MY commit - is the better nudge, so ci_wait is listed
    first. Ordering is behaviour here, not tidiness: the rules are first-match-wins."""
    loop = "for i in $(seq 1 8); do sleep 30; gh run list --json headSha; done"
    assert N.match_tool(loop, "Bash")[0] == "ci_wait"


# ---- recall: shapes the rules above went silent on ------------------------------------------------
# Found by replaying a wider, independent oracle over 79,213 recorded Bash calls and reading every
# silent hit: about 30 real pushes and about 66 hand-rolled waits went un-nudged. Each case below is
# one of those recorded shapes, reduced.

def _bash(command):
    """The verdict production gives a Bash call: the same text extraction, then the rules."""
    matched = N.match_tool(N.extract_text("Bash", {"command": command}), "Bash")
    return matched[0] if matched else None


def test_pushcheck_sees_a_push_on_a_later_line():
    """A multi-line command puts the push on its own line. Without multi-line matching the `^`
    alternative only ever meant the first character of the whole command."""
    assert _bash("cd /repo\ngit push origin main") == "pushcheck"
    assert _bash('tail -3 "$SP/c.txt"\ngit push origin master > "$SP/p.txt" 2>&1') == "pushcheck"


def test_pushcheck_sees_a_push_behind_an_environment_prefix():
    assert _bash("LC_ALL=C git push") == "pushcheck"
    assert _bash("env -u VIRTUAL_ENV git push origin HEAD:master") == "pushcheck"
    assert _bash("cd /r && env -u GIT_DIR -u GIT_INDEX_FILE git push origin master") == "pushcheck"


def test_pushcheck_sees_a_push_behind_git_global_options():
    """`git -C <repo> push` is how a loop over several repos pushes each one."""
    assert _bash('git -C "$r" push origin main') == "pushcheck"
    assert _bash("git -C $r -c credential.helper='!gh auth git-credential' push origin main") \
        == "pushcheck"


@pytest.mark.parametrize("command", [
    'for r in a b; do if git -C "$r" push origin main; then echo ok; fi; done',
    "if git push; then echo pushed; fi",
    "if ! git push origin main; then echo failed; fi",
    "make test && if true; then git push; fi",
    "if false; then :; elif git push; then :; fi",
    "if false; then :; else git push; fi",
    "! git push origin main",
    "(cd /repo && git push)",
    "( git push origin main )",
    "{ git push; }",
    "while ! git push; do sleep 5; done",
    "until git push; do sleep 5; done",
])
def test_pushcheck_sees_a_push_after_a_shell_keyword(command):
    """A push under `if`, `then`, `elif`, `else`, `!`, `while`, `until`, a subshell or a group is
    still a statement. The anchor once took only a line start, a separator or `do`, so a loop
    that pushed each repo under `if` went un-nudged."""
    assert _bash(command) == "pushcheck"


def test_pushcheck_still_ignores_prose_that_names_a_push():
    """Mid-sentence text is not a statement: the anchors stay line start or a separator."""
    assert _bash("echo we never git push here") is None
    assert _bash("grep -n 'git push' CLAUDE.md") != "pushcheck"
    # A keyword spelling inside a longer word is not a keyword: `motif git push` is prose.
    assert _bash("echo motif git push") is None
    assert _bash("echo if git push fails, retry") is None


def test_backstop_sees_a_polling_loop_with_a_short_sleep():
    """The original rule knew only `sleep` of 10 or more; a poll sleeps 3-6 seconds a turn."""
    assert _bash("i=0; until [ -s out.jsonl ] || [ $i -ge 60 ]; do sleep 3; i=$((i+1)); done") \
        == "backstop"
    assert _bash("until [ -f done.flag ]\ndo\n  sleep 5\ndone") == "backstop"


@pytest.mark.parametrize("command", [
    "until grep -qE '^RC=' /tmp/s.log; do sleep 5; done; tail -4 /tmp/s.log",
    "until grep -q passed t.output\ndo\n  sleep 5\ndone",
    "while ! grep -q DONE run.log; do sleep 5; done",
    "while ! grep -qs DONE run.log; do sleep 5; done",
    "until grep -q -E 'END|STOPPED' d.log; do sleep 10; done",
    # The 2026-11-13 shape: an anchored marker on an append-only log, inside `timeout bash -c`.
    'timeout 21600 bash -c "until grep -q \'^RC=\' $R/whole.log 2>/dev/null; do sleep 60; done"',
    # No sleep in the body, so the backstop rule never saw it: nothing was nudged at all.
    'timeout 170 bash -c "until grep -q \'^RC=\' $f; do timeout 3 tail -f /dev/null; done"',
])
def test_a_grep_q_wait_loop_routes_to_markerwatch(command):
    """A loop polling a file with `grep -q` IS a marker wait, and anchoring the pattern does not
    make it safe: on an append-only log `^RC=` matched an earlier run's line and the wait returned
    in 10 s while the run went on. markerwatch's `--from end` is the answer, so it outranks the
    generic backstop pointer the loop's sleep would otherwise draw. Priced over the transcript
    corpus: 417 of 215,093 Bash calls change answer (410 from backstop, 7 from nothing)."""
    assert _bash(command) == "markerwatch"


@pytest.mark.parametrize("command", [
    "until curl -s localhost:8080/health | grep -q ok; do sleep 2; done",
    "grep -q DONE run.log && echo finished",
    "until ! grep -q LOCK state.txt; do sleep 5; done",
    "if grep -q '^RC=0' run.log; then echo ok; fi",
])
def test_a_grep_q_that_is_not_a_loop_over_a_file_is_not_markerwatch(command):
    """A readiness probe piped into grep, a one-shot check, and a wait for ABSENCE are not a
    marker wait on a log."""
    assert _bash(command) != "markerwatch"


def test_backstop_sees_process_absence_read_as_finished():
    """No process is not the same as success: a crash leaves the table just as empty."""
    assert _bash("ps -eo etimes,comm | grep -w pytest || echo FINISHED") == "backstop"
    assert _bash("ps -eo etime,args | grep '[b]ench' | head -1 || { echo FINISHED; tail -5 l; }") \
        == "backstop"


def test_backstop_ignores_a_sleep_after_a_loop_that_ended():
    """A `sleep 1` AFTER `done` is not inside the loop, so the loop is not a poll."""
    assert _bash("pgrep x | while read p; do kill $p; done; sleep 1; ls") is None
    assert _bash("while read -r f; do wc -l \"$f\"; done < list.txt") is None


def test_match_transcript_index_on_a_hand_walk_over_past_sessions():
    assert N.match_tool("grep -rn needle ~/.claude/projects/", "Bash")[0] == "transcript_index"


def test_match_anchor_edit_on_sed_in_place():
    assert N.match_tool("sed -i 's/a/b/' pyproject.toml", "Bash")[0] == "anchor_edit"


def test_match_srccount_on_find_piped_to_wc():
    assert N.match_tool("find src -name '*.py' | wc -l", "Bash")[0] == "srccount"


def test_match_newest_only_on_the_pick_the_latest_shape():
    """`ls | sort | tail -1` picks by NAME, so a longer name sharing the date prefix wins.

    A bare `ls dir/ | head` is a listing, not a latest-of question: measured, the unnarrowed
    rule fired 2,591 times and 0 of 8 sampled firings were about picking the latest."""
    assert N.match_tool("ls -d ~/.claude/plugins/cache/x/*/ | tail -1", "Bash")[0] == "newest"
    assert N.match_tool("ls backups/*.tgz | sort | tail -1", "Bash")[0] == "newest"
    for listing in ("ls tests/ | head -80", "ls -la | head -40"):
        matched = N.match_tool(listing, "Bash")
        assert matched is None or matched[0] != "newest", listing


def test_match_winlog_transfer_and_wtclean():
    assert N.match_tool("iconv -f UTF-16 -t UTF-8 cbs.log", "Bash")[0] == "winlog"
    assert N.match_tool("curl --limit-rate 8M -O http://h/f.iso", "Bash")[0] == "transfer"
    assert N.match_tool("git worktree remove ../wt-x", "Bash")[0] == "wtclean"


def test_plain_commands_still_nudge_about_nothing():
    """The rules added above must not turn ordinary work into a nudge."""
    for cmd in ("ls -la", "cd /repo && git status", "echo hello", "cat README.md",
                "python3 -m pytest -q", "git commit -F msg.txt"):
        assert N.match_tool(cmd, "Bash") is None, cmd


def test_a_tool_owned_by_a_sibling_skill_resolves_and_names_its_owner(home, monkeypatch, capsys):
    """compuse-toolbox's table documents tools that ship under a DIFFERENT skill.

    Resolving only against compuse-toolbox/scripts made those rules silent, which reads exactly
    like having no rule at all. The nudge must find the file and name the skill that owns it -
    pointing a reader at compuse-toolbox for a file that is not there is worse than silence.
    """
    (home / ".claude" / "skills" / "toolbox" / "tools").mkdir(parents=True)
    skills = home / "plugin" / "skills"
    (skills / "compuse-toolbox" / "scripts").mkdir(parents=True)
    (skills / "git-worktrees" / "scripts").mkdir(parents=True)
    (skills / "git-worktrees" / "scripts" / "wtclean.py").write_text("x", encoding="utf-8")
    monkeypatch.setattr(N, "_shipped_dir", lambda: skills / "compuse-toolbox" / "scripts")
    _feed(monkeypatch, _ev("git worktree remove ../wt-x", "s-sibling"))
    N.main()
    out = capsys.readouterr().out
    assert "wtclean" in out and "bitranox:git-worktrees" in out
    assert "compuse-toolbox" not in out


# ---- rules for LOCAL jigs -------------------------------------------------------------------------
# These ship here like `guestip` and `ovmlog` already do, even though the tools live only in a
# personal ~/.claude/skills/toolbox. The resolver falls back to silence for anyone without the
# file, and a rule kept only on the machine that has the tool is a rule nobody can review.

def test_match_statusrot_on_a_status_sweep_of_the_fact_store():
    """Hand-rolled twice in sessions where statusrot already existed and nothing named it."""
    assert N.match_tool(
        "grep -rn 'shipped' /media/srv-main-softdev/.claude-memory/facts/", "Bash")[0] == "statusrot"


def test_match_factedit_on_editing_a_fact_by_hand():
    assert N.match_tool(
        "vim /media/srv-main-softdev/.claude-memory/facts/no-em-dashes.md", "Bash")[0] == "factedit"


@pytest.mark.parametrize("command", [
    "tail -F gate.log | grep --line-buffered 'ALL GATES'",
    "tail -n 0 -f ci.log | grep -m1 PASSED",
])
def test_match_markerwatch_on_a_marker_wait(command):
    assert N.match_tool(command, "Bash")[0] == "markerwatch"


_REMOTE_LOG_POLL = (
    "while [ $SECONDS -lt $end ]; do out=$(ssh -o BatchMode=yes u@host 'cat /tmp/run.log'); "
    'case "$out" in *RC=*) break;; esac; sleep 30; done')


@pytest.mark.parametrize("command", [
    _REMOTE_LOG_POLL,
    'for i in $(seq 40); do ssh u@host "tail -1 /var/log/build.log" | grep -q ok && break; sleep 10; done',
])
def test_match_remote_wait_on_a_poll_of_a_remote_log(command):
    assert N.match_tool(command, "Bash")[0] == "remote_wait"


@pytest.mark.parametrize("command", [
    "until ssh -o BatchMode=yes u@host true; do sleep 5; done",
    "for h in a b; do ssh -o BatchMode=yes u@$h 'tail -1 /var/log/build.log'; done",
    "for h in a b; do ssh -o BatchMode=yes u@$h true; done; sleep 5; tail run.log",
])
def test_an_ssh_loop_that_is_not_a_log_wait_is_not_remote_wait(command):
    """Waiting for a host to answer, and reading a log once per host, are not waits on a log."""
    assert N.match_tool(command, "Bash")[0] != "remote_wait"


def test_remote_wait_is_not_claimed_in_authored_text():
    assert (N.match_tool(_REMOTE_LOG_POLL, "Write") or ("",))[0] != "remote_wait"


@pytest.mark.parametrize("tool", ["Bash", "Monitor"])
@pytest.mark.parametrize("command", [
    "while true; do n=$(gh pr view 12 -R O/R --json reviews --jq '.reviews|length'); sleep 60; done",
    "for i in $(seq 15); do gh api repos/O/R/pulls/12/comments --jq length; gh pr checks 12; sleep 30; done",
])
def test_match_prwatch_on_a_poll_for_reviews(command, tool):
    assert N.match_tool(command, tool)[0] == "prwatch"


@pytest.mark.parametrize("command", [
    "gh api repos/O/R/pulls/12/reviews --jq length",
    "for n in 12 13; do gh pr view $n --json comments; done",
])
def test_one_read_of_a_pull_request_is_not_prwatch(command):
    assert (N.match_tool(command, "Bash") or ("",))[0] != "prwatch"


@pytest.mark.parametrize("unit", [
    "while x; do sleep 1; ssh x ", "while x; do sleep 1; gh api ", "git log --since=1 ", "\n", "; do ",
])
def test_the_wait_rules_stay_fast_on_a_long_command(unit):
    """The hook runs before every call, so a pattern that backtracks hangs the session."""
    rules = [rx for rx, tool, _ in N._RULES + N._SHELL_ONLY_RULES
             if tool in ("remote_wait", "prwatch", "backlogcheck")]
    assert len(rules) == 3
    started = time.process_time()
    for rx in rules:
        rx.search(unit * 3000)
    assert time.process_time() - started < 5


def test_match_backlogcheck_on_a_dated_pickaxe():
    assert N.match_tool("git -C repo log --oneline --since='2026-01-01 00:00' -S 'x'", "Bash")[0] == "backlogcheck"
    assert N.match_tool("git log --oneline --since=2026-01-01 | head", "Bash") is None
    assert N.match_tool("git log --oneline -S 'x' -- src", "Bash") is None


def test_a_plain_poll_loop_without_a_marker_grep_stays_backstop():
    assert N.match_tool("until [ -f done.flag ]; do sleep 5; done", "Bash")[0] == "backstop"


@pytest.mark.parametrize("command", [
    "scp -i k /tmp/src.tgz 'tester@winbox:C:\\work\\src.tgz' && ssh winbox 'uv run pytest'",
    "scp -o BatchMode=yes src.tar winbox:C:/work/src.tar\nssh winbox \"cd C:/work && pytest\"",
    "ssh -i k -o BatchMode=yes tester@winbox 'cd /d C:\\work && uv run pytest -q'",
])
def test_match_winpytest_on_a_hand_rolled_windows_test_run(command):
    assert N.match_tool(command, "Bash")[0] == "winpytest"


_HAND_ROLLED_HOOK_BENCH = '''"""Wall time of one PreToolUse(Bash) event, old plugin root against new."""
import os, subprocess, time
env = dict(os.environ, HOME="/tmp/bench/home", CLAUDE_PLUGIN_ROOT=root)
t = time.perf_counter()
subprocess.run(["bash", "-c", command], input=payload, env=env, text=True)
print(time.perf_counter() - t)
'''


def test_match_hookbench_on_a_hand_rolled_hook_bench_script():
    assert N.match_tool(_HAND_ROLLED_HOOK_BENCH, "Write")[0] == "hookbench"


def test_setting_claude_plugin_root_without_a_clock_is_not_a_hook_bench():
    probe = 'env = dict(os.environ, CLAUDE_PLUGIN_ROOT=root)\nsubprocess.run(["python3", h], env=env)\n'
    assert (N.match_tool(probe, "Write") or (None,))[0] != "hookbench"


def test_an_scp_of_a_script_to_a_windows_host_without_pytest_stays_fleet_ssh():
    command = "scp -o BatchMode=yes probe.ps1 'u@winbox:C:\\Temp\\probe.ps1' && ssh -o BatchMode=yes u@winbox x"
    assert N.match_tool(command, "Bash")[0] == "fleet_ssh"


def test_an_scp_to_a_posix_host_stays_fleet_ssh():
    assert N.match_tool("scp -o BatchMode=yes f.tar host:/srv/f.tar && ssh -o BatchMode=yes host ls",
                        "Bash")[0] == "fleet_ssh"


def test_match_mdwrap_on_reflowing_a_paragraph():
    assert N.match_tool("fold -s -w 100 TODO.md", "Bash")[0] == "mdwrap"


_HAND_ROLLED_REWRAP = '''"""Rewrap the Markdown paragraph starting at each given line to WIDTH columns."""
WIDTH = 100
TOKEN = re.compile(r"[^\\s`]*`[^`]*`[^\\s`]*|\\S+")


def wrap(words):
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if current and len(candidate) > WIDTH:
            lines.append(current)
            current = word
        else:
            current = candidate
    return lines
'''


def test_match_mdwrap_on_a_hand_rolled_width_rewrap_script():
    """No textwrap and no fold: a rejoin-to-WIDTH loop written from scratch is the same chore."""
    assert N.match_authored(_HAND_ROLLED_REWRAP)[0] == "mdwrap"
    assert N.match_tool(_HAND_ROLLED_REWRAP, "Write")[0] == "mdwrap"


def test_prose_saying_a_paragraph_was_rewrapped_is_not_mdwrap():
    msg = "de/PAGES.md's paragraphs are rewrapped to the file's 100 columns, words unchanged."
    assert (N.match_authored(msg) or ("",))[0] != "mdwrap"


def test_a_table_cell_edit_quoting_rewrapped_prose_is_not_mdwrap():
    """Replay find: a cell edit checks the new text against the cell's own width."""
    code = ("width = len(cells[k])\nnb = body.replace(old, new)\nif len(nb) > width:\n"
            "    sys.exit('no slack')\nNEW = '- **Long lines are re-wrapped.** ...'\n")
    assert (N.match_authored(code) or ("",))[0] != "mdwrap"


def test_a_width_check_without_any_wrapping_is_not_mdwrap():
    code = "for line in text.splitlines():\n    if len(line) > WIDTH:\n        print(line)\n"
    assert (N.match_authored(code) or ("",))[0] != "mdwrap"


def test_an_identifier_rename_routes_to_renamescope_not_anchor_edit():
    """Both rules match `sed -i`, and the more specific one has to be listed first or it is dead:
    measured, all 23 firings of the rename shape were already claimed by anchor_edit."""
    assert N.match_tool("sed -i 's/old_name/new_name/g' src/mod.py", "Bash")[0] == "renamescope"
    assert N.match_tool("sed -i '3d' notes.md", "Bash")[0] == "anchor_edit"


def test_a_tool_kept_at_a_skill_root_resolves_and_names_that_skill(home, monkeypatch, capsys):
    """The catalogue uses BOTH layouts: compuse-toolbox keeps tools in scripts/, meta-dream-tree
    keeps them beside its SKILL.md. Globbing only the first made a root-level tool resolve
    nowhere, and the owner must come from the component under skills/ - `parent.parent` names
    the skill only in the scripts/ layout and yields `skills` itself for the other.
    """
    (home / ".claude" / "skills" / "toolbox" / "tools").mkdir(parents=True)
    skills = home / "plugin" / "skills"
    (skills / "compuse-toolbox" / "scripts").mkdir(parents=True)
    (skills / "meta-dream-tree").mkdir(parents=True)
    (skills / "meta-dream-tree" / "statusrot.py").write_text("x", encoding="utf-8")
    monkeypatch.setattr(N, "_shipped_dir", lambda: skills / "compuse-toolbox" / "scripts")
    _feed(monkeypatch, _ev("grep -rn shipped /srv/.claude-memory/facts/", "s-root"))
    N.main()
    out = capsys.readouterr().out
    assert "statusrot" in out and "bitranox:meta-dream-tree" in out

# ---- a chore authored INSIDE a heredoc body ----------------------------------------------------
# Measured 2026-09-23 with jig_probe over 60 recorded calls: the commonest real spelling of
# anchor_edit's chore is a Python heredoc doing an exact-text replace, and no rule could ever see
# it - extract_text blanks the whole body, so what survived was a trailing `pytest ... 2>&1 |
# tail` and `gate` matched that instead. A body is not only data; it is also a program being
# AUTHORED, which is the reading the hook already gives Write and Edit content. So the body gets
# the authored-text rules, and the command keeps getting the command rules.

_OPEN = "<<" + "'PY'"
_REPLACE_IN_A_HEREDOC = (
    "python3 - %s\n"
    "from pathlib import Path\n"
    "p = Path('src/app.py')\n"
    "s = p.read_text(encoding='utf-8')\n"
    "old = '''    self.findings = diagnose(self.inventory)'''\n"
    "p.write_text(s.replace(old, '    pass'), encoding='utf-8')\n"
    "PY\n" % _OPEN
)


def test_a_replace_authored_in_a_heredoc_is_routed_to_anchor_edit():
    body = shell_text.heredoc_bodies(_REPLACE_IN_A_HEREDOC)
    assert "write_text" in body                      # the body really reached the matcher
    assert N.match_authored(body)[0] == "anchor_edit"


def test_the_command_rules_see_nothing_of_the_chore_in_that_command():
    # the premise of the whole change: the visible text carries no sign of it
    text = N.extract_text("Bash", {"command": _REPLACE_IN_A_HEREDOC})
    assert N.match_tool(text, tool_name="Bash") is None


def test_prose_that_merely_names_the_chore_is_still_not_a_firing():
    # why bodies were blanked in the first place - documenting a footgun must not trip the guard
    doc = ("cat > notes.md %s\n"
           "Never hand-roll it: read_text then write_text with a replace is the trap\n"
           "EOF\n" % ("<<" + "'EOF'"))
    assert N.match_authored(shell_text.heredoc_bodies(doc)) is None


def test_the_authored_pass_does_not_use_the_shell_only_rules():
    # a shell-only rule must not fire on authored text, which is what the split is for
    assert N.match_authored("git push origin master") is None


# ---- a COMPUTED-SPAN edit: two found anchors and a slice spliced back ----------------------------
# The other spelling of anchor_edit's chore. `s[:a] + new + s[b:]` after two `.index()`/`.find()`
# calls carries no `.replace(`, so the exact-text rule above never saw it - and it is the more
# dangerous one: a wrong end anchor or a `.find` returning -1 deletes a region silently and the
# file still parses. Priced over the transcript corpus: its reason is given on 262 of 106,293 Bash
# calls, 122 of them calls the hook said nothing about before, and on 22 of 6,668 Write bodies.

_SPAN_IN_A_HEREDOC = (
    "python3 - %s\n"
    "from pathlib import Path\n"
    "p = Path('src/layout.py')\n"
    "s = p.read_text(encoding='utf-8')\n"
    "a = s.index('def natural_widths(')\n"
    "b = s.index('def render(')\n"
    "p.write_text(s[:a] + NEW + s[b:], encoding='utf-8')\n"
    "PY\n" % _OPEN
)


# The exact-text rule's reason mentions "a computed span" too, so a test keyed on the word "span"
# passes on THAT rule; the span rule is told apart by its own reason.
_SPAN_REASON = "splicing a file region between two found anchors"


def test_a_computed_span_edit_in_a_heredoc_is_routed_to_anchor_edit():
    hit = N.match_authored(shell_text.heredoc_bodies(_SPAN_IN_A_HEREDOC))
    assert hit is not None and hit[0] == "anchor_edit"
    assert hit[1].startswith(_SPAN_REASON) and "replace-span" in hit[1]


def test_a_computed_span_edit_written_as_a_script_is_routed_to_anchor_edit():
    script = ("text = path.read_text()\nstart = text.find('# BEGIN')\n"
              "end = text.find('# END', start)\n"
              "path.write_text(text[:start] + block + text[end + len('# END'):])\n")
    hit = N.match_tool(script, "Write")
    assert hit is not None and hit[1].startswith(_SPAN_REASON)


def test_a_script_doing_both_edits_gets_the_span_reason():
    script = ("s = p.read_text()\na = s.index('A')\nb = s.index('B')\n"
              "s = s.replace('x', 'y')\np.write_text(s[:a] + new + s[b:])\n")
    assert N.match_authored(script)[1].startswith(_SPAN_REASON)


@pytest.mark.parametrize("text", [
    # one found anchor and a slice, nothing written back: reading, not editing
    "i = s.index('x')\nj = s.index('y')\nprint(s[:i] + '|' + s[j:])\n",
    # two finds and a write, but no splice
    "a = s.find('x')\nb = s.find('y')\nout.write(str(b - a))\n",
    # prose describing the trap
    "Never splice s[:a] + new + s[b:] after two index() calls; write it with anchor_edit.\n",
])
def test_the_span_rule_needs_the_whole_shape(text):
    hit = N.match_authored(text)
    assert hit is None or not hit[1].startswith(_SPAN_REASON), hit


def test_the_span_rule_is_the_shared_detector():
    # one regex for the nudge and block-index-splice, so the two cannot drift apart. Compared by
    # SOURCE: `re.compile` caches by pattern, so a second copy of the literal would be the very
    # same object and an identity check could not see the duplicate.
    import splice_span
    source = Path(N.__file__).read_text(encoding="utf-8")
    assert r"(?=.*\b\w+\[\s*:[^\]\n]+\]\s*\+)" not in source
    assert "splice_span.SPAN_SHAPE" in source
    assert any(rx is splice_span.SPAN_SHAPE for rx, _tool, _why in N._ANY_TOOL_RULES)


def test_a_splice_the_guard_refuses_is_left_to_the_guard(home, monkeypatch, capsys):
    """block-index-splice refuses the whole call and names anchor_edit itself. A nudge there would
    spend this session's one anchor_edit pointer on a call that never runs."""
    _feed(monkeypatch, _ev(_SPAN_IN_A_HEREDOC, "span1"))
    assert N.main() == 0
    assert capsys.readouterr().out.strip() == ""
    # the pointer is still owed: the same chore authored with Write is nudged afterwards
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "span1",
                        "tool_input": {"content": shell_text.heredoc_bodies(_SPAN_IN_A_HEREDOC)}})
    N.main()
    assert "anchor_edit" in capsys.readouterr().out


def test_a_fully_checked_splice_the_guard_lets_through_is_still_nudged(home, monkeypatch, capsys):
    checked = _SPAN_IN_A_HEREDOC.replace(
        "a = s.index(", "assert s.count('def natural_widths(') == 1\n"
        "assert s.count('def render(') == 1\na = s.index(", 1).replace(
        "p.write_text(", "assert s[a:b].count('\\n') == 12\np.write_text(", 1)
    _feed(monkeypatch, _ev(checked, "span3"))
    N.main()
    assert _SPAN_REASON in capsys.readouterr().out


def test_the_same_splice_authored_into_a_file_by_cat_is_still_nudged(home, monkeypatch, capsys):
    authored = _SPAN_IN_A_HEREDOC.replace("python3 - ", "cat > /tmp/edit.py ", 1)
    _feed(monkeypatch, _ev(authored, "span2"))
    N.main()
    out = capsys.readouterr().out
    assert "anchor_edit" in out and _SPAN_REASON in out


def test_a_large_authored_file_is_matched_in_linear_time():
    # The authored-text rules run on every Write and Edit. An unanchored `(?=.*X)` lookahead is
    # retried at every offset, so a 100 KB file without the shape cost seconds per call.
    import time
    text = "value = compute(item)\n" * 40_000                     # ~880 KB, no match anywhere
    began = time.monotonic()
    assert N.match_authored(text) is None
    assert time.monotonic() - began < 2.0


# ---- a hand-rolled plan dry-run: pulling the python fences out of a plan -------------------------
# The chore plan_codecheck replaces: a driver that regex-extracts a plan's ```python blocks, writes
# them somewhere and runs the checks. Each copy carried the previous one's quirks.

_FENCE = "`" * 3


@pytest.mark.parametrize("text", [
    "blocks = re.findall(r\"%spython\\n(.*?)%s\", plan, re.S)\n" % (_FENCE, _FENCE),
    "BLOCK = re.compile(r\"%spython\\n(.*?)%s\", re.S)\n" % (_FENCE, _FENCE),
    "j = plan.index(\"%spython\\n\", i) + len(\"%spython\\n\")\n" % (_FENCE, _FENCE),
])
def test_a_driver_extracting_a_plans_python_blocks_is_routed_to_plan_codecheck(text):
    assert N.match_authored(text)[0] == "plan_codecheck"


@pytest.mark.parametrize("text", [
    # a plan that merely CONTAINS python blocks is not the extraction chore
    "- [ ] **Step 1: Write the failing test**\n\n%spython\ndef test_x():\n    assert f()\n%s\n"
    % (_FENCE, _FENCE),
    # a markdown fence matcher that is not about python blocks
    "FENCE = re.compile(r\"^ {0,3}(%s|~~~)(.*)$\")\n" % _FENCE,
])
def test_the_plan_rule_needs_the_extraction_not_just_a_fence(text):
    hit = N.match_authored(text)
    assert hit is None or hit[0] != "plan_codecheck", hit


def test_the_command_reading_keeps_precedence_over_the_authored_one():
    # the command rules are the shipped, measured behaviour; the authored pass only extends reach
    command = _REPLACE_IN_A_HEREDOC + "pgrep -f something\n"
    text = N.extract_text("Bash", {"command": command})
    assert N.match_tool(text, tool_name="Bash")[0] == "procsig"


# ---- how to LAUNCH the tool comes from the tool, not from the hook ------------------------------
#
# The nudge suggested `uv run <tool>.py --help` for every tool. mutation_arm runs its arm as
# `<its own interpreter> -m pytest`, so under `uv run` - an isolated interpreter with neither
# pytest nor the project - every arm reads INCONCLUSIVE. The tool DECLARES its launch
# (`LAUNCH_WITH`), read from its source without importing it, so the next tool with the same need
# states it once and cannot be forgotten by a special case in this hook.

def _nudge_for(cmd, session, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))          # no local toolbox: the shipped copy answers
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return _run(_event(cmd, session=session), monkeypatch, capsys)


def test_mutation_arm_is_suggested_with_the_project_interpreter_not_uv_run(tmp_path, monkeypatch,
                                                                            capsys):
    msg = _nudge_for("git stash && pytest tests/t.py::test_y", "m1", tmp_path, monkeypatch, capsys)
    assert msg is not None and "mutation_arm" in msg
    assert "uv run" not in msg, msg
    assert ".venv" in msg and "mutation_arm.py --help" in msg


def test_a_tool_declaring_nothing_is_still_suggested_with_uv_run(tmp_path, monkeypatch, capsys):
    """Control: the default launch is unchanged for every tool that declares no requirement."""
    msg = _nudge_for("pkill -f myserver", "m2", tmp_path, monkeypatch, capsys)
    assert msg is not None and "uv run " in msg and "procsig.py --help" in msg


def test_the_declaration_is_read_without_executing_the_tool(tmp_path):
    tool = tmp_path / "t.py"
    tool.write_text('raise SystemExit("importing me is a bug")\nLAUNCH_WITH = "project-python"\n',
                    encoding="utf-8")
    assert N.declared_launch(tool) == "project-python"


def test_an_absent_or_unreadable_declaration_means_uv(tmp_path):
    plain = tmp_path / "plain.py"
    plain.write_text("x = 1\n", encoding="utf-8")
    broken = tmp_path / "broken.py"
    broken.write_text("def (:\n", encoding="utf-8")
    assert N.declared_launch(plain) == "uv"
    assert N.declared_launch(broken) == "uv"
    assert N.declared_launch(tmp_path / "missing.py") == "uv"


def test_an_unknown_declaration_never_falls_back_to_uv_run(tmp_path):
    """A value this hook does not know is a requirement it cannot honour - naming `uv run` anyway
    would be the defect this section exists to remove."""
    tool = tmp_path / "t.py"
    tool.write_text('LAUNCH_WITH = "conda-env"\n', encoding="utf-8")
    cmd, note = N.launch_command(tool)
    assert "uv run" not in cmd + note and str(tool) in cmd
    assert "conda-env" in note, "the reader is told why no launcher was given"


def _shipped_nudge_targets(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    targets = {}
    for tool in sorted(N.ruled_tools()):
        found = N._tool_invocation(tool)
        if found is not None:
            targets[tool] = found[1]
    return targets


def test_every_nudged_tool_declares_a_launch_this_hook_knows(tmp_path, monkeypatch):
    for tool, path in _shipped_nudge_targets(tmp_path, monkeypatch).items():
        assert N.declared_launch(path) in N.LAUNCHERS, tool
        # The docstring route too: an ambiguous or unknown launch would print no launcher at all.
        assert N.resolve_launch(path) in N.LAUNCHERS, tool


def test_a_nudged_tool_that_runs_pytest_on_its_own_interpreter_declares_the_project_python(
        tmp_path, monkeypatch):
    """The shape, not the instance: a tool whose work is `sys.executable -m pytest` is only as good
    as the interpreter it was launched with, so it must say so or the nudge sends it to uv."""
    runs_own_pytest = re.compile(r"sys\.executable\s*,\s*[\"']-m[\"']\s*,\s*[\"']pytest[\"']")
    checked = []
    for tool, path in _shipped_nudge_targets(tmp_path, monkeypatch).items():
        if runs_own_pytest.search(Path(path).read_text(encoding="utf-8")):
            checked.append(tool)
            assert N.declared_launch(path) == "project-python", tool
    assert "mutation_arm" in checked, "the detector must see the tool it was written for"


# ---- a tool that says how to launch it in its DOCSTRING is launched that way -------------------
#
# gate.py's docstring says "plain python3, NOT uv run" - under `uv run` the gates it runs inherit
# uv's isolated interpreter on PATH, so a `python3 -m pytest` gate dies with `No module named
# pytest` and reads as RED. It declared no LAUNCH_WITH, so the nudge (and the background-gate
# block) told agents `uv run gate.py`: the one launch the jig forbids. A launch documented for the
# tool itself is now a declaration too, so a tool that writes its launch down once is believed.

_PLAIN_PY = "python" if os.name == "nt" else "python3"
_EXPECTED_PREFIX = {
    "uv": "uv run ",
    "python3": _PLAIN_PY + " ",
    "project-python": (".venv\\Scripts\\python.exe " if os.name == "nt" else ".venv/bin/python "),
}


def _tool_file(tmp_path, doc, body="", name="t.py"):
    tool = tmp_path / name
    tool.write_text('"""' + doc + '"""\n' + body, encoding="utf-8")
    return tool


@pytest.mark.parametrize(
    ("label", "doc", "expected"),
    [
        ("plain python3", "Run:\n  python3 scripts/t.py --x 1\n", "python3"),
        ("the plugin shim", "Run:\n  `bash hooks/run-python.sh skills/s/t.py show`\n", "python3"),
        ("the project venv", "Run:\n  `.venv/bin/python scripts/t.py --mutate a`\n",
         "project-python"),
        ("a uv counter-example beside the real launch",
         "Run (plain python3, NOT uv run):\n  `uv run scripts/t.py` is wrong here\n"
         "  python3 scripts/t.py -- pytest -q\n", "python3"),
    ],
)
def test_a_launch_documented_for_the_tool_itself_is_the_one_suggested(tmp_path, label, doc,
                                                                       expected):
    cmd, _note = N.launch_command(_tool_file(tmp_path, doc))
    assert cmd.startswith(_EXPECTED_PREFIX[expected]), (label, cmd)


@pytest.mark.parametrize(
    ("label", "doc"),
    [
        ("uv run only", "Run: `uv run scripts/t.py --root .`\n"),
        ("no launch written at all", "Does a thing.\n"),
        ("python3 launching a DIFFERENT file",
         'Run: `uv run scripts/t.py --a "python3 old.py" --b "python3 new.py"`\n'),
        ("python3 on a file whose name only ENDS like this one", "Run: python3 scripts/not_t.py\n"),
    ],
)
def test_a_tool_that_documents_no_other_launch_is_still_suggested_with_uv_run(tmp_path, label,
                                                                              doc):
    """Controls: only a launch of THIS file counts, and uv stays the default."""
    cmd, _note = N.launch_command(_tool_file(tmp_path, doc))
    assert cmd.startswith("uv run "), (label, cmd)


def test_two_different_documented_launches_suggest_neither(tmp_path):
    """A docstring that shows the tool run two non-uv ways is ambiguous: guessing either one is
    the wrong-interpreter suggestion this section removes, so the reader is sent to the doc."""
    doc = "Run:\n  python3 scripts/t.py a\n  .venv/bin/python scripts/t.py b\n"
    tool = _tool_file(tmp_path, doc)
    cmd, note = N.launch_command(tool)
    assert cmd == "%s --help" % tool, cmd
    assert "docstring" in note and "uv run" not in cmd + note


def test_a_declaration_outranks_the_docstring(tmp_path):
    tool = _tool_file(tmp_path, "Run: python3 scripts/t.py\n", body='LAUNCH_WITH = "uv"\n')
    assert N.launch_command(tool)[0].startswith("uv run ")


def test_the_docstring_is_read_without_executing_the_tool(tmp_path):
    tool = _tool_file(tmp_path, "Run: python3 scripts/t.py\n",
                      body='raise SystemExit("importing me is a bug")\n')
    assert N.launch_command(tool)[0].startswith(_EXPECTED_PREFIX["python3"])


def test_the_plain_interpreter_note_says_why_uv_run_is_wrong(tmp_path):
    _cmd, note = N.launch_command(_tool_file(tmp_path, "Run: python3 scripts/t.py\n"))
    assert "uv run" in note and "RED" in note, note


def test_gate_is_suggested_with_a_plain_interpreter_not_uv_run(tmp_path, monkeypatch, capsys):
    """The reported instance, end to end through main()."""
    msg = _nudge_for("pytest -q | tail -3", "g1", tmp_path, monkeypatch, capsys)
    assert msg is not None and "gate.py --help" in msg, msg
    assert "uv run" not in msg.split("gate.py --help")[0], msg
    assert (_PLAIN_PY + " ") in msg, msg


# ---- the pin, per jig: what the nudge suggests is what the jig itself says --------------------

def _shipped_jigs():
    """{tool: shipped path} for every tool a rule can name, ignoring any local toolbox copy."""
    out = {}
    for tool in sorted(N.ruled_tools()):
        path = N._shipped_dir() / (tool + ".py")
        path = path if path.is_file() else N._sibling_skill_script(tool)
        if path is not None:
            out[tool] = path
    return out


_SHIPPED_JIGS = _shipped_jigs()


def _what_the_jig_says(path):
    """The launch the jig asks for, read INDEPENDENTLY of the hook's own parser: its
    `LAUNCH_WITH` line, else the word(s) in front of each whitespace token of its docstring that
    names this very file."""
    src = Path(path).read_text(encoding="utf-8")
    declared = re.search(r"^LAUNCH_WITH\s*(?::\s*str\s*)?=\s*[\"']([^\"']+)[\"']", src, re.M)
    if declared:
        return declared.group(1)
    said = set()
    for line in (ast.get_docstring(ast.parse(src)) or "").splitlines():
        words = [w.strip("`()'\"") for w in line.split()]
        for i, word in enumerate(words):
            if Path(word.replace("\\", "/")).name != Path(path).name or i == 0:
                continue
            before = words[i - 1]
            if before in ("python3", "python") or before.endswith("run-python.sh"):
                said.add("python3")
            elif ".venv" in before:
                said.add("project-python")
            elif before == "run" and i >= 2 and words[i - 2] == "uv":
                said.add("uv")
    non_uv = said - {"uv"}
    return non_uv.pop() if len(non_uv) == 1 else ("ambiguous" if non_uv else "uv")


def test_the_independent_reading_sees_the_jig_it_was_written_for():
    """Control: an oracle that answered "uv" for everything would pass the pin below vacuously."""
    assert _what_the_jig_says(_SHIPPED_JIGS["gate"]) == "python3"
    assert _what_the_jig_says(_SHIPPED_JIGS["mutation_arm"]) == "project-python"
    assert _what_the_jig_says(_SHIPPED_JIGS["procsig"]) == "uv"


@pytest.mark.parametrize("tool", sorted(_SHIPPED_JIGS))
def test_the_nudge_suggests_each_jig_the_way_the_jig_says_to_launch_it(tool):
    """The shape, not the instance: every jig a rule can name, against its own words. A new jig
    that documents a launch is covered the moment a rule names it, with no edit here."""
    path = _SHIPPED_JIGS[tool]
    expected = _what_the_jig_says(path)
    cmd, _note = N.launch_command(path)
    if expected == "ambiguous":
        assert cmd == "%s --help" % path, (tool, cmd)
    else:
        assert cmd.startswith(_EXPECTED_PREFIX[expected]), (tool, expected, cmd)


# ---- a jig that runs YOUR command must never be suggested under uv run ------------------------
#
# Measured 2026-09-26: under `uv run`, a child `python3` resolves to uv's ephemeral build env,
# which has no pytest. gate.py reported GATE RED rc=1 for a gate that passed under plain python3;
# ci_triage `--cmd "python3 -m pytest --version"` exited 1 with "No module named pytest" where
# python3 exited 0; transfer `check --cmd` read its sampler as unreadable (UNKNOWN, rc 2) where
# python3 read it (rc 1). A jig that only spawns a FIXED program (git, gh) is unaffected.

#: Nudged jigs that spawn a command the CALLER supplies, so its children inherit the launcher.
_RUNS_YOUR_COMMANDS = {
    "gate": "--gate / -- / --then",
    "ci_triage": "--cmd",
    "transfer": "check --cmd (a sampler)",
    "mutation_arm": "the arm's pytest, on its own interpreter",
    "hookbench": "each arm's hooks.json commands, through bash -c",
}
#: Nudged jigs whose computed argv only ever names a fixed program, never the caller's command.
_SPAWNS_ONLY_FIXED_PROGRAMS = {
    "ci_wait": "gh run list",
    "pushcheck": "git",
    "wtclean": "git worktree remove",
    "factedit": "memory_engine.py, on the first NON-venv python3 on PATH (it skips uv's)",
    "winpytest": "git, ssh and scp; the pytest it starts runs on the remote host",
    "backlogcheck": "git and gh",
    "remote_wait": "ssh; what it reads runs on the remote host",
}


def _spawns_a_computed_argv(path):
    """True when a subprocess call's argv is anything but a list literal led by a string - the
    only way a caller's command can reach a child. It sees `subprocess.<fn>(...)` calls only, so a
    runner injected as a parameter (fleet_ssh's `run=`) is not seen; ssh runs its command remotely,
    where the local PATH does not reach."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"
                and node.func.attr in ("run", "Popen", "call", "check_call", "check_output")):
            continue
        first = node.args[0] if node.args else None
        if not (isinstance(first, ast.List) and first.elts and isinstance(first.elts[0], ast.Constant)
                and isinstance(first.elts[0].value, str)):
            return True
    return False


def test_every_nudged_jig_that_spawns_a_computed_argv_is_classified():
    """The enumeration is pinned, not just its members: a new jig that runs a computed command
    fails here until someone decides which list it belongs in."""
    flagged = {tool for tool, path in _SHIPPED_JIGS.items() if _spawns_a_computed_argv(path)}
    assert "gate" in flagged, "the detector must see the jig it was written for"
    assert flagged == set(_RUNS_YOUR_COMMANDS) | set(_SPAWNS_ONLY_FIXED_PROGRAMS)


@pytest.mark.parametrize("tool", [
    "gate",
    "ci_triage",
    "transfer",
    "mutation_arm",
    "hookbench",
])
def test_a_nudged_jig_that_runs_your_commands_is_never_suggested_under_uv_run(tool):
    cmd, _note = N.launch_command(_SHIPPED_JIGS[tool])
    assert not cmd.startswith("uv run"), (tool, cmd)


# ---- ci_triage and jsonl_grep are bounded, so far-apart lines are not one chore -------------------
# Both were compiled with re.S and an unbounded `.*`, and they apply to authored text, so a file
# naming `cargo build` at the top and piping into grep 200 lines later read as a hand-piped build
# log. ci_triage is a PIPELINE, so it is bounded to one logical line (a backslash continuation still
# joins lines); jsonl_grep is a script shape, so it keeps a window of about twenty lines.

_FILLER = "x = 1\n" * 200


def test_ci_triage_does_not_join_two_far_apart_lines_of_a_written_file():
    text = "cargo build --release\n" + _FILLER + "cat README | grep install\n"
    assert N.match_tool(text, "Write") is None


def test_ci_triage_does_not_join_two_statements_on_different_lines_of_a_command():
    assert N.match_tool("cargo build --release\nls | grep x", "Bash") is None


def test_ci_triage_still_sees_a_continued_command_line():
    assert N.match_tool("cargo build \\\n  --release 2>&1 | grep error", "Bash")[0] == "ci_triage"


def test_jsonl_grep_does_not_join_a_distant_mention_and_a_plain_json_load():
    text = "# reads out.jsonl later\n" + _FILLER + "cfg = json.load(open('cfg.json'))\n"
    assert N.match_tool(text, "Write") is None


def test_jsonl_grep_still_sees_a_short_hand_rolled_jsonl_reader():
    text = ("import json\n\nPATH = 'events.jsonl'\n\nwith open(PATH) as fh:\n"
            "    for raw in fh:\n        row = json.loads(raw)\n")
    assert N.match_tool(text, "Write")[0] == "jsonl_grep"


def test_main_nudges_on_a_far_apart_write_only_when_the_lines_are_close(home, monkeypatch, capsys):
    _with_tool(home, "ci_triage")
    far = "cargo build --release\n" + _FILLER + "cat README | grep install\n"
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "c4a",
                        "tool_input": {"file_path": "/tmp/b.sh", "content": far}})
    N.main()
    assert capsys.readouterr().out.strip() == ""
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "c4b",
                        "tool_input": {"file_path": "/tmp/b.sh",
                                       "content": "cargo build --release 2>&1 | grep error\n"}})
    N.main()
    assert "ci_triage" in capsys.readouterr().out


# ---- NotebookEdit is registered for this hook, so its new cell source is scanned ------------------

def test_extract_text_notebookedit_is_the_new_source():
    assert N.extract_text("NotebookEdit", {"new_source": "print(1)", "cell_id": "c"}) == "print(1)"


def test_main_nudges_on_a_notebook_cell_that_hand_rolls_the_chore(home, monkeypatch, capsys):
    _with_tool(home, "jsonl_grep")
    _feed(monkeypatch, {"tool_name": "NotebookEdit", "session_id": "nb1",
                        "tool_input": {"notebook_path": "/tmp/n.ipynb", "cell_id": "c1",
                                       "new_source": "import json\n[json.loads(l) for l in open('x.jsonl')]"}})
    assert N.main() == 0
    assert "jsonl_grep" in capsys.readouterr().out


def test_main_silent_on_a_notebook_cell_delete(home, monkeypatch, capsys):
    _with_tool(home, "jsonl_grep")
    _feed(monkeypatch, {"tool_name": "NotebookEdit", "session_id": "nb2",
                        "tool_input": {"notebook_path": "/tmp/n.ipynb", "cell_id": "c1",
                                       "edit_mode": "delete"}})
    assert N.main() == 0 and capsys.readouterr().out.strip() == ""


# ---- no session_id: no dedup, so every matching call nudges ---------------------------------------
# Claude Code always sends a session_id. Without one there is no session to dedup within, and a
# fallback key would be shared by every sessionless caller for as long as the state file lives,
# turning a missing field into permanent silence. A nudge that repeats is the safer failure.

def test_without_a_session_id_every_matching_call_nudges(home, monkeypatch, capsys):
    _with_tool(home)
    outs = []
    for _ in range(3):
        _feed(monkeypatch, {"tool_name": "Bash",
                            "tool_input": {"command": "git rev-parse --abbrev-ref HEAD"}})
        N.main()
        outs.append("git_state" in capsys.readouterr().out)
    assert outs == [True, True, True]


def test_control_with_a_session_id_only_the_first_call_nudges(home, monkeypatch, capsys):
    _with_tool(home)
    outs = []
    for _ in range(3):
        _feed(monkeypatch, _ev("git rev-parse --abbrev-ref HEAD", "dedup-ctl"))
        N.main()
        outs.append("git_state" in capsys.readouterr().out)
    assert outs == [True, False, False]


# ---- PowerShell reads its own escapes ------------------------------------------------------------
# `"C:\tmp\"` closes under PowerShell, so the single-quoted text after it is inert prose. Read as
# Bash the backslash escaped the closing quote and the quoted words stayed visible to the rules.

_PS_PATH_THEN_QUOTED_CHORE = "Write-Output \"C:\\tmp\\\" 'pkill -f vm'"


def _ev_as(tool_name, cmd, session):
    return {"tool_name": tool_name, "session_id": session, "tool_input": {"command": cmd}}


def test_extract_text_powershell_blanks_single_quotes_after_a_backslash_path():
    text = N.extract_text("PowerShell", {"command": _PS_PATH_THEN_QUOTED_CHORE})
    assert N.match_tool(text, "PowerShell") is None


def test_main_powershell_does_not_nudge_on_single_quoted_prose_after_a_path(home, monkeypatch,
                                                                             capsys):
    _with_tool(home, "procsig")
    _feed(monkeypatch, _ev_as("PowerShell", _PS_PATH_THEN_QUOTED_CHORE, "ps-path"))
    N.main()
    assert "procsig" not in capsys.readouterr().out


def test_main_powershell_control_a_real_pkill_still_nudges(home, monkeypatch, capsys):
    _with_tool(home, "procsig")
    _feed(monkeypatch, _ev_as("PowerShell", "pkill -f vm", "ps-ctl"))
    N.main()
    assert "procsig" in capsys.readouterr().out


# `git show REV:f > f` overwrites the work-tree file with its committed text by hand - the RED half
# of proving a test pins an uncommitted fix, restored by a hand-rolled copy that parallel agents
# took from a sibling. Replayed over 113,665 recorded Bash calls: 112 firings through the hook, 87
# of the pattern's 125 with pytest in the same command. The redirect target must BE the shown path: a `git show X:f >
# /tmp/...` is a read into scratch for a diff, and the looser shape fired 447 times for that.
@pytest.mark.parametrize("command", [
    "git show HEAD:src/x.py > src/x.py && pytest tests/test_x.py",
    "git -C /repo show HEAD~1:src/x.py > src/x.py",
    'git show "HEAD:src/x.py" > "src/x.py"',
    "git show 03afbea^:src/x.py > ./src/x.py; python3 probe.py",
    "for f in $(git diff --name-only HEAD); do git show HEAD:$f > $f; done",
])
def test_a_hand_rolled_revert_points_at_mutation_arm(command):
    assert N.match_tool(command, "Bash")[0] == "mutation_arm"


@pytest.mark.parametrize("command", [
    "git show HEAD:src/x.py > /tmp/x_head.py",
    'git show HEAD:src/x.py > "$S/old/src/x.py"',
    "git show HEAD:src/x.py > src/x.py.orig",
    "git show HEAD:a.py > b.py",
    "git show HEAD:src/x.py | diff - src/x.py",
])
def test_a_committed_text_read_into_another_file_is_not_a_revert(command):
    matched = N.match_tool(command, "Bash")
    assert matched is None or matched[0] != "mutation_arm", matched


# ---- a hand-rolled mutate-then-pytest arm points at mutation_arm --------------------------------
#
# The shape recurred three times as a prose rule and failed each time: a throwaway `arms.py` /
# `mutate.py` that holds a table of exact-text mutations, writes each into a source, runs pytest
# and puts the file back from a copy. Priced over the transcript corpus (151,271 distinct Bash,
# Write and Edit calls): the authored shape fires on 106 calls in 55 sessions, and reading every
# firing found a handful of documents (a plan, a report) and the rest hand-rolled arms. The inline
# shell form (`sed -i` the source, pytest, copy the backup back) is a further 52 calls in 27
# sessions, all real arms.

_HAND_ROLLED_ARMS = '''"""Apply one mutation at a time, run the named tests, restore from a copy."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path("/work/project")
TARGET = ROOT / "src/pkg/policy.py"
ARMS = {
    "no_check": ("if self.cooldown < 0:", "if False:"),
}


def run(label):
    old, new = ARMS[label]
    shutil.copy(TARGET, TARGET.with_suffix(".saved"))
    TARGET.write_text(TARGET.read_text().replace(old, new))
    done = subprocess.run(["python", "-m", "pytest", "-q", "tests/test_policy.py"], cwd=ROOT)
    shutil.copy(TARGET.with_suffix(".saved"), TARGET)
    return done.returncode
'''


def test_a_hand_rolled_arm_script_points_at_mutation_arm():
    assert N.match_tool(_HAND_ROLLED_ARMS, "Write")[0] == "mutation_arm"
    assert N.match_authored(_HAND_ROLLED_ARMS)[0] == "mutation_arm"


def test_the_same_arm_inside_a_bash_heredoc_points_at_mutation_arm():
    command = "python3 - <<'EOF'\n" + _HAND_ROLLED_ARMS + "EOF"
    assert N.match_authored(N.heredoc_bodies(command))[0] == "mutation_arm"


def test_a_hand_rolled_arm_outranks_the_exact_text_replace_rule():
    """The script also reads, replaces and writes text, which is anchor_edit's own shape."""
    assert ".replace(" in _HAND_ROLLED_ARMS and "write_text(" in _HAND_ROLLED_ARMS
    assert N.match_authored(_HAND_ROLLED_ARMS)[0] == "mutation_arm"


@pytest.mark.parametrize("text", [
    # A driver that already calls the jig is the answer, not the problem.
    _HAND_ROLLED_ARMS + '\nJIG = "compuse-toolbox/scripts/mutation_arm.py"\n',
    # A document ABOUT arms: a plan or report quotes the words but is not a script.
    "# Task 6 report\n\nThe mutation arms ran under python -m pytest and each was restored from "
    "a copy with shutil.copy; the driver used write_text().\n",
    # An ordinary script that runs pytest and writes a file, with no mutation table.
    'import subprocess\nfrom pathlib import Path\nsubprocess.run(["python", "-m", "pytest", "-q"])\n'
    'Path("out.txt").write_text("done")\n',
    # Test code that names the words without driving pytest or restoring anything.
    "def test_mutation_is_reported():\n    assert report('mutated') == 'mutation'\n",
])
def test_authored_text_that_is_not_a_hand_rolled_arm_is_left_alone(text):
    matched = N.match_authored(text)
    assert matched is None or matched[0] != "mutation_arm", matched


@pytest.mark.parametrize("command", [
    "cp src/x.py src/x.py.bak && sed -i 's/>= 1/>= 2/' src/x.py && "
    "python -m pytest -q tests/test_x.py; cp src/x.py.bak src/x.py",
    "F=src/x.py; cp $F /tmp/x.orig; sed -i 's/a/b/' $F; pytest tests/test_x.py -q; mv /tmp/x.orig $F",
    "sed -i 's/guard()/pass/' src/x.py && pytest tests/test_x.py -q; git checkout -- src/x.py",
])
def test_an_inline_sed_mutation_with_a_restore_points_at_mutation_arm(command):
    text = N.extract_text("Bash", {"command": command})
    assert N.match_tool(text, "Bash")[0] == "mutation_arm"


@pytest.mark.parametrize("command", [
    "sed -i 's/a/b/' src/x.py && pytest tests/test_x.py -q",
    "pytest tests/test_x.py -q && cp build/out.txt dist/out.txt",
    "cp src/x.py src/x.py.bak",
])
def test_an_ordinary_edit_or_test_run_is_not_an_inline_arm(command):
    text = N.extract_text("Bash", {"command": command})
    matched = N.match_tool(text, "Bash")
    assert matched is None or matched[0] != "mutation_arm", matched


def test_main_nudges_a_written_arm_script_toward_mutation_arm(tmp_path, monkeypatch, capsys):
    event = {"tool_name": "Write", "session_id": "arm1",
             "tool_input": {"file_path": "/tmp/s/arms.py", "content": _HAND_ROLLED_ARMS}}
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    msg = _run(event, monkeypatch, capsys)
    assert msg is not None and "mutation_arm.py" in msg, msg
    assert "scratch copy" in msg and "--battery" in msg, msg


# ---- a hand-rolled transcript condenser: transcript_tail's chore ------------------------------
# A Write of a script that reads ONE transcript (a `*.jsonl` path on its command line), json-loads
# each record and walks `message.content` down to its text blocks. Replayed over the transcript
# corpus: the broad shape (`.jsonl`, `json.loads`, `message` then `content`) fired on 39 of 8,418
# Write bodies, nearly all CORPUS walks (transcript_index's chore) or hooks reading their event's
# `transcript_path`; requiring one file and a text-block read left 1 of 8,424, the condenser that
# was hand-rolled while transcript_tail existed. 0 of 14,089 Edit fragments.

_CONDENSER = '''"""Condense a transcript to its text turns.

Usage: python3 condense.py <transcript.jsonl> > out.txt
"""
import json
import sys


def text_of(content):
    if isinstance(content, str):
        return [content]
    return [block.get("text", "") for block in content or []
            if isinstance(block, dict) and block.get("type") == "text"]


for raw in open(sys.argv[1], encoding="utf-8"):
    rec = json.loads(raw)
    if rec.get("type") not in ("user", "assistant"):
        continue
    msg = rec.get("message") or {}
    for text in text_of(msg.get("content")):
        print(rec["type"].upper(), text[:300])
'''


def test_a_written_transcript_condenser_points_at_transcript_tail():
    hit = N.match_tool(_CONDENSER, "Write")
    assert hit is not None and hit[0] == "transcript_tail", hit
    assert "--all --role both" in hit[1]


@pytest.mark.parametrize("tool_name", ["Edit", "MultiEdit", "NotebookEdit"])
def test_the_condenser_signature_holds_for_every_authoring_tool(tool_name):
    assert N.match_tool(_CONDENSER, tool_name)[0] == "transcript_tail"


def test_the_condenser_signature_is_not_a_command_rule():
    # scoped to authored text: a command line carrying the same words is not a script being written
    hit = N.match_tool(_CONDENSER, "Bash")
    assert hit is None or hit[0] != "transcript_tail", hit


@pytest.mark.parametrize("variant", [
    # a CORPUS walk is transcript_index's chore, not one session's turns
    _CONDENSER.replace("open(sys.argv[1], encoding=\"utf-8\")",
                       "(l for p in Path.home().joinpath('.claude', 'projects').rglob('*.jsonl') "
                       "for l in open(p))"),
    # a hook reading the transcript its event names is production code, not a hand-roll
    _CONDENSER.replace("sys.argv[1]", "event['transcript_path']"),
    # reading tool INPUTS, never a text block: a replay or a diff, not a condenser
    _CONDENSER.replace('block.get("text", "")', 'block.get("input")').replace(
        'block.get("type") == "text"', 'block.get("type") == "tool_use"'),
])
def test_other_transcript_readers_are_not_the_condenser(variant):
    hit = N.match_tool(variant, "Write")
    assert hit is None or hit[0] != "transcript_tail", hit


def test_transcript_tail_is_ruled_and_no_longer_exempted():
    assert "transcript_tail" in N.ruled_tools()
    assert "transcript_tail" not in N.NO_COMMAND_SHAPE


def test_main_nudges_a_condenser_write_with_the_shipped_tool(home, monkeypatch, capsys):
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "tt1",
                        "tool_input": {"file_path": "/tmp/condense.py", "content": _CONDENSER}})
    assert N.main() == 0
    out = capsys.readouterr().out
    assert "transcript_tail.py" in out and "--all --role both" in out


# ---- a hand-written CI-template distribution script: template_sweep's chore ------------------
#
# The miss: a Write of a scratch script that distributed a CI template to 27 repos, committed,
# gated and pushed, while the local template_sweep jig did exactly that. Replayed over the
# transcript corpus: 5 of 8,673 Write bodies, every one such a script; 0 of 14,665 Edit fragments.

_DIST_SCRIPT = '''#!/usr/bin/env python3
"""Distribute the default_cicd_private template to an explicit repo list, one repo at a time."""
import subprocess
import sys

for repo in sys.argv[1:]:
    subprocess.run(["./distribute.sh", repo], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-am", "ci: distribute"], check=True)
    subprocess.run(["git", "-C", repo, "push"], check=True)
'''


@pytest.mark.parametrize("tool_name", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
def test_a_written_template_distribution_script_points_at_template_sweep(tool_name):
    hit = N.match_tool(_DIST_SCRIPT, tool_name)
    assert hit is not None and hit[0] == "template_sweep", hit


@pytest.mark.parametrize("variant", [
    _DIST_SCRIPT.replace("default_cicd_private", "default_cicd_public"),
    _DIST_SCRIPT.replace("the default_cicd_private template", "a default_cicd template's .github"),
    _DIST_SCRIPT.replace("#!/usr/bin/env python3\n", "").replace("import subprocess\n", "import subprocess as sp\n"),
    "#!/usr/bin/env bash\n# Distribute default_cicd_public to every consumer\n"
    "for r in a b; do ./distribute.sh \"$r\"; git -C \"$r\" push; done\n",
])
def test_the_distribution_signature_covers_its_spellings(variant):
    hit = N.match_tool(variant, "Write")
    assert hit is not None and hit[0] == "template_sweep", hit


@pytest.mark.parametrize("text", [
    # prose that names the chore is not a script performing it: handovers, commit messages, plans
    "# Handover\n\nDistribute default_cicd_private to the remaining 12 repos, then gate each.\n",
    "ci: distribute default_cicd_private 1d6765f\n\n- Free-threaded cells from [tool.ci]\n",
    # the jig's own source and tests name themselves
    _DIST_SCRIPT + "\n# superseded by template_sweep\n",
    # a script that runs subprocess for something else, beside a mention of a template
    '"""Drop the Quickstart notebook from one repo."""\nimport subprocess\n'
    "# the notebook came from default_cicd_private\n",
])
def test_other_text_naming_a_template_is_not_the_distribution_chore(text):
    hit = N.match_tool(text, "Write")
    assert hit is None or hit[0] != "template_sweep", hit


def test_the_distribution_signature_is_not_a_command_rule():
    hit = N.match_tool(_DIST_SCRIPT, "Bash")
    assert hit is None or hit[0] != "template_sweep", hit


def test_main_nudges_a_distribution_script_write_when_the_jig_is_installed(home, monkeypatch, capsys):
    _with_tool(home, "template_sweep")
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "ts1",
                        "tool_input": {"file_path": "/tmp/dist_batch.py", "content": _DIST_SCRIPT}})
    assert N.main() == 0
    assert "template_sweep" in capsys.readouterr().out


def test_main_is_silent_on_a_distribution_script_without_the_jig(home, monkeypatch, capsys):
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "ts2",
                        "tool_input": {"file_path": "/tmp/dist_batch.py", "content": _DIST_SCRIPT}})
    assert N.main() == 0
    assert "template_sweep" not in capsys.readouterr().out


# claudemd_variance compares sections across EVERY CLAUDE.md in a tree. A recursive grep that
# merely names CLAUDE.md as one of its paths is a content search in a few files (the reported
# false positive: a grep for a retired path over `CLAUDE.md docs README.md`), and the tool has
# nothing to offer it. Quoted arguments are masked before the rules run, so only an unquoted name
# is visible either way.
@pytest.mark.parametrize("command", [
    "find . -name CLAUDE.md -not -path './.git/*' -exec awk '/^## /' {} +",
    "grep -rh '^## ' --include=CLAUDE.md . | sort | uniq -c | sort -rn",
    "find /path/to/tree -name CLAUDE.md -print | sort",
    "find . -iname CLAUDE.md -exec md5sum {} +",
])
def test_claudemd_variance_fires_on_a_walk_over_every_claude_md(command):
    assert _bash(command) == "claudemd_variance"


@pytest.mark.parametrize("command", [
    "grep -rn 'old/retired/path' CLAUDE.md docs README.md",
    "grep -rln 'EXECUTION-USER-REVIEW' plugins CLAUDE.md docs",
    "grep -rn pattern CLAUDE.local.md CLAUDE.md",
])
def test_claudemd_variance_stays_quiet_on_a_grep_naming_claude_md_as_a_path(command):
    assert _bash(command) != "claudemd_variance"


# ---- a hand-written one-shot SYSTEM scheduled-task launcher: wintask's chore --------------------

_SYSTEM_LAUNCH = """$action = New-ScheduledTaskAction -Execute 'pwsh.exe' -Argument 'x.ps1'
$principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount
Register-ScheduledTask -TaskName 'OneShot' -Action $action -Principal $principal -Force
Start-ScheduledTask -TaskName 'OneShot'
"""


@pytest.mark.parametrize("text", [
    _SYSTEM_LAUNCH,
    _SYSTEM_LAUNCH.replace("'S-1-5-18'", "'NT AUTHORITY\\\\SYSTEM'"),
])
@pytest.mark.parametrize("tool_name", ["Write", "Bash"])
def test_a_hand_written_system_task_launch_points_at_wintask(text, tool_name):
    hit = N.match_tool(text, tool_name)
    assert hit is not None and hit[0] == "wintask", hit


@pytest.mark.parametrize("text", [
    # a trigger makes it a scheduled or recurring job, not a one-shot run
    _SYSTEM_LAUNCH.replace("Register-",
                           "$t = New-ScheduledTaskTrigger -Daily -At '06:00'\nRegister-"),
    # registered but never started here
    _SYSTEM_LAUNCH.replace("Start-ScheduledTask -TaskName 'OneShot'\n", ""),
    # not a SYSTEM task
    _SYSTEM_LAUNCH.replace("'S-1-5-18'", "'srv'"),
    # a launch through the jig names it
    _SYSTEM_LAUNCH + "# superseded by wintask\n",
])
def test_other_scheduled_task_text_is_not_the_wintask_chore(text):
    hit = N.match_tool(text, "Write")
    assert hit is None or hit[0] != "wintask", hit


def test_main_nudges_a_system_task_launch_when_wintask_is_installed(home, monkeypatch, capsys):
    _with_tool(home, "wintask")
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "wt1",
                        "tool_input": {"file_path": "/tmp/launch.ps1", "content": _SYSTEM_LAUNCH}})
    assert N.main() == 0
    assert "wintask" in capsys.readouterr().out


def test_main_is_silent_on_a_system_task_launch_without_wintask(home, monkeypatch, capsys):
    _feed(monkeypatch, {"tool_name": "Write", "session_id": "wt2",
                        "tool_input": {"file_path": "/tmp/launch.ps1", "content": _SYSTEM_LAUNCH}})
    assert N.main() == 0
    assert "wintask" not in capsys.readouterr().out
