"""Tests for reformat-md-tables.py (auto-realign markdown tables on edit, Mode A).

Drives main() with a PostToolUse event JSON on stdin pointing at a temp file. Uses the real
reformat_tables.py shipped in the docs-md-table-formatting skill (resolved via the hook's own location).
All content is ASCII.
"""

import io
import json
import os
import subprocess
import sys
import time

import pytest
import reformat_md_tables as H
from hook_registrations import registrations

MISALIGNED = "# t\n\n| A | Bee |\n|---|---|\n| x | y |\n| longer | z |\n"


def run(monkeypatch, path):
    # Resolve the reformat script against THIS repo (the hook's own location), not the ambient
    # CLAUDE_PLUGIN_ROOT (which during a commit points at the installed plugin cache - a different,
    # possibly older version that may not have the docs-md-table-formatting skill dir).
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_input": {"file_path": str(path)}})))
    return H.main()


def test_realigns_markdown_table_and_is_idempotent(tmp_path, monkeypatch):
    f = tmp_path / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")
    assert run(monkeypatch, f) == 0
    out1 = f.read_text(encoding="utf-8")
    assert out1 != MISALIGNED            # it actually reformatted
    assert "| longer | z   |" in out1    # padded to the widest cell per column
    assert run(monkeypatch, f) == 0
    assert f.read_text(encoding="utf-8") == out1  # idempotent (no oscillation)


def test_skips_non_markdown(tmp_path, monkeypatch):
    f = tmp_path / "code.py"
    original = "x = 1  |  y = 2\n"
    f.write_text(original, encoding="utf-8")
    assert run(monkeypatch, f) == 0
    assert f.read_text(encoding="utf-8") == original


def test_markdown_without_tables_unchanged(tmp_path, monkeypatch):
    f = tmp_path / "plain.md"
    original = "# Title\n\nJust prose, no tables here.\n"
    f.write_text(original, encoding="utf-8")
    assert run(monkeypatch, f) == 0
    assert f.read_text(encoding="utf-8") == original


def test_missing_file_returns_zero(tmp_path, monkeypatch):
    assert run(monkeypatch, tmp_path / "nope.md") == 0


def test_missing_file_path_returns_zero(monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_input": {}})))
    assert H.main() == 0


def test_malformed_stdin_returns_zero(monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert H.main() == 0


def run_bash(monkeypatch, cwd, command="cat > doc.md", tool_name="Bash"):
    """Drive main() with a Bash event, which declares no file_path at all."""
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    event = {"tool_name": tool_name, "cwd": str(cwd), "tool_input": {"command": command}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    return H.main()


@pytest.mark.parametrize("tool_name", ["Bash", "PowerShell", "Monitor"])
def test_every_command_carrying_tool_the_matcher_admits_is_realigned(tmp_path, monkeypatch, tool_name):
    """hooks.json registers this hook for Bash|PowerShell|Monitor, and all three carry a command.

    Monitor was added to that matcher for the sibling hook in the same group, and this one kept
    testing the tool NAME against the two shell tools - so it fired on a Monitor event and did
    nothing, a registration wider than the behaviour. The scan never parses the command, so
    carrying one is the whole requirement.
    """
    f = tmp_path / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path, tool_name=tool_name) == 0

    assert "| longer | z   |" in f.read_text(encoding="utf-8"), tool_name


@pytest.mark.parametrize("stem", ["reformat-md-tables", "tell-sweep"])
def test_a_file_hook_that_never_reads_notebook_path_is_not_registered_for_notebookedit(stem):
    """Neither hook reads `notebook_path`, so a NotebookEdit registration only spawned a no-op.

    Both docstrings used to admit it ("the registration is a no-op for that tool"), and every
    notebook edit still paid two interpreter starts for nothing. The PostToolUse group is split so
    these two run for Write|Edit|MultiEdit only; the hooks that DO read `notebook_path`
    (validate-structured-files, touched-paths) keep NotebookEdit. Control: they still have it.
    """
    def tools_for(name):
        found = set()
        for reg in registrations():
            if reg.event == "PostToolUse" and reg.script == name + ".py":
                found |= reg.tools
        return found

    assert {"Write", "Edit", "MultiEdit"} <= tools_for(stem)
    assert "NotebookEdit" not in tools_for(stem)
    assert "NotebookEdit" in tools_for("validate-structured-files")
    assert "NotebookEdit" in tools_for("touched-paths")


def test_an_event_carrying_no_command_is_left_alone(tmp_path, monkeypatch):
    """Control: the widening keys on the command, so an event without one still does nothing."""
    f = tmp_path / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    event = {"tool_name": "Monitor", "cwd": str(tmp_path), "tool_input": {"shellCommand": "cat > doc.md"}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))

    assert H.main() == 0

    assert f.read_text(encoding="utf-8") == MISALIGNED


def test_rewrites_the_tree_ignores_a_git_verb_appearing_as_data():
    """A heredoc that DOCUMENTS `git merge` must not disable the path-guessing fallback.

    The predicate matched the subcommand anywhere in the raw command, so writing a doc whose body
    explains how to recover from a merge turned the fallback off for that very write, and the
    table it wrote shipped misaligned. The last assertion is the control: a real tree-writing git
    call must still be detected, or this test would pass against a predicate that never fires.
    """
    assert not H._rewrites_the_tree("cat > doc.md <<'EOF'\nrecover with `git merge --abort`\nEOF")
    assert not H._rewrites_the_tree("git log --oneline  # after the rebase")
    assert H._rewrites_the_tree("git merge --no-ff topic")  # control: a real merge still matches


@pytest.mark.xfail(
    reason="KNOWN GAP: heredoc bodies are stripped, so a script written and run by one command "
           "is not seen. Not stripping reinstates the prose false positive above, because a "
           "quoted delimiter makes backticks literal while the segment walk reads them as a "
           "command substitution. Needs write-vs-execute ordering, open against gated-prep-nudge.",
    strict=True,
)
def test_rewrites_the_tree_sees_a_git_write_in_a_script_this_command_then_runs():
    """Records the residual measured on the corpus: 8 of the 360 firings the walk removes.

    Kept as a failing expectation rather than deleted, because the cost of the miss is concrete -
    the hook restyles files git itself just wrote, which is how a re-cut merge once aborted with
    "your local changes would be overwritten".
    """
    written_then_run = "cat > recut.sh <<'SHEOF'\ngit merge --no-ff origin/topic\nSHEOF\nbash recut.sh"
    assert H._rewrites_the_tree(written_then_run)


def test_a_git_command_that_rewrites_the_tree_is_skipped(tmp_path, monkeypatch):
    """Verify markdown restamped by a git operation is left alone.

    checkout, merge, rebase and friends rewrite tracked files wholesale, so every
    markdown they touch looks just-written to an mtime scan. Reformatting there is
    never what the operator asked for, and doing it MID-OPERATION is destructive:
    a `git merge` mid-sequence aborted with "your local changes would be
    overwritten" because the hook had modified the very files the next merge
    needed, leaving a half-assembled branch.
    """
    for command in (
        "git merge --no-ff --no-edit origin/topic",
        "git checkout -B integration upstream/main",
        "cd /repo && git rebase --onto main base",
        "git -C /repo pull --ff-only",
    ):
        f = tmp_path / "doc.md"
        f.write_text(MISALIGNED, encoding="utf-8")
        assert run_bash(monkeypatch, tmp_path, command=command) == 0
        assert f.read_text(encoding="utf-8") == MISALIGNED, command


def _isolate_home(tmp_path, monkeypatch):
    """The git-rewrite marker lives under Path.home(); isolate it so a test run never reads or
    writes the real machine's ~/.claude/self-improve-audit."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))


def test_a_git_rewrite_is_not_reformatted_by_the_next_unrelated_bash_call(tmp_path, monkeypatch):
    """The gap: `_rewrites_the_tree` only protects the SAME event's own scan. A git checkout
    restamps the file's mtime, and the NEXT, unrelated, non-git Bash call within the 120 s window
    re-scans by mtime with no memory of the git event, so it reformats a file it never wrote -
    measured on a mirrored SKILL.md, where the mirror gate then blocked the commit.
    """
    _isolate_home(tmp_path, monkeypatch)
    cwd = tmp_path / "repo"
    cwd.mkdir()
    f = cwd / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, cwd, command="git checkout -B x origin/main") == 0
    assert f.read_text(encoding="utf-8") == MISALIGNED  # the git event itself: already covered

    assert run_bash(monkeypatch, cwd, command="true") == 0  # unrelated, non-git, same window

    assert f.read_text(encoding="utf-8") == MISALIGNED, (
        "the next unrelated Bash call must not reformat a file git just restamped")


def test_a_git_rewrite_marker_does_not_leak_across_a_different_cwd(tmp_path, monkeypatch):
    """The marker is keyed per cwd: a git rewrite in one project must not suppress a genuine
    table write in an unrelated one running in the same window."""
    _isolate_home(tmp_path, monkeypatch)
    other = tmp_path / "other"
    other.mkdir()
    mine = tmp_path / "mine"
    mine.mkdir()

    assert run_bash(monkeypatch, other, command="git checkout -B x origin/main") == 0

    f = mine / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")
    assert run_bash(monkeypatch, mine, command="true") == 0

    assert "| longer | z   |" in f.read_text(encoding="utf-8")


def test_a_read_only_git_command_still_realigns(tmp_path, monkeypatch):
    """Verify the skip is scoped to git commands that WRITE the working tree.

    `git log`/`status`/`diff` change nothing, so a markdown file written beside
    them in the same command is the operator's, and skipping it would quietly
    give back the gap the Bash fallback exists to close.
    """
    f = tmp_path / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path, command="git log --oneline -1 > doc.md") == 0

    assert "| longer | z   |" in f.read_text(encoding="utf-8")


def test_a_table_written_by_bash_is_realigned(tmp_path, monkeypatch):
    """Verify the formatter reaches markdown a shell command wrote.

    Write and Edit announce their target; Bash does not. A heredoc, a `python3 -`
    script or `sed -i` therefore slipped past the formatter entirely, which is how
    a misaligned table shipped from a session that never called Write.
    """
    f = tmp_path / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path) == 0

    out = f.read_text(encoding="utf-8")
    assert out != MISALIGNED
    assert "| longer | z   |" in out


def test_bash_reaches_a_nested_file_it_was_not_told_about(tmp_path, monkeypatch):
    """Verify the path is found by what changed, not by parsing the command.

    A command can build its target at runtime, so the command text is not a
    reliable source for the path.
    """
    nested = tmp_path / "docs" / "deep"
    nested.mkdir(parents=True)
    f = nested / "ref.md"
    f.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path, command="python3 - <<'EOF'") == 0

    assert "| longer | z   |" in f.read_text(encoding="utf-8")


def test_bash_ignores_vendored_trees(tmp_path, monkeypatch):
    """Verify a virtualenv or node_modules is never rewritten."""
    vendored = tmp_path / ".venv" / "pkg"
    vendored.mkdir(parents=True)
    f = vendored / "README.md"
    f.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path) == 0

    assert f.read_text(encoding="utf-8") == MISALIGNED


@pytest.mark.parametrize("venv", [".venv-3.12", ".venv-win", ".venv-bmk", "env-with-pyvenv-cfg"])
def test_the_scan_never_enters_a_suffixed_or_renamed_virtualenv(tmp_path, venv):
    # The walk runs after EVERY shell command, so a vendored tree it enters costs its whole size
    # on each call: an exact-name ".venv" skip walked every site-packages dir of .venv-3.11 to
    # .venv-3.15 (6602 dirs against 927 measured), and restyled a fresh README found inside one.
    root = tmp_path / venv
    if venv.startswith("env-"):
        root.mkdir()
        (root / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    site = root / "lib" / "python3.12" / "site-packages" / "pkg"
    site.mkdir(parents=True)
    (site / "README.md").write_text(MISALIGNED, encoding="utf-8")
    ours = tmp_path / "ours.md"
    ours.write_text(MISALIGNED, encoding="utf-8")
    assert _scan(tmp_path) == [str(ours)]


def test_bash_never_rewrites_a_nested_repository(tmp_path, monkeypatch):
    """Verify markdown belonging to a DIFFERENT repo checked out under cwd is left alone.

    A vendored upstream checkout is someone else's source. The Bash fallback finds
    files by mtime, and a plain `git checkout` or `git merge` in that checkout
    restamps every file it touches, so the fallback read hundreds of upstream docs
    as "just written" and realigned the ones whose tables were not in our house
    style. Measured 2026-08-07: seven docs in a vendored microsoft/openvmm mirror
    sat modified with alignment-only churn until a fast-forward refused to run.
    """
    (tmp_path / ".git").mkdir()  # cwd is itself a repo, which must stay in scope
    ours = tmp_path / "ours.md"
    ours.write_text(MISALIGNED, encoding="utf-8")

    vendored = tmp_path / "public" / "openvmm"
    (vendored / ".git").mkdir(parents=True)
    (vendored / "Guide").mkdir()
    theirs = vendored / "Guide" / "cli.md"
    theirs.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path) == 0

    assert theirs.read_text(encoding="utf-8") == MISALIGNED  # their repo, untouched
    assert "| longer | z   |" in ours.read_text(encoding="utf-8")  # ours still realigned


def test_bash_leaves_untouched_markdown_alone(tmp_path, monkeypatch):
    """Verify only files changed inside the window are considered."""

    f = tmp_path / "old.md"
    f.write_text(MISALIGNED, encoding="utf-8")
    stale = time.time() - (H._BASH_WINDOW_SECONDS + 60)
    os.utime(f, (stale, stale))

    assert run_bash(monkeypatch, tmp_path) == 0

    assert f.read_text(encoding="utf-8") == MISALIGNED


def test_bash_with_no_cwd_returns_zero(monkeypatch):
    """Verify a malformed Bash event never wedges the turn."""
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_name": "Bash", "cwd": "/nonexistent-xyz"})))
    assert H.main() == 0


# ---- one bad target must not cost the others ---------------------------------------------------

def test_an_unreadable_markdown_file_does_not_stop_the_next_target(tmp_path, monkeypatch):
    """`return 0` inside the target loop meant one non-UTF-8 file cancelled the reformat of every
    file after it. The bad file sits at the top so the walk reaches it before the good one."""
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\xff\xfe| a | b |\n")
    sub = tmp_path / "sub"
    sub.mkdir()
    good = sub / "good.md"
    good.write_text(MISALIGNED, encoding="utf-8")

    assert run_bash(monkeypatch, tmp_path) == 0

    assert "| longer | z   |" in good.read_text(encoding="utf-8")
    assert bad.read_bytes() == b"\xff\xfe| a | b |\n"


def test_a_missing_reformat_script_is_still_the_one_early_return(tmp_path, monkeypatch):
    """The control: when the formatter itself cannot be imported there is nothing to do per file,
    so giving up at once is right and the file is left as it was."""
    f = tmp_path / "doc.md"
    f.write_text(MISALIGNED, encoding="utf-8")
    event = {"tool_name": "Bash", "cwd": str(tmp_path), "tool_input": {"command": "cat > doc.md"}}
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(tmp_path / "no-plugin-here"))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))

    assert H.main() == 0

    assert f.read_text(encoding="utf-8") == MISALIGNED


# ---- the scan's bounds -------------------------------------------------------------------------

def _scan(tmp_path):
    event = {"tool_name": "Bash", "cwd": str(tmp_path), "tool_input": {"command": "true"}}
    return H._markdown_paths_from_a_command(event)


def test_the_scan_stops_at_the_file_cap(tmp_path):
    """Both breaks: the per-file one inside a directory, and the per-directory one that stops the
    walk from descending once the cap is reached."""
    for i in range(H._BASH_FILE_CAP + 1):
        (tmp_path / f"f{i:03d}.md").write_text("x\n", encoding="utf-8")
    later = tmp_path / "zz-later"
    later.mkdir()
    (later / "late.md").write_text("x\n", encoding="utf-8")

    found = _scan(tmp_path)

    assert len(found) == H._BASH_FILE_CAP
    assert str(later / "late.md") not in found


def test_a_file_that_cannot_be_stat_ed_is_skipped(tmp_path):
    """A dangling symlink named like markdown makes stat() raise; the scan must step over it and
    keep the real file beside it."""
    real = tmp_path / "real.md"
    real.write_text("x\n", encoding="utf-8")
    try:
        (tmp_path / "dangling.md").symlink_to(tmp_path / "gone.md")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create a symlink unprivileged")

    found = _scan(tmp_path)

    assert found == [str(real)]


def test_the_scan_lists_only_markdown(tmp_path):
    (tmp_path / "notes.txt").write_text("x\n", encoding="utf-8")
    (tmp_path / "doc.md").write_text("x\n", encoding="utf-8")
    assert _scan(tmp_path) == [str(tmp_path / "doc.md")]


def test_the_scan_of_a_cwd_that_does_not_exist_is_empty(tmp_path):
    assert _scan(tmp_path / "gone") == []


# --- an UPSTREAM checkout the cwd itself belongs to (contrib #95) --------------------------------

_GIT_SCOPE_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_CONFIG")


def _git(*args):
    import subprocess

    env = {k: v for k, v in os.environ.items() if k not in _GIT_SCOPE_VARS}
    subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8", env=env)


def _repo(path, *, opted_out):
    """A git checkout holding a misaligned doc; `opted_out` sets the per-checkout knob."""
    path.mkdir(parents=True, exist_ok=True)
    _git("init", "-q", str(path))
    if opted_out:
        _git("-C", str(path), "config", "bitranox.reformatMdTables", "false")
    doc = path / "Guide" / "doc.md"
    doc.parent.mkdir()
    doc.write_bytes(MISALIGNED.encode("utf-8"))
    return doc


@pytest.mark.parametrize("opted_out", [True, False])
def test_a_write_inside_an_opted_out_checkout_is_left_alone(tmp_path, monkeypatch, opted_out):
    """The Write/Edit path: a doc of a checkout whose own git config says `false` is never restyled.

    The nested-repo prune only covers a checkout BELOW the working directory. A session started
    INSIDE an upstream mirror (a vendored openvmm, say) owns no style there, yet every edit to its
    docs was realigned, and that alignment churn diverges from upstream. Control: the same repo
    without the knob is still realigned, so the knob is what decides.
    """
    doc = _repo(tmp_path / "upstream", opted_out=opted_out)

    assert run(monkeypatch, doc) == 0

    changed = doc.read_bytes().decode("utf-8") != MISALIGNED
    assert changed is (not opted_out)


@pytest.mark.parametrize("opted_out", [True, False])
def test_a_command_run_inside_an_opted_out_checkout_restyles_nothing(tmp_path, monkeypatch, opted_out):
    """The Bash path: the cwd's own checkout opted out, so the mtime scan reports nothing."""
    doc = _repo(tmp_path / "upstream", opted_out=opted_out)

    assert run_bash(monkeypatch, tmp_path / "upstream") == 0

    changed = doc.read_bytes().decode("utf-8") != MISALIGNED
    assert changed is (not opted_out)


@pytest.mark.parametrize("value,opted_out", [("false", True), ("no", True), ("off", True), ("0", True),
                                             ("true", False), ("yes", False)])
def test_the_knob_reads_every_spelling_git_calls_a_boolean(tmp_path, value, opted_out):
    repo = tmp_path / "r"
    _repo(repo, opted_out=False)
    _git("-C", str(repo), "config", "bitranox.reformatMdTables", value)
    assert H.opted_out(repo) is opted_out


def test_a_directory_outside_any_checkout_is_not_opted_out(tmp_path):
    """No repo, no knob: the formatter keeps working on loose files."""
    assert H.opted_out(tmp_path) is False


# --- which trees the Bash scan enters --------------------------------------------------------------
#
# The scan runs after EVERY shell command. Walking a cwd that held dozens of build trees read
# gigabytes of directory metadata for minutes per call, so inside a checkout git lists the
# candidates (honouring every ignore file) and outside one the walk skips cache, dependency and
# temp trees and stops at a time budget.

_SKIPPED_TREES = [".tox", "tmp", "node_modules", "pkg.egg-info", ".cache", "site-packages"]


def _fresh(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x\n", encoding="utf-8")
    return path


def test_a_gitignored_directory_is_not_scanned(tmp_path):
    _git("init", "-q", str(tmp_path))
    (tmp_path / ".gitignore").write_text("ignored/\n", encoding="utf-8")
    _fresh(tmp_path / "ignored" / "x.md")
    ours = _fresh(tmp_path / "ours.md")

    assert _scan(tmp_path) == [str(ours)]


@pytest.mark.parametrize("in_a_checkout", [True, False])
@pytest.mark.parametrize("tree", _SKIPPED_TREES)
def test_a_cache_or_temp_tree_is_skipped_even_when_nothing_ignores_it(tmp_path, tree, in_a_checkout):
    if in_a_checkout:
        _git("init", "-q", str(tmp_path))
    _fresh(tmp_path / "sub" / tree / "deep" / "README.md")
    ours = _fresh(tmp_path / "sub" / "ours.md")

    assert _scan(tmp_path) == [str(ours)]


def test_a_tracked_doc_inside_a_skipped_tree_is_not_listed(tmp_path):
    """`--exclude` shapes only git's untracked listing; a TRACKED file under a skipped dir is
    dropped by the scan itself."""
    _git("init", "-q", str(tmp_path))
    vendored = _fresh(tmp_path / "node_modules" / "pkg" / "README.md")
    _git("-C", str(tmp_path), "add", "-f", str(vendored))
    ours = _fresh(tmp_path / "ours.md")

    assert _scan(tmp_path) == [str(ours)]


def test_a_directory_tagged_as_a_cache_is_not_walked(tmp_path):
    """CACHEDIR.TAG marks Cargo's target/ and most build caches, whatever the directory is called."""
    _fresh(tmp_path / "wt-x-target" / "CACHEDIR.TAG")
    _fresh(tmp_path / "wt-x-target" / "debug" / "build" / "notes.md")
    ours = _fresh(tmp_path / "ours.md")

    assert _scan(tmp_path) == [str(ours)]


def _commit(repo):
    _git("-C", str(repo), "add", "-A")
    _git("-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "x")


def test_a_doc_git_checked_out_into_a_new_worktree_is_left_alone(tmp_path):
    """`git worktree add` stamps every doc with the current time and runs from ANOTHER directory,
    so no record of git commands kept for the new tree knows about it."""
    repo = tmp_path / "repo"
    _git("init", "-q", str(repo))
    _fresh(repo / "docs" / "a.md")
    _commit(repo)
    _git("-C", str(repo), "worktree", "add", "-q", str(tmp_path / "wt"), "-b", "topic")
    ours = tmp_path / "wt" / "docs" / "ours.md"

    assert _scan(tmp_path / "wt") == []
    _fresh(ours)
    assert _scan(tmp_path / "wt") == [str(ours)]


def test_a_doc_rewritten_with_the_committed_bytes_is_left_alone(tmp_path):
    """A gate that rewrites or touches a doc without changing it is not an author."""
    _git("init", "-q", str(tmp_path))
    doc = _fresh(tmp_path / "a.md")
    _commit(tmp_path)
    before = (tmp_path / ".git" / "index").read_bytes()
    os.utime(doc, (time.time() - 5, time.time() - 5))

    assert _scan(tmp_path) == []
    # The scan runs after every command, so it must not rewrite the index either.
    assert (tmp_path / ".git" / "index").read_bytes() == before


def test_a_doc_checked_out_with_crlf_is_left_alone(tmp_path):
    """core.autocrlf writes CRLF where the commit holds LF."""
    _git("init", "-q", str(tmp_path))
    doc = _fresh(tmp_path / "a.md")
    _commit(tmp_path)
    doc.write_bytes(b"x\r\n")
    assert _scan(tmp_path) == []
    doc.write_bytes(b"y\r\n")
    assert _scan(tmp_path) == [str(doc)]


def test_a_committed_doc_with_an_upper_case_suffix_is_left_alone(tmp_path):
    _git("init", "-q", str(tmp_path))
    _fresh(tmp_path / "README.MD")
    _commit(tmp_path)

    assert _scan(tmp_path) == []


def test_an_inherited_git_dir_does_not_answer_for_another_checkout(tmp_path, monkeypatch):
    """git exports GIT_DIR to its own hooks, and a session started from one inherits it."""
    here, other = tmp_path / "here", tmp_path / "other"
    for repo in (here, other):
        _git("init", "-q", str(repo))
        _fresh(repo / "a.md")
        _commit(repo)
    new = _fresh(here / "new.md")
    _git("-C", str(here), "add", "new.md")
    (here / ".gitignore").write_text("new.md\n", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))

    assert _scan(here) == [str(new)]


def test_a_committed_doc_is_recognised_in_a_sha256_repository(tmp_path):
    _git("init", "-q", "--object-format=sha256", str(tmp_path))
    _fresh(tmp_path / "a.md")
    _commit(tmp_path)

    assert _scan(tmp_path) == []


@pytest.mark.skipif(os.name == "nt", reason="creating a symlink needs a privilege on Windows")
def test_a_tracked_symlink_is_not_a_second_way_to_a_committed_doc(tmp_path):
    _git("init", "-q", str(tmp_path))
    _fresh(tmp_path / "a.md")
    (tmp_path / "link.md").symlink_to("a.md")
    _commit(tmp_path)

    assert _scan(tmp_path) == []


@pytest.mark.skipif(os.name == "nt", reason="a shebang stand-in for the filter needs a POSIX shell")
def test_a_checkout_s_clean_filter_is_never_run_by_the_scan(tmp_path):
    """filter.<name>.clean in a checkout's own config names a program that `git status` starts."""
    repo = tmp_path / "repo"
    _git("init", "-q", str(repo))
    (repo / ".gitattributes").write_text("*.md filter=planted\n", encoding="utf-8")
    doc = _fresh(repo / "a.md")
    _commit(repo)
    marker = tmp_path / "filter-ran"
    program = tmp_path / "filter.sh"
    program.write_text(f"#!/bin/sh\ntouch '{marker}'\ncat\n", encoding="utf-8")
    program.chmod(0o755)
    _git("-C", str(repo), "config", "filter.planted.clean", str(program))
    doc.write_text("y\n", encoding="utf-8")

    assert _scan(repo) == [str(doc)]
    assert not marker.exists()
    _git("-C", str(repo), "status")
    assert marker.exists(), "the planted filter must be able to run, or this proves nothing"


@pytest.mark.skipif(os.name == "nt", reason="a shebang stand-in for upload-pack needs a POSIX shell")
@pytest.mark.parametrize("too_old", ["GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL", ""])
def test_a_partial_clone_is_never_fetched_into_by_the_scan(tmp_path, monkeypatch, too_old):
    """remote.<name>.uploadpack in a checkout's own config names a program a lazy fetch starts.

    Each guard is also switched off alone, since the older gits know only the second.
    """
    source, clone = tmp_path / "source", tmp_path / "clone"
    _git("init", "-q", str(source))
    _fresh(source / "a.md")
    _commit(source)
    _git("-C", str(source), "config", "uploadpack.allowFilter", "true")
    _git("clone", "-q", "--no-checkout", "--filter=tree:0", source.as_uri(), str(clone))
    marker = tmp_path / "fetched"
    program = tmp_path / "upload-pack.sh"
    program.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
    program.chmod(0o755)
    _git("-C", str(clone), "config", "remote.origin.uploadpack", str(program))
    _fresh(clone / "a.md")
    run = subprocess.run

    def without_one_guard(*args, **kwargs):
        if kwargs.get("env"):
            kwargs["env"].pop(too_old, None)
        return run(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", without_one_guard)

    assert _scan(clone) == []
    assert not marker.exists()
    run(["git", "-C", str(clone), "ls-tree", "-r", "HEAD"], capture_output=True, check=False)
    assert marker.exists(), "the lazy fetch must be able to run the program, or this proves nothing"


def test_a_committed_doc_is_found_once_edited_staged_or_not_and_from_a_subdirectory(tmp_path):
    _git("init", "-q", str(tmp_path))
    edited, staged = _fresh(tmp_path / "docs" / "edited.md"), _fresh(tmp_path / "docs" / "staged.md")
    _fresh(tmp_path / "docs" / "same.md")
    _fresh(tmp_path / "other.md")
    _commit(tmp_path)
    for doc in (edited, staged, tmp_path / "other.md"):
        doc.write_text("y\n", encoding="utf-8")
    _git("-C", str(tmp_path), "add", str(staged))

    assert sorted(_scan(tmp_path / "docs")) == sorted([str(edited), str(staged)])


def test_a_staged_new_doc_is_found_in_a_checkout_with_history(tmp_path):
    _git("init", "-q", str(tmp_path))
    _fresh(tmp_path / "old.md")
    _commit(tmp_path)
    staged = _fresh(tmp_path / "new.md")
    _git("-C", str(tmp_path), "add", str(staged))

    assert _scan(tmp_path) == [str(staged)]


def test_a_renamed_doc_does_not_drag_an_unrelated_one_in(tmp_path):
    """The new name is not in the last commit, so it counts as written; its neighbour does not."""
    _git("init", "-q", str(tmp_path))
    (tmp_path / "abcother.md").write_text("a doc long enough to be seen as renamed\n", encoding="utf-8")
    _fresh(tmp_path / "other.md")
    _commit(tmp_path)
    _git("-C", str(tmp_path), "mv", "abcother.md", "new.md")

    assert _scan(tmp_path) == [str(tmp_path / "new.md")]


def test_staged_docs_are_found_before_the_first_commit(tmp_path):
    """Without a HEAD every staged doc differs from it."""
    _git("init", "-q", str(tmp_path))
    tracked = _fresh(tmp_path / "docs" / "tracked.md")
    staged = _fresh(tmp_path / "docs" / "staged.md")
    _git("-C", str(tmp_path), "add", str(tracked), str(staged))

    assert sorted(_scan(tmp_path)) == sorted([str(staged), str(tracked)])


def test_an_untracked_nested_repository_under_a_checkout_is_not_listed(tmp_path):
    _git("init", "-q", str(tmp_path))
    vendored = tmp_path / "vendor" / "upstream"
    _git("init", "-q", str(vendored))
    _fresh(vendored / "doc.md")
    ours = _fresh(tmp_path / "ours.md")

    assert _scan(tmp_path) == [str(ours)]


def test_the_scan_of_a_subdirectory_of_a_checkout_stays_in_that_subdirectory(tmp_path):
    _git("init", "-q", str(tmp_path))
    _fresh(tmp_path / "other.md")
    ours = _fresh(tmp_path / "sub" / "ours.md")

    assert _scan(tmp_path / "sub") == [str(ours)]


def test_a_global_opt_out_switches_the_scan_off_outside_any_checkout(tmp_path, monkeypatch):
    config = tmp_path / "gitconfig"
    config.write_text("[bitranox]\n\treformatMdTables = false\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    work = tmp_path / "loose"
    _fresh(work / "doc.md")

    assert _scan(work) == []


def test_the_walk_stops_when_its_budget_runs_out(tmp_path):

    _fresh(tmp_path / "a" / "doc.md")

    started = time.monotonic()
    assert list(H._walked_markdown(tmp_path, budget=0)) == []
    assert time.monotonic() - started < 0.5
    assert list(H._walked_markdown(tmp_path, budget=5)) == [tmp_path / "a" / "doc.md"]


def _fake_git(tmp_path, monkeypatch, body):
    """Put a `git` that runs `body` first on PATH (POSIX only: a shebang script)."""

    if os.name == "nt":
        pytest.skip("a shebang stand-in for git needs a POSIX shell")
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    fake = bindir / "git"
    fake.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))


def test_a_git_failure_inside_a_checkout_restyles_nothing_and_does_not_walk(tmp_path, monkeypatch):
    work = tmp_path / "work"
    _fresh(work / "doc.md")
    _fake_git(tmp_path, monkeypatch, "exit 1")

    assert _scan(work) == []


def test_a_commit_git_cannot_list_restyles_nothing(tmp_path, monkeypatch):
    work = tmp_path / "work"
    _fresh(work / "doc.md")
    _fake_git(tmp_path, monkeypatch, """case "$*" in *ls-files*) printf 'doc.md\\0';; *ls-tree*) exit 1;; esac""")

    assert _scan(work) == []


def test_without_git_the_walk_still_finds_the_doc(tmp_path, monkeypatch):
    work = tmp_path / "work"
    doc = _fresh(work / "doc.md")
    monkeypatch.setenv("PATH", str(tmp_path / "no-such-bin"))

    assert _scan(work) == [str(doc)]


def test_a_checkout_s_fsmonitor_program_is_never_run_by_the_scan(tmp_path):
    """core.fsmonitor in a checkout's own config names a program; the scan lists files after every
    shell command, so it must not start whatever that config names."""

    if os.name == "nt":
        pytest.skip("a shebang stand-in for the fsmonitor program needs a POSIX shell")
    repo = tmp_path / "repo"
    _git("init", "-q", str(repo))
    _fresh(repo / "old.md")
    _commit(repo)
    marker = tmp_path / "fsmonitor-ran"
    program = tmp_path / "fsmonitor.sh"
    program.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
    program.chmod(0o755)
    _git("-C", str(repo), "config", "core.fsmonitor", str(program))
    ours = _fresh(repo / "ours.md")

    assert _scan(repo) == [str(ours)]
    assert not marker.exists()


# --- a command restyles only what differs from the last commit -----------------------------------

ALIGNED = "# t\n\n| A      | Bee |\n|--------|-----|\n| x      | y   |\n| longer | z   |\n"


def _committed(tmp_path, name="doc.md", content=MISALIGNED.encode(), config=()):
    """A checkout holding one committed document whose table is not aligned, freshly stamped."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", str(repo))
    for key, value in (("user.email", "t@example.invalid"), ("user.name", "t"), *config):
        _git("-C", str(repo), "config", key, value)
    doc = repo / name
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_bytes(content)
    _git("-C", str(repo), "add", "-A")
    _git("-C", str(repo), "commit", "-qm", "seed")
    return repo, doc


def test_a_committed_file_only_restamped_by_a_command_is_left_alone(tmp_path):
    """Driven as Claude Code runs it: the script itself, the event on stdin."""
    repo, doc = _committed(tmp_path)
    event = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": str(repo),
             "tool_input": {"command": "touch doc.md"}, "tool_response": {}}
    done = subprocess.run([sys.executable, H.__file__], input=json.dumps(event), text=True,
                          capture_output=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    assert doc.read_bytes() == MISALIGNED.encode()


def test_a_committed_file_a_command_changed_is_still_realigned(tmp_path, monkeypatch):
    repo, doc = _committed(tmp_path, content=b"# before\n")
    doc.write_bytes(MISALIGNED.encode())
    assert run_bash(monkeypatch, repo) == 0
    assert doc.read_text(encoding="utf-8") == ALIGNED


def test_a_new_file_beside_an_untouched_one_is_the_only_one_realigned(tmp_path, monkeypatch):
    repo, doc = _committed(tmp_path)
    new = repo / "new.md"
    new.write_bytes(MISALIGNED.encode())
    assert run_bash(monkeypatch, repo) == 0
    assert new.read_text(encoding="utf-8") == ALIGNED
    assert doc.read_bytes() == MISALIGNED.encode()


def test_an_untouched_file_is_left_alone_from_a_subdirectory_too(tmp_path, monkeypatch):
    repo, doc = _committed(tmp_path, name="docs/a b/dok\u00fcment.md")
    changed = repo / "docs" / "new.md"
    changed.write_bytes(MISALIGNED.encode())
    assert run_bash(monkeypatch, repo / "docs") == 0
    assert doc.read_bytes() == MISALIGNED.encode()
    assert changed.read_text(encoding="utf-8") == ALIGNED


def test_a_checkout_that_converts_line_endings_counts_as_untouched(tmp_path, monkeypatch):
    """Windows' core.autocrlf: the commit holds LF, the file on disk CRLF, and nobody edited it."""
    crlf = MISALIGNED.replace("\n", "\r\n").encode()
    repo, doc = _committed(tmp_path, content=crlf, config=(("core.autocrlf", "true"),))
    assert run_bash(monkeypatch, repo) == 0
    assert doc.read_bytes() == crlf


def test_before_the_first_commit_every_file_is_new(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", str(repo))
    doc = repo / "doc.md"
    doc.write_bytes(MISALIGNED.encode())
    assert run_bash(monkeypatch, repo) == 0
    assert doc.read_text(encoding="utf-8") == ALIGNED


def test_untouched_files_do_not_use_up_the_file_cap(tmp_path, monkeypatch):
    """A copy that restamps a whole docs tree used to fill the cap before the edited file's turn."""
    repo, _ = _committed(tmp_path)
    for n in range(H._BASH_FILE_CAP + 5):
        (repo / f"a{n:03}.md").write_bytes(f"# {n}\n".encode() + MISALIGNED.encode())
    edited = repo / "zz.md"
    edited.write_bytes(b"# before\n")
    _git("-C", str(repo), "add", "-A")
    _git("-C", str(repo), "commit", "-qm", "more")
    edited.write_bytes(MISALIGNED.encode())
    assert run_bash(monkeypatch, repo) == 0
    assert edited.read_text(encoding="utf-8") == ALIGNED


def test_a_link_to_an_untouched_file_does_not_restyle_its_target(tmp_path, monkeypatch):
    repo, doc = _committed(tmp_path)
    try:
        (repo / "link.md").symlink_to("doc.md")
    except OSError:
        pytest.skip("this account may not create symlinks")
    assert run_bash(monkeypatch, repo) == 0
    assert doc.read_bytes() == MISALIGNED.encode()


def test_a_commit_git_cannot_list_in_time_restyles_nothing(tmp_path, monkeypatch):
    """Unknown is not "changed": the same answer the scan gives when git cannot list the files."""
    repo, doc = _committed(tmp_path)

    def slow_ls_tree(command, **kwargs):
        if "ls-tree" in command:
            raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))
        return real_run(command, **kwargs)

    real_run = subprocess.run
    monkeypatch.setattr(H.subprocess, "run", slow_ls_tree)
    assert run_bash(monkeypatch, repo) == 0
    assert doc.read_bytes() == MISALIGNED.encode()


def test_comparing_a_mass_restamp_stops_when_its_time_runs_out(tmp_path):
    repo, doc = _committed(tmp_path, content=b"# before\n")
    doc.write_bytes(MISALIGNED.encode())
    assert H._Committed(repo, budget=0).holds(doc) is True
    assert H._Committed(repo, budget=5).holds(doc) is False


def test_the_edit_tools_still_realign_a_file_equal_to_its_commit(tmp_path, monkeypatch):
    """Write and Edit name the file, so somebody did touch it: only the scan has to guess."""
    _, doc = _committed(tmp_path)
    assert run(monkeypatch, doc) == 0
    assert doc.read_text(encoding="utf-8") == ALIGNED


# --- a partial clone: listing files must not start the transport its config names ----------------


def _partial_clone(tmp_path, *, object_filter):
    """(clone, marker): a clone lacking objects, whose core.sshCommand is a program leaving `marker`."""
    import os

    if os.name == "nt":
        pytest.skip("a shebang stand-in for the transport program needs a POSIX shell")
    source, _ = _committed(tmp_path, name="docs/kept.md", config=(("uploadpack.allowFilter", "true"),))
    (source / "other").mkdir()
    (source / "other" / ".gitignore").write_text("*.log\n", encoding="utf-8")
    _git("-C", str(source), "add", "-A")
    _git("-C", str(source), "commit", "-qm", "more")
    clone = tmp_path / "clone"
    _git("clone", "-q", "--no-local", f"--filter={object_filter}", "--no-checkout",
         source.as_uri(), str(clone))
    if object_filter == "blob:none":
        _git("-C", str(clone), "sparse-checkout", "set", "--cone", "docs")
        _git("-C", str(clone), "checkout", "-q")
    marker = tmp_path / "transport-ran"
    program = tmp_path / "transport.sh"
    program.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
    program.chmod(0o755)
    _git("-C", str(clone), "config", "core.sshCommand", str(program))
    _git("-C", str(clone), "config", "remote.origin.url", "ssh://host.example/repo")
    return clone, marker


def _starts_the_transport(clone, marker, *command):
    """Whether plain git, with no guard, starts the program: without that a test proves nothing."""
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in (*_GIT_SCOPE_VARS, "GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL")}
    subprocess.run(["git", "-C", str(clone), *command], capture_output=True, env=env, check=False)
    ran = marker.exists()
    marker.unlink(missing_ok=True)
    return ran


def _git_that_ignores(tmp_path, monkeypatch, variable):
    """Put a git on PATH that does not know `variable`, as an older git does not."""
    import shutil

    real = shutil.which("git")
    bindir = tmp_path / "oldgit"
    bindir.mkdir()
    fake = bindir / "git"
    fake.write_text(f"#!/bin/sh\nunset {variable}\nexec '{real}' \"$@\"\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir), prepend=":")


def _run_as_a_process(cwd):
    """The hook as Claude Code runs it: the script itself, a Bash event on stdin."""
    event = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": str(cwd),
             "tool_input": {"command": "touch x"}, "tool_response": {}}
    done = subprocess.run([sys.executable, H.__file__], input=json.dumps(event), text=True,
                          capture_output=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("unknown", [None, "GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL"])
def test_a_commit_with_missing_trees_is_not_fetched_and_nothing_is_restyled(tmp_path, monkeypatch, unknown):
    """Either guard alone is enough, and a listing git could not give is unknown, not empty."""
    clone, marker = _partial_clone(tmp_path, object_filter="tree:0")
    assert _starts_the_transport(clone, marker, "ls-tree", "-r", "HEAD")
    if unknown:
        _git_that_ignores(tmp_path, monkeypatch, unknown)
    doc = clone / "docs" / "kept.md"
    doc.parent.mkdir()
    doc.write_bytes(MISALIGNED.encode())

    _run_as_a_process(clone)

    assert not marker.exists()
    assert doc.read_bytes() == MISALIGNED.encode()


@pytest.mark.parametrize("unknown", [None, "GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL"])
def test_a_missing_gitignore_is_not_fetched_by_the_file_listing(tmp_path, monkeypatch, unknown):
    """A sparse partial clone lacks the .gitignore of a directory it does not check out, and
    `ls-files --exclude-standard` asks for it once that directory exists on disk."""
    clone, marker = _partial_clone(tmp_path, object_filter="blob:none")
    (clone / "other").mkdir()
    (clone / "other" / "note.txt").write_text("x\n", encoding="utf-8")
    assert _starts_the_transport(clone, marker, "ls-files", "--others", "--exclude-standard")
    if unknown:
        _git_that_ignores(tmp_path, monkeypatch, unknown)
    kept = clone / "docs" / "kept.md"
    kept.write_bytes(MISALIGNED.encode())

    _run_as_a_process(clone)

    assert not marker.exists()
    assert kept.read_bytes() == MISALIGNED.encode()


def test_a_sparse_partial_clone_still_gets_its_new_table_realigned(tmp_path):
    clone, _ = _partial_clone(tmp_path, object_filter="blob:none")
    new = clone / "other" / "new.md"
    new.parent.mkdir()
    new.write_bytes(MISALIGNED.encode())

    _run_as_a_process(clone)

    assert new.read_text(encoding="utf-8") == ALIGNED


def test_every_git_call_of_the_hook_carries_both_guards(tmp_path, monkeypatch):
    """The config read too: no call is exempt because of what it is thought to read today."""
    import os
    import shutil

    if os.name == "nt":
        pytest.skip("a shebang stand-in for git needs a POSIX shell")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", str(repo))
    (repo / "doc.md").write_bytes(MISALIGNED.encode())
    real, calls = shutil.which("git"), tmp_path / "calls"
    bindir = tmp_path / "loggit"
    bindir.mkdir()
    fake = bindir / "git"
    fake.write_text(f"#!/bin/sh\necho \"${{GIT_NO_LAZY_FETCH-unset}},${{GIT_ALLOW_PROTOCOL-unset}} $*\" >> '{calls}'\n"
                    f"exec '{real}' \"$@\"\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir), prepend=":")

    _run_as_a_process(repo)

    logged = calls.read_text(encoding="utf-8").splitlines()
    for verb in ("config", "ls-files", "ls-tree", "symbolic-ref", "show-ref"):
        assert any(f" {verb} " in line for line in logged), (verb, logged)
    assert [line for line in logged if not line.startswith("1, ")] == []


@pytest.mark.parametrize("damage", ["tree object gone", "branch file unreadable"])
def test_a_damaged_commit_is_unknown_and_nothing_is_restyled(tmp_path, damage):
    """Git exits 128 for these and for a checkout without a commit alike; only the last is empty."""
    repo, doc = _committed(tmp_path)
    if damage == "tree object gone":
        tree = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", "HEAD^{tree}"],
                              capture_output=True, text=True, check=True).stdout.strip()
        gone = repo / ".git" / "objects" / tree[:2] / tree[2:]
        gone.chmod(0o644)
        gone.unlink()
    else:
        branch = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
        (repo / ".git" / branch).write_text("not an object id\n", encoding="utf-8")

    _run_as_a_process(repo)

    assert doc.read_bytes() == MISALIGNED.encode()


def test_a_git_that_cannot_say_whether_the_branch_exists_restyles_nothing(tmp_path, monkeypatch):
    """A git without `show-ref --exists` exits 129 for the unknown option: not told, so not empty."""
    import shutil

    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", str(repo))
    doc = repo / "doc.md"
    doc.write_bytes(MISALIGNED.encode())
    real = shutil.which("git")
    _fake_git(tmp_path, monkeypatch,
              f"case \"$*\" in *'show-ref --exists'*) exit 129;; esac\nexec '{real}' \"$@\"")

    _run_as_a_process(repo)

    assert doc.read_bytes() == MISALIGNED.encode()
