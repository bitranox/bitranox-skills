"""Tests for repo-gate.py (the pre-commit / CI gate).

The pure checks (tests-exist, json-valid, command detection, repo detection) are
exercised against synthetic trees in tmp_path. git-dependent checks (lf-endings,
version-bump) self-skip outside a git repo, which these synthetic trees rely on, so
they never produce spurious failures here. main() is driven with repo_root /
the gate's collaborators passed in (`RG.GateParts`, built by `_parts`) and the process sitting in
a real git repository (`_in_repo`), so no real pytest run, no real `claude` and no patch of the
gate's own internals is needed.

All content is ASCII.
"""

import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

import pytest

import repo_gate as RG
import skill_decisions as SD


# --------------------------------------------------------------------------
# Synthetic-tree helpers
# --------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _lf_git_eol_config(monkeypatch):
    """Pin git's eol conversion for every git run in this module, the gate's own included.

    write() puts LF bytes into the work tree, as a checkout with no eol conversion would, and
    several tests compare such a file with git's view of a commit (`git cat-file --filters`).
    That view follows the machine's config: LF under CI's core.autocrlf=false/core.eol=lf, but
    CRLF under Git for Windows' default core.autocrlf=true, so the same test passed on the runner
    and failed on a stock Windows box. GIT_CONFIG_* outranks every config file, so each run sees
    CI's settings.
    """
    monkeypatch.setenv("GIT_CONFIG_COUNT", "2")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.autocrlf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "false")
    monkeypatch.setenv("GIT_CONFIG_KEY_1", "core.eol")
    monkeypatch.setenv("GIT_CONFIG_VALUE_1", "lf")


def write(path, text):
    # Byte-exact (newline=""): a checkout writes a file and its origin/master text through the
    # same eol filter, which _lf_git_eol_config pins to LF. Text mode would make every fixture
    # CRLF on Windows while git hands back LF, so a comparison against origin fails on line 1.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def make_repo(root, *, version="1.6.0", good_skill=True, bad_skill=False,
              demo_only=False, changelog=True):
    write(root / "plugins/bitranox/.claude-plugin/plugin.json",
          json.dumps({"name": "bitranox", "version": version}))
    write(root / ".claude-plugin/marketplace.json", json.dumps({"name": "bitranox-skills"}))
    # A clean tree now includes an entry for the version the manifest names: the changelog check
    # is an invariant, so it fires on any tree whose version is undocumented, not only on a bump.
    # Callers that want the violation pass changelog=False.
    if changelog:
        write(root / "CHANGELOG.md", f"# Changelog\n\n## [{version}]\n\n- fixture\n")
    write(root / "plugins/bitranox/hooks/hooks.json", json.dumps({"hooks": {}}))
    # A hook package that ships a script + a test (always conforms).
    write(root / "plugins/bitranox/hooks/somehook.py", "x = 1\n")
    write(root / "plugins/bitranox/hooks/tests/test_somehook.py", "def test_ok():\n    assert True\n")
    if good_skill:
        write(root / "plugins/bitranox/skills/good/script.py", "y = 2\n")
        write(root / "plugins/bitranox/skills/good/tests/test_script.py", "def test_ok():\n    assert True\n")
    if bad_skill:
        write(root / "plugins/bitranox/skills/bad/script.py", "z = 3\n")  # ships a script, no tests/
    if demo_only:
        # A skill whose only .py live under demos/ -> exempt, must NOT be flagged.
        write(root / "plugins/bitranox/skills/demoskill/SKILL.md", "# doc\n")
        write(root / "plugins/bitranox/skills/demoskill/demos/client.py", "pass\n")
    return root


#: The one mirrored pair the synthetic trees below carry, passed to the gate as its pair table.
THING = {"coding-python-thing": "libs/thing/skills/python-thing"}


def _parts(**overrides):
    """`RG.GateParts` for a test: the THING pair table, no real pytest run and no real `claude`,
    unless the test passes its own collaborator."""
    base = {"mirrors": THING, "pytest_check": lambda root, paths, **kw: [], "plugin_check": lambda root: []}
    base.update(overrides)
    return RG.GateParts(**base)


def _in_repo(monkeypatch, path):
    """Make `path` a git repository and the process's working directory, as a session sitting there."""
    _init_git(path)
    monkeypatch.chdir(path)
    return path


def _hook_stdin(monkeypatch, command):
    """Hand hook mode a PreToolUse event for `command`, the way Claude Code does."""
    monkeypatch.setattr(sys, "argv", ["repo-gate.py"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_input": {"command": command}})))


def _cli(monkeypatch, *flags):
    monkeypatch.setattr(sys, "argv", ["repo-gate.py", *flags])
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))


def _unbumped_plugin_change(root):
    """Commit `root` as origin/master, then stage a plugin file change without bumping the
    version (staged: the check judges what the commit ships)."""
    _init_git(root)
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "base")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    write(root / "plugins/bitranox/hooks/somehook.py", "x = 2\n")
    _g(root, "add", "plugins/bitranox/hooks/somehook.py")
    return root


# --------------------------------------------------------------------------
# is_gated_command
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cmd,expected",
    [
        ("git commit -m 'x'", True),
        ("git add -A && git commit -m 'x'", True),
        ("git -C /repo commit --amend", True),
        ("git --no-pager commit -m x", True),
        ("FOO=bar git commit -m x", True),          # env-assignment prefix
        ("(git commit -m x)", True),                # subshell
        ("gh pr create --fill", True),
        # push is gated too: it is the moment a change reaches CI
        ("git push", True),
        ("git push --force origin master", True),
        ("git -C /repo push", True),
        ("git add -A && git commit -m x && git push", True),
        ("git status", False),
        ("ls && echo commit done", False),
        ("git log --oneline", False),
        # the false-positive this fix targets: "git commit"/"git push" only INSIDE a string body
        ('echo "use git commit -m msg -- paths"', False),
        ('echo "remember to git push after"', False),
        ("python3 -c \"print('git commit -m x')\"", False),
        ("sed -i s/a/b/ f; echo 'commit only your paths: git commit -- f'", False),
        # A HEREDOC BODY is data too, and anchoring alone does not cover it: the body's own lines
        # are split on the same separators, so `... && git commit -m x` inside a quoted Python
        # literal yields a segment that begins with a real-looking command. Measured 2026-08-20 -
        # writing the tests for gated-prep-nudge was blocked by the gate, because the test data
        # named the very shapes under test.
        ("python3 - <<'PY'\nfor cmd in (\"git checkout -- f && git commit -m x\",):\n    pass\nPY\necho done", False),
        ("cat > doc.md <<'EOF'\nNever chain git checkout && git commit in one call.\nEOF\necho ok", False),
        ("cat > d.md <<'EOF'\nrun git push origin master afterwards\nEOF\nls", False),
        # ... while a real verb AFTER the body still gates, which is the whole point of keeping the
        # opener and dropping only the body.
        ("cat > m <<'EOF'\nsubject\nEOF\ngit commit -F m", True),
        ("cat > m <<'EOF'\ngit commit -m 'not this one'\nEOF\ngit push origin master", True),
        # The MISS direction, across terminator spellings. This predicate now decides whether a
        # BLOCKING gate runs, so over-stripping would swallow the trailing verb and the gate would
        # silently not fire on a real commit - the failure that looks exactly like a healthy guard.
        ("cat > m <<EOF\nsubject\nEOF\ngit commit -F m", True),                 # unquoted
        ('cat > m <<"EOF"\nsubject\nEOF\ngit commit -F m', True),               # double-quoted
        ("cat > m <<-EOF\n\tsubject\n\tEOF\ngit commit -F m", True),            # dash form, tabs
        ("cat > m <<'MSGEOF'\nsubject\nMSGEOF\ngit commit -F m", True),         # custom word
        ("cat > m <<'EOF'\nsay EOF here\nEOF\ngit commit -F m", True),          # word inline in body
        ("cat > a <<'EOF'\nx\nEOF\ncat > b <<'EOF'\ny\nEOF\ngit commit -F a", True),   # two bodies
        ("cat > m <<'EOF'\nx\nEOF\nls && git commit -F m", True),               # verb after a chain
        # An UNTERMINATED heredoc consumes the rest of the input, so the trailing line is data the
        # shell never runs. Not gating it is the guard agreeing with the shell, not a miss.
        ("cat > m <<'EOF'\ngit commit -F m", False),
    ],
)
def test_is_gated_command(cmd, expected):
    assert RG.is_gated_command(cmd) is expected


# --------------------------------------------------------------------------
# is_bitranox_skills
# --------------------------------------------------------------------------


def test_is_bitranox_skills_true(tmp_path):
    make_repo(tmp_path)
    assert RG.is_bitranox_skills(tmp_path) is True


def test_is_bitranox_skills_wrong_name(tmp_path):
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json", json.dumps({"name": "other"}))
    assert RG.is_bitranox_skills(tmp_path) is False


def test_is_bitranox_skills_absent(tmp_path):
    assert RG.is_bitranox_skills(tmp_path) is False


# --------------------------------------------------------------------------
# check_tests_exist
# --------------------------------------------------------------------------


def test_tests_exist_all_good(tmp_path):
    make_repo(tmp_path, good_skill=True)
    assert RG.check_tests_exist(tmp_path) == []


def test_tests_exist_flags_untested_package(tmp_path):
    make_repo(tmp_path, bad_skill=True)
    failures = RG.check_tests_exist(tmp_path)
    assert any("skills/bad" in line for line in failures)


def test_tests_exist_exempts_demo_only_package(tmp_path):
    make_repo(tmp_path, demo_only=True)
    failures = RG.check_tests_exist(tmp_path)
    assert not any("demoskill" in line for line in failures)


# --------------------------------------------------------------------------
# check_json_valid
# --------------------------------------------------------------------------


def test_json_valid_passes(tmp_path):
    make_repo(tmp_path)
    assert RG.check_json_valid(tmp_path) == []


def test_json_valid_flags_broken_plugin_json(tmp_path):
    make_repo(tmp_path)
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json", '{"name": "bitranox",}')  # trailing comma
    failures = RG.check_json_valid(tmp_path)
    assert any("plugin.json" in line for line in failures)


def test_json_valid_flags_broken_dispatch_json(tmp_path):
    """The dispatcher's script list: broken, every multi-script hook event runs nothing."""
    make_repo(tmp_path)
    write(tmp_path / "plugins/bitranox/hooks/dispatch.json", '{"Stop": [}')
    failures = RG.check_json_valid(tmp_path)
    assert any("dispatch.json" in line for line in failures)


def test_json_valid_flags_broken_mcp_json(tmp_path):
    """The hook server's start entry: broken, Claude Code starts no server and every PreToolUse
    call goes unchecked."""
    make_repo(tmp_path)
    write(tmp_path / "plugins/bitranox/.mcp.json", '{"mcpServers": {"hooks": }')
    failures = RG.check_json_valid(tmp_path)
    assert any(".mcp.json" in line for line in failures)


# --------------------------------------------------------------------------
# git-dependent checks self-skip outside a git repo
# --------------------------------------------------------------------------


def test_lf_and_version_skip_without_git(tmp_path):
    make_repo(tmp_path)
    assert RG.check_lf_endings(tmp_path) == []
    assert RG.check_version_bumped(tmp_path) == []


def test_version_bump_enforced_in_hook_mode_only(tmp_path):
    # version-bump is a maintainer pre-commit concern, never a CI/PR gate.
    _unbumped_plugin_change(make_repo(tmp_path))
    assert any("still 1.6.0" in f for f in RG.run_checks(tmp_path, ci=False, parts=_parts()))
    assert not any("still 1.6.0" in f for f in RG.run_checks(tmp_path, ci=True, parts=_parts()))


# --------------------------------------------------------------------------
# main(): repo-guard, hook gating, block path
# --------------------------------------------------------------------------


def test_main_noop_in_other_repo(tmp_path, monkeypatch):
    # Hook mode in a repo that is NOT bitranox-skills must exit 0 and never block.
    _in_repo(monkeypatch, tmp_path)                         # tmp_path has no plugin.json
    _hook_stdin(monkeypatch, "git commit -m x")
    assert RG.main(parts=_parts()) == 0


def test_main_ci_errors_in_other_repo(tmp_path, monkeypatch):
    # Outside the marketplace there is nothing for --ci to check: it could not run (2), it did not
    # find a violation (1).
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, "--ci")
    assert RG.main(parts=_parts()) == 2


def test_main_hook_ignores_non_commit_command(tmp_path, monkeypatch):
    make_repo(tmp_path, bad_skill=True)  # would fail checks IF they ran
    _in_repo(monkeypatch, tmp_path)
    _hook_stdin(monkeypatch, "git status")
    assert RG.main(parts=_parts()) == 0  # not a commit -> checks never run


def test_main_hook_blocks_commit_on_violation(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, bad_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _hook_stdin(monkeypatch, "git commit -m x")
    assert RG.main(parts=_parts()) == 2
    assert "blocked" in capsys.readouterr().err


def test_main_hook_allows_clean_commit(tmp_path, monkeypatch):
    make_repo(tmp_path, good_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _hook_stdin(monkeypatch, "git commit -m x")
    assert RG.main(parts=_parts()) == 0


def test_main_hook_blocks_push_on_violation(tmp_path, monkeypatch, capsys):
    # a push is gated too: it is the moment the change reaches CI, so a violation must block it
    make_repo(tmp_path, bad_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _hook_stdin(monkeypatch, "git push origin master")
    assert RG.main(parts=_parts()) == 2
    assert "blocked" in capsys.readouterr().err


def test_pre_push_mode_needs_no_stdin_event(tmp_path, monkeypatch):
    # A real git pre-push hook is handed REF LINES on stdin, not a Claude Code event JSON. Reading
    # it as JSON fails and the old hook path returns 0, so the gate would pass by accident on the
    # one caller that fires outside Claude Code.
    make_repo(tmp_path, bad_skill=True)
    _in_repo(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["repo-gate.py", "--pre-push"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("refs/heads/master abc refs/heads/master def\n"))
    assert RG.main(parts=_parts()) == 1          # a hook exit code, not the PreToolUse 2


def test_pre_push_mode_passes_a_clean_tree(tmp_path, monkeypatch):
    make_repo(tmp_path, good_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, "--pre-push")
    assert RG.main(parts=_parts()) == 0


def test_pre_push_blocks_a_tree_whose_version_has_no_entry(tmp_path, monkeypatch, capsys):
    """End to end through main(), not just the check in isolation.

    The sibling above proves a clean tree passes; without this one, nothing proves the changelog
    check is REACHED by the pre-push path rather than merely defined. It also gives make_repo's
    changelog=False a caller - an unused knob is a knob nobody has run.
    """
    make_repo(tmp_path, good_skill=True, changelog=False)
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, "--pre-push")
    assert RG.main(parts=_parts()) != 0
    assert "1.6.0" in capsys.readouterr().err


def test_pre_push_runs_pytest_over_the_whole_repo(tmp_path, monkeypatch):
    # The stale-catalog test lives in hooks/tests, but a pre-push is the last gate before CI, so it
    # runs what CI runs. Recording the paths proves the widened scope rather than assuming it.
    make_repo(tmp_path, good_skill=True)
    seen = []
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, "--pre-push")
    RG.main(parts=_parts(pytest_check=lambda root, paths, **kw: seen.append(
        [Path(p).resolve() for p in paths]) or []))
    assert seen == [[tmp_path.resolve()]]       # whole repo, not just hooks/tests


def test_pre_push_keeps_the_maintainer_only_checks(tmp_path):
    # version-bump is skipped in CI (a contributor must not be forced to bump) but a pre-push IS
    # the maintainer, and a missing bump is exactly what makes a shipped change reach nobody.
    _unbumped_plugin_change(make_repo(tmp_path))
    failures = RG.run_checks(tmp_path, ci=False, full_pytest=True, parts=_parts())
    assert any("still 1.6.0" in f for f in failures)


def test_the_tracked_pre_push_hook_is_executable_and_lf():
    # core.fileMode is false on this tree, so an exec bit set with chmod is NOT recorded and the
    # hook installs unrunnable - git silently skips a non-executable hook. The INDEX mode is the
    # only real answer, and a CRLF hook dies on its shebang.
    root = Path(RG.__file__).resolve().parents[3]
    hook = root / "githooks" / "pre-push"
    assert hook.is_file(), "githooks/pre-push is missing"
    # Assert on HEAD, not on the index. `git commit -- <pathspec>` re-stages the WORKING TREE
    # version, and with core.fileMode=false a newly added path is recorded 100644 whatever the
    # index held - measured here, where the index read 100755 and the commit still shipped 100644.
    # An index-only assertion passes while the clone gets a hook git silently skips.
    tree = subprocess.run(["git", "-C", str(root), "ls-tree", "HEAD", "githooks/pre-push"],
                          capture_output=True, text=True, encoding="utf-8")
    # A git that cannot open the repository prints nothing, which read as "not executable": a
    # linked worktree reached over a share from another OS names a gitdir that OS cannot open.
    assert tree.returncode == 0, "git cannot read the repository at %s: %s" % (root, tree.stderr)
    mode = tree.stdout
    assert mode.startswith("100755"), "githooks/pre-push is not executable in HEAD: " + mode
    assert b"\r\n" not in hook.read_bytes()


@pytest.mark.skipif(os.name == "nt", reason="a bash hook; bare `bash` on Windows is the WSL stub")
def test_the_pre_push_hook_hands_the_gate_no_git_environment(tmp_path):
    """A push FROM A LINKED WORKTREE hands the hook GIT_DIR, and this hook's gate runs the suite.

    Those tests build fixtures with `git init` / `git add` / `git commit` in a temp directory, and
    git reads GIT_DIR before it considers cwd - so each of them writes to THIS repository instead.
    Measured 2026-08-31: such a push put fixture commits titled "base" on the worktree's branch,
    moved refs/remotes/origin/master onto one, and set core.bare, after which `git status` refused
    to run in the main checkout. Every git call exited 0, so nothing announced it.

    The worktree is the trigger: on git 2.53.0 a push from an ordinary checkout exports no GIT_DIR,
    with or without core.hooksPath, while both worktree arms exported it. This test sets the
    variables itself instead of staging a worktree push, so it pins what the hook must GUARANTEE
    however the push was made.

    The gate is stubbed and `uv` hidden from PATH, which forces the run-python.sh branch: this asserts
    the ENVIRONMENT handed over, not which interpreter runs.
    """
    root = Path(RG.__file__).resolve().parents[3]
    repo = tmp_path / "repo"
    (repo / "plugins/bitranox/hooks").mkdir(parents=True)
    shutil.copy(root / "githooks" / "pre-push", repo / "pre-push")
    shutil.copy(root / "plugins/bitranox/hooks/run-python.sh", repo / "plugins/bitranox/hooks")
    seen = tmp_path / "seen.txt"
    (repo / "plugins/bitranox/hooks/repo-gate.py").write_text(
        "import os\n"
        f"open({str(seen)!r}, 'w', encoding='utf-8').write("
        "'\\n'.join(sorted(k for k in os.environ if k.startswith('GIT_'))))\n",
        encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)

    # PATH is replaced rather than prepended, because hiding uv is the point; git and python3 are
    # linked in so the hook can still resolve the root and run the stub.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("git", "python3"):
        os.symlink(shutil.which(tool), bin_dir / tool)
    env = {**os.environ, "PATH": str(bin_dir),
           "GIT_DIR": str(repo / ".git"), "GIT_INDEX_FILE": str(repo / ".git" / "index"),
           "GIT_PREFIX": "", "GIT_QUARANTINE_PATH": str(tmp_path / "quarantine")}
    subprocess.run([shutil.which("bash"), str(repo / "pre-push")], cwd=repo, env=env, check=True,
                   capture_output=True, text=True, encoding="utf-8", errors="replace")

    # Only the variables that POINT AT A REPOSITORY matter. An unrelated name merely starting with
    # GIT_ (a local guard's own config, say) is not a leak, and asserting on the prefix made this
    # test fail on one.
    repo_scoping = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE",
                    "GIT_PREFIX", "GIT_QUARANTINE_PATH"}
    handed_over = set(seen.read_text(encoding="utf-8").split())
    leaked = sorted(handed_over & repo_scoping)
    assert leaked == [], "the gate was handed a repository: " + ", ".join(leaked)


@pytest.mark.skipif(os.name == "nt", reason="a bash hook; bare `bash` on Windows is the WSL stub")
def test_the_pre_push_hook_runs_the_gate_off_the_project_on_the_plugin_floor(tmp_path):
    """The hook's `uv run` must pass --no-project and --python <the plugin floor>.

    Without --no-project uv runs the gate in the marketplace's own .venv, and where none exists (a
    fresh clone, every linked worktree) it builds one on whatever interpreter it prefers. Measured
    2026-12-01 in a worktree with no .venv: uv picked 3.15.0 over the installed 3.14.8 and created
    the project venv, and a push from a peer's worktree stopped on lxml, which then had no cp315
    wheel. repo-gate.py's own uv fallback already pins both (`_uv_launcher`).

    The floor is read from pyproject's requires-python, so the hook and the declared floor cannot
    drift apart. A stub `uv` records the argv the hook hands it; the gate is stubbed too.
    """
    root = Path(RG.__file__).resolve().parents[3]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    floor = pyproject["project"]["requires-python"].removeprefix(">=")
    assert re.fullmatch(r"[0-9]+\.[0-9]+", floor), "requires-python is not a plain >=X.Y: " + floor

    repo = tmp_path / "repo"
    (repo / "plugins/bitranox/hooks").mkdir(parents=True)
    shutil.copy(root / "githooks" / "pre-push", repo / "pre-push")
    (repo / "plugins/bitranox/hooks/repo-gate.py").write_text(
        "import sys\nif '--print-test-deps' in sys.argv:\n    print('pytest')\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("git", "tr"):
        os.symlink(shutil.which(tool), bin_dir / tool)
    seen = tmp_path / "uv-argv.txt"
    uv_stub = bin_dir / "uv"
    uv_stub.write_text(f"#!{shutil.which('bash')}\nprintf '%s\\n' \"$@\" > {shlex.quote(str(seen))}\n",
                       encoding="utf-8")
    uv_stub.chmod(0o755)
    env = {**os.environ, "PATH": str(bin_dir)}
    subprocess.run([shutil.which("bash"), str(repo / "pre-push")], cwd=repo, env=env, check=True,
                   capture_output=True, text=True, encoding="utf-8", errors="replace")

    argv = seen.read_text(encoding="utf-8").splitlines()
    assert argv[0] == "run", argv
    assert "--no-project" in argv, "the gate runs in the project's own .venv: " + " ".join(argv)
    assert "--python" in argv, "uv picks its own interpreter: " + " ".join(argv)
    assert argv[argv.index("--python") + 1] == floor, " ".join(argv)
    assert argv[-2:] == [str(repo / "plugins/bitranox/hooks/repo-gate.py"), "--pre-push"], argv


def _hook_bash():
    """The bash git runs its hooks with. On Windows a bare `bash` can be WSL's, so take Git's own."""
    if os.name != "nt":
        return shutil.which("bash")
    exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, check=True).stdout
    for parent in Path(exec_path.strip()).parents:
        if (parent / "usr/bin/bash.exe").is_file():
            return str(parent / "usr/bin/bash.exe")
    return pytest.skip("no Git for Windows bash beside git")


def _run_hook_without_a_working_python3(tmp_path, *, uv, gate_rc=0):
    """Run the real hook where `python3` is the Microsoft Store placeholder: it prints and exits 49.

    The gate is a stub that lists two packages with CRLF, as Windows Python prints them. ``uv`` puts
    a stub uv on PATH that records each call and runs the gate; without it `python` is the one
    interpreter left. Returns (the finished hook, the recorded uv calls, the gate's own argv lines).
    """
    root = Path(RG.__file__).resolve().parents[3]
    repo, bin_dir = tmp_path / "repo", tmp_path / "bin"
    hooks = repo / "plugins/bitranox/hooks"
    hooks.mkdir(parents=True)
    bin_dir.mkdir()
    shutil.copy(root / "githooks" / "pre-push", repo / "pre-push")
    shutil.copy(root / "plugins/bitranox/hooks/run-python.sh", hooks / "run-python.sh")
    skill = repo / "plugins/bitranox/skills/meta-self-improve"
    skill.mkdir(parents=True)
    (skill / "windows_symlinks.py").write_text("", encoding="utf-8")
    calls, ran = tmp_path / "uv-calls.txt", tmp_path / "gate-argv.txt"
    (hooks / "repo-gate.py").write_text(
        "import sys\n"
        f"open({str(ran)!r}, 'a', encoding='utf-8').write(' '.join(sys.argv[1:]) + '\\n')\n"
        "if '--print-test-deps' in sys.argv:\n"
        "    sys.stdout.buffer.write(b'pytest\\r\\nPyYAML\\r\\n')\n"
        f"    sys.exit({gate_rc})\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)

    bash = _hook_bash()
    python = shlex.quote(Path(sys.executable).as_posix())
    stubs = {"python3": "echo 'Python was not found; run without arguments to install' >&2\nexit 49\n",
             "python": f'exec {python} "$@"\n',
             "git": f'exec {shlex.quote(Path(shutil.which("git")).as_posix())} "$@"\n'}
    if uv:
        stubs["uv"] = (f"printf '%s\\n' \"$*\" >> {shlex.quote(calls.as_posix())}\n"
                       'while [ "$1" != python ]; do shift; done\nshift\n'
                       f'exec {python} "$@"\n')
    for name, body in stubs.items():
        (bin_dir / name).write_bytes(f"#!/bin/sh\n{body}".encode("utf-8"))
        (bin_dir / name).chmod(0o755)
    # Only the stubs and the shell's own tools: a uv or python3 of this machine must not be found.
    tools = os.pathsep.join([str(bin_dir), str(Path(bash).parent)])
    if os.name != "nt":
        for tool in ("bash", "sh", "tr", "uname"):
            os.symlink(shutil.which(tool), bin_dir / tool)
        tools = str(bin_dir)
    proc = subprocess.run([bash, str(repo / "pre-push")], cwd=repo, env={**os.environ, "PATH": tools},
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)
    recorded = [p.read_text(encoding="utf-8").splitlines() if p.exists() else [] for p in (calls, ran)]
    return proc, recorded[0], recorded[1]


def test_the_pre_push_hook_hands_uv_the_test_packages_without_a_working_python3(tmp_path):
    """Without the packages in its own interpreter a green gate records no verdict, so the push after a
    45-minute run ran everything again. The list came from `python3`, a placeholder on many Windows PCs."""
    proc, calls, ran = _run_hook_without_a_working_python3(tmp_path, uv=True)
    assert proc.returncode == 0, proc.stderr
    assert ran == ["--print-test-deps", "--pre-push"], proc.stderr
    assert "--with pytest --with PyYAML python " in calls[-1], calls


def test_the_pre_push_hook_stops_when_it_cannot_read_the_test_packages(tmp_path):
    """Going on would run the whole suite and then record nothing."""
    proc, _calls, ran = _run_hook_without_a_working_python3(tmp_path, uv=True, gate_rc=2)
    assert proc.returncode == 2, proc.stderr
    assert "could not read the test packages" in proc.stderr
    assert ran == ["--print-test-deps"]


def test_the_pre_push_hook_without_uv_finds_an_interpreter_other_than_python3(tmp_path):
    proc, _calls, ran = _run_hook_without_a_working_python3(tmp_path, uv=False)
    assert proc.returncode == 0, proc.stderr
    assert ran == ["--pre-push"], proc.stderr


_ZERO = "0" * 40
_SHA = "1" * 40


@pytest.mark.skipif(os.name == "nt", reason="a bash hook; bare `bash` on Windows is the WSL stub")
@pytest.mark.parametrize("lines,runs", [
    ("(delete) %s refs/heads/old %s\n" % (_ZERO, _SHA), False),
    ("(delete) %s refs/heads/a %s\n(delete) %s refs/heads/b %s\n" % (_ZERO, _SHA, _ZERO, _SHA),
     False),
    ("(delete) %s refs/heads/a %s\nrefs/heads/m %s refs/heads/m %s\n" % (_ZERO, _SHA, _SHA, _ZERO),
     True),
    ("refs/heads/m %s refs/heads/m %s\n" % (_SHA, _ZERO), True),
    ("", True),
], ids=["one-delete", "two-deletes", "delete-and-update", "update", "no-lines"])
def test_the_pre_push_hook_skips_only_a_delete_only_push(tmp_path, lines, runs):
    """A push that only deletes remote refs ships no tree; any other push, or none, is gated."""
    root = Path(RG.__file__).resolve().parents[3]
    repo = tmp_path / "repo"
    (repo / "plugins/bitranox/hooks").mkdir(parents=True)
    shutil.copy(root / "githooks" / "pre-push", repo / "pre-push")
    shutil.copy(root / "plugins/bitranox/hooks/run-python.sh", repo / "plugins/bitranox/hooks")
    ran = tmp_path / "ran.txt"
    (repo / "plugins/bitranox/hooks/repo-gate.py").write_text(
        f"import sys\nif '--pre-push' in sys.argv:\n    open({str(ran)!r}, 'w').write('x')\n",
        encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("git", "python3"):
        os.symlink(shutil.which(tool), bin_dir / tool)
    proc = subprocess.run([shutil.which("bash"), str(repo / "pre-push"), "origin", "url"],
                          cwd=repo, env={**os.environ, "PATH": str(bin_dir)}, input=lines,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, proc.stderr
    assert ran.exists() is runs
    assert ("delete-only push" in proc.stderr) is not runs


def test_main_malformed_stdin_passes(tmp_path, monkeypatch):
    make_repo(tmp_path)
    _in_repo(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["repo-gate.py"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert RG.main(parts=_parts()) == 0


# --------------------------------------------------------------------------
# Exit codes of the CLI modes: 0 clean, 1 a finding, 2 could not run
# --------------------------------------------------------------------------


def _boom(*_args, **_kwargs):
    raise RuntimeError("SENTINEL crash")


@pytest.mark.parametrize("flags", [["--ci"], ["--pre-push"], ["--mirrors"], ["--mirror-of", "."],
                                   ["--pytest-only"], ["--print-test-deps"]], ids=lambda f: f[0])
def test_a_crashed_cli_run_exits_2_never_0(monkeypatch, capsys, flags):
    """A crash used to fall into the hook-mode catch-all and exit 0, so CI and the git pre-push hook
    read a run that checked nothing as green - and it hid every finding the run had not reached."""
    _cli(monkeypatch, *flags)
    assert RG.entry(run=_boom) == 2
    assert "SENTINEL crash" in capsys.readouterr().err


def test_a_crashed_hook_mode_run_still_never_wedges_a_turn(monkeypatch):
    # Control: the same crash under PreToolUse must keep passing, or a gate bug blocks every commit.
    _hook_stdin(monkeypatch, "git commit -m x")
    assert RG.entry(run=_boom) == 0


_CRASH_SITECUSTOMIZE = (
    "import pathlib\n"
    "def _boom(*a, **k):\n"
    "    raise RuntimeError('SENTINEL crash')\n"
    "pathlib.Path.cwd = classmethod(_boom)\n"
)


@pytest.mark.parametrize("flags, stdin, expected", [
    (["--ci", "--no-pytest"], "", 2),
    (["--pre-push", "--no-pytest"], "", 2),
    ([], json.dumps({"tool_input": {"command": "git commit -m x"}}), 0),
], ids=["ci", "pre-push", "hook-control"])
def test_the_script_entry_point_maps_a_crash_by_mode(tmp_path, flags, stdin, expected):
    """End to end through `python repo-gate.py`, so the __main__ block itself is under test.

    The crash is injected through a sitecustomize on PYTHONPATH, which Python imports at startup:
    nothing in the gate's own code has to be broken to make it crash."""
    site = tmp_path / "site"
    write(site / "sitecustomize.py", _CRASH_SITECUSTOMIZE)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTEST_"))}
    env["PYTHONPATH"] = str(site)
    proc = subprocess.run([sys.executable, str(Path(RG.__file__).resolve()), *flags], cwd=tmp_path,
                          env=env, input=stdin, capture_output=True, text=True, encoding="utf-8",
                          timeout=60)
    assert proc.returncode == expected, proc.stderr
    if expected:
        assert "SENTINEL crash" in proc.stderr


@pytest.mark.parametrize("flags", [["--ci"], ["--mirrors"], ["--pytest-only"], ["--print-test-deps"]],
                         ids=lambda f: f[0])
def test_a_cli_run_outside_any_repo_could_not_run(tmp_path, monkeypatch, flags):
    # The ceiling keeps git from finding a repository above the test directory.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    monkeypatch.chdir(tmp_path)
    _cli(monkeypatch, *flags)
    assert RG.main(parts=_parts()) == 2


def test_pre_push_outside_the_marketplace_keeps_its_documented_skip(tmp_path, monkeypatch):
    # core.hooksPath pointed here from another repo: not this gate's push, so it is skipped, not refused.
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, "--pre-push")
    assert RG.main(parts=_parts()) == 0


@pytest.mark.parametrize("mode", ["--ci", "--pre-push"])
def test_missing_ci_dependencies_mean_the_gate_could_not_run(tmp_path, monkeypatch, mode):
    make_repo(tmp_path, good_skill=True)
    write(tmp_path / ".github" / "workflows" / "ci.yml",
          "        run: |\n          pip install no_such_ci_dependency_xyz\n")
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, mode)
    assert RG.main(parts=_parts(which=lambda name: None)) == 2   # and no uv to provide it either


@pytest.mark.parametrize("mode", ["--ci", "--pre-push"])
def test_a_finding_beside_a_could_not_run_still_exits_2(tmp_path, monkeypatch, mode):
    # 2 wins in a mixed run: the run is incomplete, so its findings are not the whole answer.
    make_repo(tmp_path, bad_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, mode)
    assert RG.main(parts=_parts(pytest_check=lambda root, paths, **kw: RG.could_not_run(["no pytest"]))) == 2


@pytest.mark.parametrize("mode", ["--ci", "--pre-push"])
def test_a_finding_alone_still_exits_1(tmp_path, monkeypatch, mode):
    # Control for the two above: an ordinary violation with a complete run stays 1.
    make_repo(tmp_path, bad_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, mode)
    assert RG.main(parts=_parts()) == 1


def test_missing_dependencies_are_marked_could_not_run(tmp_path):
    write(tmp_path / ".github" / "workflows" / "ci.yml", "        run: |\n          pip install pytest lxml\n")
    lines = RG.check_test_dependencies(tmp_path, is_installed=lambda m: False)
    assert "lxml" in "\n".join(lines)
    assert RG.is_could_not_run(lines)
    assert RG.check_test_dependencies(tmp_path, is_installed=lambda m: True) == []


def _finished(rc, text):
    """A `process_tree.run_bounded` stand-in: the command wrote ``text`` and exited ``rc``."""
    def run(cmd, *, output, **_kw):
        output.write_text(text, encoding="utf-8")
        return rc
    return run


@pytest.mark.parametrize("rc, could_not_run", [(1, False), (2, True), (3, True), (4, True), (5, True),
                                               (-9, True)])
def test_check_pytest_marks_every_rc_but_a_test_failure_as_could_not_run(tmp_path, monkeypatch, rc,
                                                                         could_not_run):
    monkeypatch.setattr(RG.process_tree, "run_bounded", _finished(rc, "x\n"))
    lines = RG.check_pytest(tmp_path, [tmp_path])
    assert lines
    assert RG.is_could_not_run(lines) is could_not_run


def test_check_pytest_that_cannot_start_is_could_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr(RG.process_tree, "run_bounded", _boom)
    assert RG.is_could_not_run(RG.check_pytest(tmp_path, [tmp_path]))


def test_a_taxonomy_of_the_wrong_shape_fails_open_instead_of_crashing_the_gate(tmp_path):
    # Valid JSON that is not an object used to raise on `.get` and take the whole run down.
    make_repo(tmp_path, good_skill=False)
    write(tmp_path / "plugins/bitranox/skills/unprefixed/SKILL.md", "# x\n")
    write(tmp_path / "plugins/bitranox/skill-taxonomy.json", "[1]")
    assert RG.check_skill_naming(tmp_path) == []


def test_an_unreadable_junit_report_is_could_not_run_and_a_short_one_is_a_finding(tmp_path):
    write(tmp_path / "short.xml", '<testsuite tests="1"/>')
    assert RG.is_could_not_run(RG.floor_problems(tmp_path / "absent.xml", 100))
    short = RG.floor_problems(tmp_path / "short.xml", 100)
    assert short and not RG.is_could_not_run(short)


# --------------------------------------------------------------------------
# check_skills_index (meta-using-bitranox-skills domains list <-> skill dirs)
# --------------------------------------------------------------------------

INDEX_TEMPLATE = """---
name: meta-using-bitranox-skills
---

## Skills Span Every Domain, Not Just Process

intro paragraph, not a bullet.

- **Process:** {names}

caveat paragraph mentioning `not-a-bullet-name` which must be ignored.

## Skill Types

other content
"""


def make_skills(root, names):
    for n in names:
        write(root / f"plugins/bitranox/skills/{n}/SKILL.md", f"---\nname: {n}\n---\n")


def make_index(root, listed):
    names = ", ".join(f"`{n}`" for n in listed)
    write(root / "plugins/bitranox/skills/meta-using-bitranox-skills/SKILL.md",
          INDEX_TEMPLATE.format(names=names))


def test_skills_index_in_sync(tmp_path):
    make_skills(tmp_path, ["alpha", "beta"])
    make_index(tmp_path, ["alpha", "beta"])
    assert RG.check_skills_index(tmp_path) == []


def test_skills_index_unlisted_skill_is_fine(tmp_path):
    # the roster is categories + exemplars; completeness comes from the available-skills list,
    # so an unlisted skill is deliberately NOT a failure (only stale names are)
    make_skills(tmp_path, ["alpha", "beta", "gamma"])
    make_index(tmp_path, ["alpha", "beta"])  # gamma not listed
    assert RG.check_skills_index(tmp_path) == []


def test_skills_index_flags_stale_entry(tmp_path):
    make_skills(tmp_path, ["alpha"])
    make_index(tmp_path, ["alpha", "ghost"])  # ghost has no dir
    fails = RG.check_skills_index(tmp_path)
    assert any("ghost" in f and "non-existent" in f for f in fails)


def test_skills_index_ignores_itself_and_non_bullet_names(tmp_path):
    # meta-using-bitranox-skills need not list itself; names outside the bullets (the caveat
    # paragraph's `not-a-bullet-name`) must not be treated as listed skills.
    make_skills(tmp_path, ["alpha"])
    make_index(tmp_path, ["alpha"])
    assert RG.check_skills_index(tmp_path) == []


# --------------------------------------------------------------------------
# check_attribution (credit line <-> THIRD_PARTY_NOTICES.md sync)
# --------------------------------------------------------------------------


def credited_skill(root, name):
    write(root / f"plugins/bitranox/skills/{name}/SKILL.md",
          f"---\nname: {name}\n---\n\n# {name}\n\n> Adapted from upstream x (MIT).\n")


def notices(root, names):
    body = "# Third-Party Notices\n" + "".join(f"\n---\n\n### {n}\n\n- License: MIT\n" for n in names)
    write(root / "plugins/bitranox/THIRD_PARTY_NOTICES.md", body)


def test_attribution_in_sync(tmp_path):
    credited_skill(tmp_path, "alpha")
    notices(tmp_path, ["alpha"])
    assert RG.check_attribution(tmp_path) == []


def test_attribution_credit_without_notice_blocks(tmp_path):
    credited_skill(tmp_path, "alpha")
    notices(tmp_path, [])  # notices file exists but has no entry
    fails = RG.check_attribution(tmp_path)
    assert any("alpha" in f and "no THIRD_PARTY_NOTICES" in f for f in fails)


def test_attribution_credit_with_no_notices_file_blocks(tmp_path):
    credited_skill(tmp_path, "alpha")  # no notices file at all
    fails = RG.check_attribution(tmp_path)
    assert any("alpha" in f for f in fails)


def test_attribution_orphan_notice_blocks(tmp_path):
    make_skills(tmp_path, ["alpha"])  # plain skill, no credit line
    notices(tmp_path, ["alpha"])
    fails = RG.check_attribution(tmp_path)
    assert any("alpha" in f and "no matching" in f for f in fails)


def test_attribution_no_credits_no_notices_passes(tmp_path):
    make_skills(tmp_path, ["alpha", "beta"])
    assert RG.check_attribution(tmp_path) == []


# --------------------------------------------------------------------------
# check_skill_naming (category-prefix scheme)
# --------------------------------------------------------------------------


def make_taxonomy(root, categories, legacy=()):
    write(root / "plugins/bitranox/skill-taxonomy.json",
          json.dumps({"categories": {c: {"subs": []} for c in categories}, "legacy": list(legacy)}))


def test_naming_accepts_valid_prefix(tmp_path):
    make_skills(tmp_path, ["coding-python-foo"])
    make_taxonomy(tmp_path, ["coding", "files"])
    assert RG.check_skill_naming(tmp_path) == []


def test_naming_rejects_unprefixed(tmp_path):
    make_skills(tmp_path, ["foobar"])
    make_taxonomy(tmp_path, ["coding"])
    assert any("foobar" in f for f in RG.check_skill_naming(tmp_path))


def test_naming_rejects_unknown_prefix(tmp_path):
    make_skills(tmp_path, ["zzz-foo"])
    make_taxonomy(tmp_path, ["coding"])
    assert any("zzz-foo" in f for f in RG.check_skill_naming(tmp_path))


def test_naming_grandfathers_legacy(tmp_path):
    make_skills(tmp_path, ["rory"])
    make_taxonomy(tmp_path, ["coding"], legacy=["rory"])
    assert RG.check_skill_naming(tmp_path) == []


def test_naming_skipped_when_no_taxonomy(tmp_path):
    make_skills(tmp_path, ["foobar"])  # no skill-taxonomy.json -> fail-open
    assert RG.check_skill_naming(tmp_path) == []


# --------------------------------------------------------------------------
# check_secrets (credentials / private keys / sensitive files / infra denylist)
# Tokens are built via concatenation so the literal patterns are NOT present in this
# test file (else the gate would flag this file when scanning the real repo).
# --------------------------------------------------------------------------

GH_TOKEN = "ghp_" + "A" * 36
# Long JWT-format installation token: ghs_ + three dot-separated base64url segments.
GHS_TOKEN = "ghs_" + ".".join(["A" * 40, "B" * 40, "C" * 40])
AWS_KEY = "AKIA" + "ABCDEFGHIJ123456"


def git_repo(tmp_path, files):
    for rel, content in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


def _secrets_peak(root, size):
    import tracemalloc

    git_repo(root, {"small.txt": "x\n"})
    (root / "big.txt").write_bytes(b"a" * size)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    tracemalloc.start()
    try:
        RG.check_secrets(root)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_secrets_does_not_load_a_file_past_its_size_cap(tmp_path):
    """An oversized tracked file is skipped unscanned, so loading it first buys nothing.

    The cap must hold the read itself: peak memory at 3 MB and at 24 MB stays within a constant,
    where reading the whole file before checking its size made it grow with the file."""
    small = _secrets_peak(tmp_path / "a", 3_000_000)
    large = _secrets_peak(tmp_path / "b", 24_000_000)
    assert large < 2 * small, (small, large)


def test_secrets_still_skips_an_oversized_file(tmp_path):
    git_repo(tmp_path, {"big.txt": "token = " + GH_TOKEN + "\n" + "a" * 2_100_000})
    assert RG.check_secrets(tmp_path) == []


def test_secrets_clean_repo(tmp_path):
    git_repo(tmp_path, {"skills/x/SKILL.md": "just docs, host media.example.com, ip 192.0.2.10\n"})
    assert RG.check_secrets(tmp_path) == []


def test_secrets_detects_github_token(tmp_path):
    git_repo(tmp_path, {"a.md": f"token = {GH_TOKEN}\n"})
    assert any("GitHub token" in f for f in RG.check_secrets(tmp_path))


def test_secrets_detects_github_app_installation_token(tmp_path):
    git_repo(tmp_path, {"a.md": f"token = {GHS_TOKEN}\n"})
    assert any("GitHub App installation token" in f for f in RG.check_secrets(tmp_path))


def test_secrets_detects_aws_key(tmp_path):
    git_repo(tmp_path, {"a.md": f"key={AWS_KEY}\n"})
    assert any("AWS" in f for f in RG.check_secrets(tmp_path))


def test_secrets_detects_complete_private_key(tmp_path):
    body = "\n".join(["A" * 64] * 5)  # real-looking base64, no "..." truncation
    pem = f"-----BEGIN RSA PRIVATE KEY-----\n{body}\n-----END RSA PRIVATE KEY-----\n"
    git_repo(tmp_path, {"a.md": pem})
    assert any("private key" in f for f in RG.check_secrets(tmp_path))


def test_secrets_ignores_truncated_private_key(tmp_path):
    # Illustrative/elided key (like the rpyc tutorial) must NOT trip the gate.
    pem = "'-----BEGIN RSA PRIVATE KEY-----\\nMIIJKQ...XuVmz\\n-----END RSA PRIVATE KEY-----\\n'"
    git_repo(tmp_path, {"tutorial.md": pem})
    assert not any("private key" in f for f in RG.check_secrets(tmp_path))


def test_secrets_detects_sensitive_filename(tmp_path):
    git_repo(tmp_path, {".env": "X=1\n"})
    assert any(".env" in f and "sensitive filename" in f for f in RG.check_secrets(tmp_path))


def test_secrets_denylist_local_only(tmp_path):
    git_repo(tmp_path, {"a.md": "deploy to acmeinternal-host-host now\n"})
    # No denylist file present -> the term is not flagged.
    assert not any("denylisted" in f for f in RG.check_secrets(tmp_path))
    # An untracked local denylist file makes the gate catch it (file itself stays untracked).
    (tmp_path / ".security-denylist.local").write_text("acmeinternal-host\n", encoding="utf-8")
    assert any("denylisted" in f and "acmeinternal-host" in f for f in RG.check_secrets(tmp_path))


def _denylisted(root, **kw):
    return [f for f in RG.check_secrets(root, **kw) if "denylisted" in f]


def _published_with_term(tmp_path, monkeypatch):
    """A repo whose origin/master already holds the term: published, so nothing can take it back."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # the real ~/.config list stays out
    root = tmp_path / "repo"
    root.mkdir()
    git_repo_with_origin(root, {"old.md": "measured on acmeinternal-host last week\n"})
    (root / ".security-denylist.local").write_text("acmeinternal-host\n", encoding="utf-8")
    return root


def test_a_term_already_on_origin_does_not_block_an_unrelated_change(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    write(root / "new.md", "nothing private here\n")
    subprocess.run(["git", "add", "new.md"], cwd=root, check=True)
    assert _denylisted(root) == []


def test_a_term_the_staged_change_adds_is_refused_with_its_place(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    write(root / "new.md", "line one\ndeploy to ACMEINTERNAL-HOST tonight\n")
    subprocess.run(["git", "add", "new.md"], cwd=root, check=True)
    found = _denylisted(root)
    assert found == ["  new.md:2: denylisted infra term 'acmeinternal-host'"]


def test_a_term_only_in_the_worktree_is_not_judged_on_a_commit(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    write(root / "new.md", "deploy to acmeinternal-host tonight\n")  # never staged
    assert _denylisted(root) == []


def test_a_rewritten_line_that_keeps_the_term_is_refused(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    write(root / "old.md", "measured on acmeinternal-host last month\n")
    subprocess.run(["git", "add", "old.md"], cwd=root, check=True)
    assert _denylisted(root) == ["  old.md:1: denylisted infra term 'acmeinternal-host'"]


def _commit(root, message):
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q",
                    "--no-verify", "-m", message], cwd=root, check=True)


def test_a_push_judges_the_committed_range_and_its_messages(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    write(root / "new.md", "clean\n")
    subprocess.run(["git", "add", "new.md"], cwd=root, check=True)
    _commit(root, "fix the acmeinternal-host deploy")
    write(root / "later.md", "via acmeinternal-host\n")
    subprocess.run(["git", "add", "later.md"], cwd=root, check=True)
    _commit(root, "later")
    found = _denylisted(root, stage=RG.STAGE_HEAD)
    assert "  later.md:1: denylisted infra term 'acmeinternal-host'" in found
    assert any(f.startswith("  commit message ") and "acmeinternal-host" in f for f in found)
    assert len(found) == 2


def _stage_text(root, rel, text):
    write(root / rel, text)
    subprocess.run(["git", "add", "--", rel], cwd=root, check=True)


def test_an_added_line_that_looks_like_a_file_header_is_still_judged(tmp_path, monkeypatch):
    # The line "++ b/other.md" shows in the diff as "+++ b/other.md"; read as a header it would
    # move every later line to another file or drop it.
    root = _published_with_term(tmp_path, monkeypatch)
    _stage_text(root, "new.md", "++ b/other.md\nvia acmeinternal-host\n")
    assert _denylisted(root) == ["  new.md:2: denylisted infra term 'acmeinternal-host'"]


@pytest.mark.parametrize("name", [
    "caf\xe9.md",
    pytest.param('say "hi".md', marks=pytest.mark.skipif(
        sys.platform == "win32", reason="Windows allows no double quote in a file name")),
])
def test_a_path_git_quotes_is_still_judged(tmp_path, monkeypatch, name):
    root = _published_with_term(tmp_path, monkeypatch)
    _stage_text(root, name, "via acmeinternal-host\n")
    assert _denylisted(root) == ["  %s:1: denylisted infra term 'acmeinternal-host'" % name]


def test_a_text_file_marked_binary_is_still_judged(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    _stage_text(root, ".gitattributes", "*.txt -diff\n")
    _stage_text(root, "notes.txt", "one\nvia acmeinternal-host\n")
    assert _denylisted(root) == ["  notes.txt:2: denylisted infra term 'acmeinternal-host'"]


def test_a_textconv_driver_cannot_hide_an_added_line(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    subprocess.run(["git", "config", "diff.blank.textconv", "true"], cwd=root, check=True)
    _stage_text(root, ".gitattributes", "*.txt diff=blank\n")
    _stage_text(root, "notes.txt", "via acmeinternal-host\n")
    assert _denylisted(root) == ["  notes.txt:1: denylisted infra term 'acmeinternal-host'"]


def test_a_real_binary_file_is_not_read_as_text(tmp_path, monkeypatch):
    root = _published_with_term(tmp_path, monkeypatch)
    (root / "blob.bin").write_bytes(b"\x00\x01acmeinternal-host\x00")
    subprocess.run(["git", "add", "blob.bin"], cwd=root, check=True)
    assert _denylisted(root) == []


def test_without_origin_the_whole_tree_is_judged(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    git_repo(tmp_path, {"a.md": "deploy to acmeinternal-host now\n"})
    (tmp_path / ".security-denylist.local").write_text("acmeinternal-host\n", encoding="utf-8")
    assert _denylisted(tmp_path) == ["  a.md: denylisted infra term 'acmeinternal-host'"]


def test_credentials_already_on_origin_are_still_found(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    git_repo_with_origin(tmp_path, {"a.py": 'TOKEN = "ghp_' + "a" * 36 + '"\n'})
    assert any("GitHub token" in f for f in RG.check_secrets(tmp_path))


# --------------------------------------------------------------------------
# skill review artifact + CSO description lint (skill-usage enforcement)
# --------------------------------------------------------------------------

def _skill(root, name, desc, checklist=None, checked=True):
    write(root / f"plugins/bitranox/skills/{name}/SKILL.md",
          "---\nname: %s\ndescription: %s\n---\n\n# %s\n" % (name, desc, name))
    if checklist:
        box = "[x]" if checked else "[ ]"
        write(root / f"plugins/bitranox/skills/{name}/.skillwriter/{checklist}",
              "# checklist\n- %s RED baseline\n- %s pressure scenarios\n"
              "Decisions: none - fixture\n" % (box, box))


def test_skill_review_requires_cochanged_checklist(tmp_path):
    make_repo(tmp_path)
    _skill(tmp_path, "alpha", "Use when testing alpha widgets fail")
    changed = ["plugins/bitranox/skills/alpha/SKILL.md"]
    fails = RG.skill_review_failures(tmp_path, changed)
    assert fails and "checklist" in fails[0]
    # co-changed artifact with all boxes checked -> clean
    _skill(tmp_path, "alpha", "Use when testing alpha widgets fail",
           checklist="checklist-20260706.md")
    changed += ["plugins/bitranox/skills/alpha/.skillwriter/checklist-20260706.md"]
    assert RG.skill_review_failures(tmp_path, changed) == []


def test_skill_review_rejects_unchecked_boxes(tmp_path):
    make_repo(tmp_path)
    _skill(tmp_path, "beta", "Use when beta gadgets misbehave under load",
           checklist="checklist-20260706.md", checked=False)
    changed = ["plugins/bitranox/skills/beta/SKILL.md",
               "plugins/bitranox/skills/beta/.skillwriter/checklist-20260706.md"]
    fails = RG.skill_review_failures(tmp_path, changed)
    assert fails and "unchecked" in fails[0]


def _checklist_body(root, name, body):
    _skill(root, name, "Use when gamma gizmos need a checklist body test")
    rel = f"plugins/bitranox/skills/{name}/.skillwriter/checklist-20261030.md"
    # The Decisions line comes FIRST: a body whose fence never closes would hide one appended after.
    write(root / rel, "Decisions: none - fixture\n" + body)
    return ["plugins/bitranox/skills/%s/SKILL.md" % name, rel]


@pytest.mark.parametrize("body", [
    # a quoted template line: the box is inside a code span, not a list item of its own
    "- [x] quoted the header template `- [ ] | open: <what>` verbatim\n",
    # a pattern named in prose
    "- [x] the matcher looks for '[ ]' after the bullet\n",
    # inside a fenced block, an example of an open item
    "- [x] example below\n\n```text\n- [ ] an open item as OPEN-WORK.md writes it\n```\n",
    "- [x] tilde fence too\n\n~~~\n* [ ] example\n~~~\n",
])
def test_skill_review_ignores_a_box_that_is_not_a_list_item_checkbox(tmp_path, body):
    make_repo(tmp_path)
    changed = _checklist_body(tmp_path, "gamma", body)
    assert RG.skill_review_failures(tmp_path, changed) == []


@pytest.mark.parametrize("body", [
    "- [ ] RED baseline\n",
    "  - [ ] nested and open\n",
    "* [ ] star bullet\n",
    "+ [ ] plus bullet\n",
    "1. [ ] numbered\n",
    "2) [ ] numbered with a paren\n",
    # a fence that never closes does not hide what follows it from the reader either way, and the
    # open box AFTER a closed fence is still open
    "```\n- [ ] in the fence\n```\n- [ ] after the fence\n",
])
def test_skill_review_still_rejects_an_open_list_item_checkbox(tmp_path, body):
    make_repo(tmp_path)
    changed = _checklist_body(tmp_path, "delta", body)
    fails = RG.skill_review_failures(tmp_path, changed)
    assert fails and "unchecked" in fails[0]


# --------------------------------------------------------------------------
# Table-padding waiver: a SKILL.md change that only re-pads tables needs no checklist
# --------------------------------------------------------------------------
#
# The reformat-md-tables hook rewrites a non-canonical table in every fresh worktree, and the
# checklist requirement then fires for a skill nobody edited. A re-pad changes nothing a reader or
# the router sees, so it is waived - but only when the gate PROVES it, line by line, against
# the merge-base with origin/master. Every test below that expects a refusal is a control for that
# proof.

_REAL_ROOT = Path(RG.__file__).resolve().parents[3]

PAD_ORIG = """---
name: alpha
description: Use when testing alpha widgets fail
---

# alpha

| Mistake | Fix |
|---|:---|
| a long cell here | short |
| b | the fix |

Prose line.

```text
| x | y |
|---|---|
```
"""

PAD_NEW = PAD_ORIG.replace(
    "| Mistake | Fix |\n|---|:---|\n| a long cell here | short |\n| b | the fix |\n",
    "| Mistake          | Fix     |\n"
    "|------------------|:--------|\n"
    "| a long cell here | short   |\n"
    "| b                | the fix |\n",
)


def _tool():
    tool = RG._table_checker(_REAL_ROOT)
    assert tool is not None, "the shipped reformat_tables.py must load"
    return tool


def _skill_with_formatter(root, text):
    make_repo(root)
    tool_dir = "plugins/bitranox/skills/docs-md-table-formatting"
    (root / tool_dir).mkdir(parents=True)
    shutil.copy(_REAL_ROOT / tool_dir / "reformat_tables.py", root / tool_dir / "reformat_tables.py")
    write(root / "plugins/bitranox/skills/alpha/SKILL.md", text)
    return ["plugins/bitranox/skills/alpha/SKILL.md"]


def test_the_fixture_re_pad_is_what_the_formatter_writes(tmp_path):
    # Control for every test below: PAD_NEW is canonical and PAD_ORIG is not, by the real tool.
    _skill_with_formatter(tmp_path, PAD_NEW)
    tool = _tool()
    assert tool.reformat_file(tmp_path / "plugins/bitranox/skills/alpha/SKILL.md", check_only=True) is False
    write(tmp_path / "plugins/bitranox/skills/alpha/SKILL.md", PAD_ORIG)
    assert tool.reformat_file(tmp_path / "plugins/bitranox/skills/alpha/SKILL.md", check_only=True) is True


def test_a_pure_table_re_pad_is_padding_only():
    assert RG.table_padding_problem(PAD_ORIG, PAD_NEW, _tool()) is None


def test_identical_text_is_padding_only():
    assert RG.table_padding_problem(PAD_ORIG, PAD_ORIG, _tool()) is None


@pytest.mark.parametrize("old,new,reason", [
    # A changed cell is content, however small: the control the user's decision asked for.
    (PAD_ORIG, PAD_NEW.replace("| b                |", "| c                |"), "cell"),
    # A cell whose words stay but whose inner spacing changes still renders differently.
    (PAD_ORIG, PAD_NEW.replace("| the fix |", "| the  fix|"), "cell"),
    # Alignment is rendering: a dropped colon moves the column.
    (PAD_ORIG, PAD_NEW.replace("|:--------|", "|---------|"), "alignment"),
    # A prose line is not a table row, padded or not.
    (PAD_ORIG, PAD_NEW.replace("Prose line.", "Prose  line."), "not a table row"),
    # A row moved into a blockquote or an indent changes the document's structure.
    (PAD_ORIG, PAD_NEW.replace("| b                |", "> | b              |"), "prefix"),
    # A table inside a non-markdown fence is literal text, so its spacing IS what the reader sees.
    (PAD_ORIG, PAD_NEW.replace("| x | y |", "| x   | y |"), "not a table row"),
    # An added row changes the line count.
    (PAD_ORIG, PAD_NEW.replace("| b                | the fix |\n",
                               "| b                | the fix |\n| c                | more    |\n"),
     "line count"),
    # Front matter is YAML the router reads, never a table, even when a line looks like a row.
    (PAD_ORIG.replace("---\n\n# alpha", "notes: |\n  | k | v |\n---\n\n# alpha"),
     PAD_NEW.replace("---\n\n# alpha", "notes: |\n  | k  | v |\n---\n\n# alpha"),
     "not a table row"),
], ids=["changed-cell", "inner-spacing", "alignment", "prose-line", "blockquote-prefix",
        "fenced-literal-table", "added-row", "front-matter-row"])
def test_anything_but_padding_is_reported_with_its_reason(old, new, reason):
    problem = RG.table_padding_problem(old, new, _tool())
    assert problem is not None and reason in problem, problem


def test_a_padded_change_is_waived_by_the_skill_review(tmp_path):
    changed = _skill_with_formatter(tmp_path, PAD_NEW)
    assert RG.skill_review_failures(tmp_path, changed, read_original=lambda rel: PAD_ORIG) == []


def test_a_changed_cell_still_demands_the_checklist_and_says_why(tmp_path):
    changed = _skill_with_formatter(tmp_path, PAD_NEW.replace("| short   |", "| shorter |"))
    fails = RG.skill_review_failures(tmp_path, changed, read_original=lambda rel: PAD_ORIG)
    assert len(fails) == 1
    assert "checklist" in fails[0] and "cell" in fails[0]


def test_a_re_pad_that_is_still_not_canonical_is_not_waived(tmp_path):
    # Padding-only against the original, yet not what the formatter writes: the hook would
    # rewrite it again in the next worktree, so it fixes nothing and is not the waived case.
    half = PAD_ORIG.replace("| b | the fix |", "| b  | the fix |")
    changed = _skill_with_formatter(tmp_path, half)
    fails = RG.skill_review_failures(tmp_path, changed, read_original=lambda rel: PAD_ORIG)
    assert len(fails) == 1 and "canonical" in fails[0]


def test_a_new_skill_with_no_original_is_not_waived(tmp_path):
    changed = _skill_with_formatter(tmp_path, PAD_NEW)
    fails = RG.skill_review_failures(tmp_path, changed, read_original=lambda rel: None)
    assert len(fails) == 1 and "no version at its merge-base" in fails[0], fails


def test_without_the_formatter_nothing_is_waived(tmp_path):
    make_repo(tmp_path)
    write(tmp_path / "plugins/bitranox/skills/alpha/SKILL.md", PAD_NEW)
    fails = RG.skill_review_failures(tmp_path, ["plugins/bitranox/skills/alpha/SKILL.md"],
                                     read_original=lambda rel: PAD_ORIG)
    assert len(fails) == 1 and "checklist" in fails[0]


def test_the_waiver_reads_origin_master_through_the_real_entry_point(tmp_path):
    """End to end through check_skill_review: the default reader is git, not the seam."""
    _skill_with_formatter(tmp_path, PAD_ORIG)
    _g(tmp_path, "init", "-q", ".")
    _g(tmp_path, "add", "-A")
    _g(tmp_path, "commit", "-qm", "base")
    _g(tmp_path, "update-ref", "refs/remotes/origin/master", "HEAD")
    skill = "plugins/bitranox/skills/alpha/SKILL.md"

    _stage(tmp_path, skill, PAD_NEW)          # staged: the gate judges what the commit ships
    assert RG.check_skill_review(tmp_path) == []

    _stage(tmp_path, skill, PAD_NEW.replace("| short   |", "| shorter |"))  # control: one cell
    fails = RG.check_skill_review(tmp_path)
    assert len(fails) == 1 and "cell" in fails[0]


def test_frontmatter_gate_sweeps_skills_the_change_never_touched(tmp_path):
    """Changed-only would reproduce the blind spot this check exists to close: the defects that
    prompted it survived precisely because nothing ever swept the whole set."""
    make_repo(tmp_path)
    _skill(tmp_path, "iota", "Use when hitting a recurring chore: finding a process and paths")
    fails = RG.check_frontmatter(tmp_path)            # the real entry point, no changed-list
    assert any("iota" in f for f in fails)


def test_frontmatter_gate_blocks_a_colon_that_breaks_the_yaml(tmp_path):
    """The commit gate must see what `cso_failures` cannot: the CSO rules read a description
    the regex recovered, so an invalid block passes them while a parser rejects the file."""
    make_repo(tmp_path)
    _skill(tmp_path, "zeta", "Use when hitting a recurring chore: finding a process and paths")
    changed = ["plugins/bitranox/skills/zeta/SKILL.md"]
    assert RG.cso_failures(tmp_path, changed) == []          # the old gate is blind to it
    fails = RG.frontmatter_failures(tmp_path)
    # Both routes fire: the parser rejects the block, and the stdlib colon rule names the key.
    assert any("the YAML parser rejects" in f for f in fails)
    assert any("not valid YAML" in f for f in fails)


def test_frontmatter_gate_blocks_a_second_front_matter(tmp_path):
    make_repo(tmp_path)
    _skill(tmp_path, "eta", "Use when gadget builds fail with linker errors on windows runners")
    md = tmp_path / "plugins/bitranox/skills/eta/SKILL.md"
    md.write_text(md.read_text(encoding="utf-8")
                  + "\n---\nname: smuggled\ndescription: A divergent description.\n---\n",
                  encoding="utf-8")
    fails = RG.frontmatter_failures(tmp_path)
    assert fails and "second front matter" in fails[0]


def test_frontmatter_gate_is_quiet_for_a_good_skill(tmp_path):
    make_repo(tmp_path)
    _skill(tmp_path, "theta", "Use when gadget builds fail with linker errors on windows runners")
    assert RG.frontmatter_failures(tmp_path) == []


def test_frontmatter_gate_is_quiet_when_the_repo_ships_no_skills(tmp_path):
    make_repo(tmp_path)
    assert RG.frontmatter_failures(tmp_path) == []


_GOOD_DESC = "Use when gadget builds fail with linker errors on windows runners"
_BAD_DESC = "Consolidates the store and prunes entries nightly"   # not trigger-first


def _committed_skill_repo(root):
    """A real repo whose HEAD ships two good skills, with origin/master at HEAD."""
    make_repo(root)
    _skill(root, "theta", _GOOD_DESC)
    _skill(root, "kappa", _GOOD_DESC)
    _g(root, "init", "-q", ".")
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "base")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    return root / "plugins/bitranox/skills/kappa/SKILL.md"


@pytest.mark.usefixtures("_bare_git_env")
def test_frontmatter_gate_ignores_an_unstaged_edit_an_unrelated_commit_does_not_ship(tmp_path):
    """[98]: a peer's half-done description edit, never staged, must not block another commit."""
    md = _committed_skill_repo(tmp_path)
    md.write_text(md.read_text(encoding="utf-8").replace(_GOOD_DESC, _BAD_DESC), encoding="utf-8")
    _stage(tmp_path, "unrelated.txt", "x\n")
    assert RG.check_frontmatter(tmp_path, stage=RG.STAGE_INDEX) == []
    # Control: the same edit staged ships, so the sweep refuses it by name.
    _g(tmp_path, "add", "plugins/bitranox/skills/kappa/SKILL.md")
    fails = RG.check_frontmatter(tmp_path, stage=RG.STAGE_INDEX)
    assert fails and all("kappa" in f for f in fails), fails


@pytest.mark.usefixtures("_bare_git_env")
def test_frontmatter_gate_on_a_push_reads_head_not_the_index(tmp_path):
    md = _committed_skill_repo(tmp_path)
    md.write_text(md.read_text(encoding="utf-8").replace(_GOOD_DESC, _BAD_DESC), encoding="utf-8")
    _g(tmp_path, "add", "-A")                    # staged, not committed: a push does not ship it
    assert RG.check_frontmatter(tmp_path, stage=RG.STAGE_HEAD) == []
    _g(tmp_path, "commit", "-qm", "bad")
    assert any("kappa" in f for f in RG.check_frontmatter(tmp_path, stage=RG.STAGE_HEAD))


@pytest.mark.usefixtures("_bare_git_env")
def test_frontmatter_gate_judges_what_a_commit_a_takes_from_disk(tmp_path):
    """`git commit -a` stages the unstaged edit itself, so it IS shipped and must be refused."""
    md = _committed_skill_repo(tmp_path)
    md.write_text(md.read_text(encoding="utf-8").replace(_GOOD_DESC, _BAD_DESC), encoding="utf-8")
    selection = RG.CommitSelection("all", where=str(tmp_path))
    assert any("kappa" in f for f in RG.check_frontmatter(tmp_path, stage=selection))


@pytest.mark.usefixtures("_bare_git_env")
def test_frontmatter_gate_skips_an_untracked_skill_and_still_sweeps_untouched_ones(tmp_path):
    _committed_skill_repo(tmp_path)
    _skill(tmp_path, "lambda", _BAD_DESC)        # a peer's new skill, never added
    assert RG.check_frontmatter(tmp_path, stage=RG.STAGE_INDEX) == []
    # The whole-dir sweep stands: a committed bad skill the change never touched is still found.
    _g(tmp_path, "add", "-A")
    _g(tmp_path, "commit", "-qm", "lambda")
    _stage(tmp_path, "unrelated.txt", "x\n")
    assert any("lambda" in f for f in RG.check_frontmatter(tmp_path, stage=RG.STAGE_INDEX))


def test_cso_lint_requires_trigger_first_description(tmp_path):
    make_repo(tmp_path)
    _skill(tmp_path, "gamma", "Consolidates the store and prunes entries nightly")
    fails = RG.cso_failures(tmp_path, ["plugins/bitranox/skills/gamma/SKILL.md"])
    assert fails and "Use when" in fails[0]
    _skill(tmp_path, "delta", "Use when gadget builds fail with linker errors on windows runners")
    assert RG.cso_failures(tmp_path, ["plugins/bitranox/skills/delta/SKILL.md"]) == []


def test_cso_lint_requires_derivable_keywords(tmp_path):
    make_repo(tmp_path)
    _skill(tmp_path, "epsilon", "Use when it is good to do so")   # no distinctive keywords
    fails = RG.cso_failures(tmp_path, ["plugins/bitranox/skills/epsilon/SKILL.md"])
    assert fails and "keyword" in fails[0]


def test_cso_lint_rejects_block_scalar_and_quoted_descriptions(tmp_path):
    # a `>-` block scalar and a quoted scalar both leak artifacts into the derived
    # catalog/router - the lint must name the scalar style, not misdiagnose trigger-first
    make_repo(tmp_path)
    d = tmp_path / "plugins/bitranox/skills/zeta"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(
        "---\nname: zeta\ndescription: >-\n  Use when zeta widgets explode under pressure loads\n---\n\n# z\n",
        encoding="utf-8")
    fails = RG.cso_failures(tmp_path, ["plugins/bitranox/skills/zeta/SKILL.md"])
    assert fails and "plain" in fails[0] and "scalar" in fails[0]

    _skill(tmp_path, "eta", '"Use when eta gadgets rust in coastal climates"')
    fails = RG.cso_failures(tmp_path, ["plugins/bitranox/skills/eta/SKILL.md"])
    assert fails and "plain" in fails[0] and "scalar" in fails[0]


# --------------------------------------------------------------------------
# Mirrored skills: a skill that also ships from its own tool repo
# --------------------------------------------------------------------------


MIRROR_BODY = """---
name: coding-python-thing
description: Use when doing the thing.
---

# Doing the thing (coding-python-thing)

One paragraph of content.
"""

TWIN_BODY = """---
name: python-thing
description: Use when doing the thing.
---

# Doing the thing (python-thing)

> The `thing` repo is itself a Claude Code plugin/marketplace. Install this skill
> anywhere with `/plugin marketplace add bitranox/thing` then `/plugin install thing`.
> It is also mirrored in the central bitranox marketplace as `coding-python-thing`.

One paragraph of content.
"""


def test_the_name_line_the_h1_and_the_self_install_note_are_not_drift():
    # Each copy uses its own repo's skill name in both places, and only the tool repo's
    # copy tells the reader to add that marketplace. Reporting those would make the
    # check cry wolf on every pair, every time.
    assert RG.normalise_mirror(MIRROR_BODY) == RG.normalise_mirror(TWIN_BODY)


def test_a_multi_line_self_install_blockquote_is_dropped_whole():
    # A line-at-a-time rule leaves the continuation lines behind and reports them as
    # drift; this is the shape that actually ships in igittigitt and btx_lib_mail.
    normalised = RG.normalise_mirror(TWIN_BODY)

    assert "marketplace add" not in normalised
    assert "mirrored in the central" not in normalised
    assert "One paragraph of content." in normalised


def test_only_a_trailing_parenthetical_on_a_hash_line_is_erased_not_a_renamed_h1():
    """Pins the rule CLAUDE.md states: the H1's TEXT must match its twin verbatim.

    A mirror author who reads "the name echoed in the H1" renames the H1 to the skill's own
    name, and the gate then reports drift. What is erased is a trailing parenthetical, on
    every `# ` line and whatever it holds; anything else on that line is content.
    """
    base = "---\nname: a\n---\n\n# Doing it (a)\n\nbody\n\n```bash\n# install it (optional)\n```\n"
    same = RG.normalise_mirror(base)

    assert RG.normalise_mirror(base.replace("# Doing it (a)", "# b")) != same
    assert RG.normalise_mirror(base.replace(" (a)", "")) != same
    assert RG.normalise_mirror(base.replace("Doing it (a)", "Done it (a)")) != same
    assert RG.normalise_mirror(base.replace("(a)", "(any words at all)")) == same
    assert RG.normalise_mirror(base.replace("(optional)", "(required)")) == same
    assert RG.normalise_mirror(base.replace("body", "BODY")) != same  # control: content is drift


def test_the_drift_message_names_the_h1_divergence_as_the_code_applies_it(tmp_path, monkeypatch):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md",
          TWIN_BODY.replace("One paragraph", "A DIFFERENT paragraph"))

    fails = RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING)

    assert "a trailing `(<name>)` on the H1" in fails[0]
    assert "name/H1/self-install" not in fails[0]


def test_a_blockquote_that_is_not_the_self_install_note_is_kept() -> None:
    quoted = TWIN_BODY.replace("> The `thing` repo", "> A quote worth keeping").replace(
        "> anywhere with `/plugin marketplace add bitranox/thing` then `/plugin install thing`.\n", ""
    ).replace("> It is also mirrored in the central bitranox marketplace as `coding-python-thing`.\n", "")

    assert "A quote worth keeping" in RG.normalise_mirror(quoted)


def test_changed_content_is_reported_as_drift(tmp_path, monkeypatch):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md",
          TWIN_BODY.replace("One paragraph", "A DIFFERENT paragraph"))

    fails = RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING)

    assert len(fails) == 1
    assert "libs/thing/skills/python-thing" in fails[0]
    assert "DIFFERENT" in fails[0]


def test_an_identical_pair_reports_nothing(tmp_path, monkeypatch):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_a_drifted_reference_file_is_reported(tmp_path, monkeypatch):
    """A mirrored skill is a DIRECTORY, and several pairs ship references/ or scripts/.

    Comparing only SKILL.md let three changed files in one pair sit unreported while the gate
    printed "in sync" - the worst shape a check can have, because the answer is the one you wanted.
    """
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "references" / "api.md", "one\n")
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "references" / "api.md", "TWO\n")

    fails = RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING)

    assert len(fails) == 1
    assert "references/api.md" in fails[0]


def test_a_file_present_on_only_one_side_is_reported(tmp_path, monkeypatch):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "scripts" / "tool.py", "print(1)\n")
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)

    fails = RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING)

    assert len(fails) == 1
    assert "scripts/tool.py" in fails[0]


def test_the_skillwriter_artifact_and_pycache_are_not_compared(tmp_path, monkeypatch):
    """The review artifact is the marketplace's own commit receipt and never ships to the twin;
    __pycache__ is build output. Comparing either would fail every pair permanently."""
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    here = root / "plugins" / "bitranox" / "skills" / "coding-python-thing"
    write(here / "SKILL.md", MIRROR_BODY)
    write(here / ".skillwriter" / "checklist-20260101.md", "- [x] done\n")
    write(here / "scripts" / "__pycache__" / "tool.cpython-313.pyc", "bytes\n")
    write(here / ".pytest_cache" / "v" / "cache" / "lastfailed", "{}\n")
    write(here / ".ruff_cache" / "0.14.0" / "blob", "bytes\n")
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_an_identical_directory_pair_reports_nothing(tmp_path, monkeypatch):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "references" / "api.md", "same\n")
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "references" / "api.md", "same\n")

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_a_twin_that_is_not_checked_out_is_skipped_not_failed(tmp_path, monkeypatch):
    # Another machine has the marketplace without the tool repos. Failing there would
    # block every commit for a contributor who cannot possibly fix it.
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)

    absent = {"coding-python-thing": "libs/absent/skills/python-thing"}
    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=absent) == []


def test_no_public_tree_means_no_comparison(tmp_path):
    root = tmp_path / "elsewhere" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)

    assert RG.mirror_failures(root, set(RG.MIRRORED_SKILLS), mirrors=RG.MIRRORED_SKILLS) == []



# --- each side is compared at its NEWEST text, not at whatever a checkout happens to hold --------
#
# Measured 2026-10-02: the main marketplace checkout sat 16 commits behind origin under another
# session's uncommitted work, so a tool repo whose skill matched origin/master exactly was blocked
# with DRIFT, no bypass. The same staleness also hides real drift: a stale checkout agrees with a
# stale twin while origin has moved on. A file edited locally (uncommitted, or committed since the
# fork point) is the newest text; every other file is read from the published origin ref.

NEW_TEXT = MIRROR_BODY.replace("One paragraph", "The NEWER paragraph")
NEW_TWIN = TWIN_BODY.replace("One paragraph", "The NEWER paragraph")


def _g(cwd, *args):
    out = subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args],
                         cwd=str(cwd), capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def _repo_behind_origin(top, rel, old, new):
    """A repo whose HEAD holds ``old`` at ``rel`` while its origin/master already holds ``new``."""
    write(top / rel, old)
    _g(top, "init", "-q", ".")
    _g(top, "add", "-A")
    _g(top, "commit", "-qm", "old")
    write(top / rel, new)
    _g(top, "commit", "-qam", "new")
    _g(top, "update-ref", "refs/remotes/origin/master", "HEAD")
    _g(top, "reset", "-q", "--hard", "HEAD~1")


def _stale_pair(tmp_path, twin_body):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    _repo_behind_origin(root, "plugins/bitranox/skills/coding-python-thing/SKILL.md", MIRROR_BODY, NEW_TEXT)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", twin_body)
    return public, root


def test_a_marketplace_checkout_behind_origin_does_not_report_false_drift(tmp_path, monkeypatch):
    _public, root = _stale_pair(tmp_path, NEW_TWIN)

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_a_stale_checkout_cannot_hide_drift_from_the_published_text(tmp_path, monkeypatch):
    _public, root = _stale_pair(tmp_path, TWIN_BODY)

    fails = RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING)

    assert len(fails) == 1 and "NEWER" in fails[0]


def test_an_uncommitted_marketplace_edit_is_the_newest_text(tmp_path, monkeypatch):
    # The sync in progress: the twin was edited and the marketplace copy is being edited to match,
    # in a checkout that is behind. The local edit wins over origin for that file.
    _public, root = _stale_pair(tmp_path, TWIN_BODY.replace("One paragraph", "LOCAL paragraph"))
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md",
          MIRROR_BODY.replace("One paragraph", "LOCAL paragraph"))

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_a_file_published_upstream_but_missing_from_a_stale_checkout_is_compared(tmp_path, monkeypatch):
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    skill = "plugins/bitranox/skills/coding-python-thing"
    write(root / skill / "SKILL.md", MIRROR_BODY)
    _g(root, "init", "-q", ".")
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "old")
    write(root / skill / "references" / "extra.md", "published later\n")
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "new")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    _g(root, "reset", "-q", "--hard", "HEAD~1")
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "references" / "extra.md", "published later\n")

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_a_tool_repo_checkout_behind_its_origin_is_read_at_its_newest_text(tmp_path, monkeypatch):
    # The same staleness on the other side of the pair.
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", NEW_TEXT)
    _repo_behind_origin(public / "libs" / "thing", "skills/python-thing/SKILL.md", TWIN_BODY, NEW_TWIN)

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_a_file_moved_locally_is_not_read_back_under_its_old_name(tmp_path, monkeypatch):
    # With rename detection on, a diff lists only the NEW name of a moved file, so the old name
    # looked unedited and was read back from origin as a file that still exists.
    public = tmp_path / "public"
    root = public / "KI" / "bitranox-skills"
    skill = root / "plugins" / "bitranox" / "skills" / "coding-python-thing"
    write(skill / "SKILL.md", MIRROR_BODY)
    write(skill / "references" / "old.md", "moved\n")
    _g(root, "init", "-q", ".")
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "base")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    _g(root, "mv", "plugins/bitranox/skills/coding-python-thing/references/old.md",
       "plugins/bitranox/skills/coding-python-thing/references/new.md")
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "references" / "new.md", "moved\n")

    assert RG.mirror_failures(root, {"coding-python-thing"}, mirrors=THING) == []


def test_the_tool_repo_commit_gate_passes_a_pair_in_sync_on_origin(tmp_path, monkeypatch, capsys):
    # The measured incident, through the entry point that blocked it.
    public, _root = _stale_pair(tmp_path, NEW_TWIN)

    assert RG.gate_tool_repo_mirror(public / "libs" / "thing", mirrors=THING) == 0
    assert "DRIFT" not in capsys.readouterr().err


def test_every_mirrored_entry_names_a_real_marketplace_skill():
    # A manifest key that no longer matches a skill dir would silently stop checking that
    # pair - the exact rot this check exists to catch.
    here = Path(RG.__file__).resolve().parent.parent / "skills"
    missing = [name for name in RG.MIRRORED_SKILLS if not (here / name / "SKILL.md").is_file()]

    assert missing == [], "MIRRORED_SKILLS names a skill that does not exist: %s" % missing


def _mirror_tree(tmp_path, twin_body=TWIN_BODY):
    """A public/ tree with the marketplace and one tool repo that mirrors a skill."""
    public = tmp_path / "public"
    write(public / "KI" / "bitranox-skills" / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md",
          MIRROR_BODY)
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", twin_body)
    return public


def test_mirror_of_reports_in_sync_for_the_repo_it_is_run_in(tmp_path, monkeypatch, capsys):
    public = _mirror_tree(tmp_path)

    rc = RG.audit_mirror_of(public / "libs" / "thing", mirrors=THING)

    assert rc == 0
    assert "in sync" in capsys.readouterr().out


def test_mirror_of_fails_on_drift_in_the_repo_it_is_run_in(tmp_path, monkeypatch, capsys):
    public = _mirror_tree(tmp_path, TWIN_BODY.replace("One paragraph", "A DIFFERENT paragraph"))

    rc = RG.audit_mirror_of(public / "libs" / "thing", mirrors=THING)
    out = capsys.readouterr().out

    assert rc == 1
    assert "DRIFT" in out and "DIFFERENT" in out


def test_mirror_of_is_silent_and_green_where_there_is_nothing_to_compare(tmp_path, monkeypatch, capsys):
    # A release pipeline runs this in EVERY repo, so the three "not applicable" cases
    # must pass rather than block: no mirrored skill here, no marketplace checkout, no
    # public/ tree at all.
    public = _mirror_tree(tmp_path)
    (public / "libs" / "other").mkdir(parents=True)

    assert RG.audit_mirror_of(public / "libs" / "other", mirrors=THING) == 0
    assert "ships no skill mirrored" in capsys.readouterr().out

    bare = tmp_path / "public" / "libs" / "thing"
    import shutil

    shutil.rmtree(public / "KI")
    assert RG.audit_mirror_of(bare, mirrors=THING) == 0
    assert "no bitranox-skills checkout" in capsys.readouterr().out

    assert RG.audit_mirror_of(tmp_path / "nowhere", mirrors=THING) == 0
    assert "no public/ tree" in capsys.readouterr().out


def test_mirror_of_dispatches_from_the_command_line(tmp_path, monkeypatch):
    public = _mirror_tree(tmp_path)
    monkeypatch.setattr(sys, "argv", ["repo-gate.py", "--mirror-of", str(public / "libs" / "thing")])

    assert RG.main(parts=_parts()) == 0


def test_a_twin_that_the_manifest_does_not_list_is_reported(tmp_path, monkeypatch):
    # The manifest is hand-maintained, and a missing entry is invisible: it simply stops
    # checking that pair. coding-python-layered-config went unchecked exactly that way.
    public = _mirror_tree(tmp_path)

    found = RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors={})

    assert found == [("coding-python-thing", "libs/thing/skills/python-thing")]


def test_a_listed_twin_is_not_reported_as_unlisted(tmp_path, monkeypatch):
    public = _mirror_tree(tmp_path)

    assert RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors=THING) == []


def test_a_repo_skill_with_its_own_description_is_not_a_mirror(tmp_path, monkeypatch):
    # Matching on the description is what makes this reliable; an unrelated skill that
    # merely lives in a tool repo must not be reported as somebody's twin.
    public = _mirror_tree(tmp_path)
    write(public / "libs" / "other" / "skills" / "unrelated" / "SKILL.md",
          "---\nname: unrelated\ndescription: Use when doing something else entirely.\n---\n")

    assert RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors=THING) == []


def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                    *args], cwd=cwd, check=True, capture_output=True)


def _linked_worktree(public, name):
    """Make libs/thing a real repo and add a linked worktree of it at libs/<name>, as a peer does."""
    repo = public / "libs" / "thing"
    _git("init", "-q", cwd=repo)
    _git("add", "-A", cwd=repo)
    _git("commit", "-q", "-m", "init", cwd=repo)
    _git("worktree", "add", "-q", "-b", name, str(public / "libs" / name), cwd=repo)
    return public / "libs" / name


def test_a_linked_worktree_of_a_listed_twin_repo_is_not_reported(tmp_path, monkeypatch):
    # A peer's `git worktree add` beside a listed tool repo carries the same skill. It is the
    # same twin checked out twice, not an unlisted one, and reporting it made --mirrors exit 1.
    public = _mirror_tree(tmp_path)
    _linked_worktree(public, "thing-wt150")

    assert RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors=THING) == []


def test_a_linked_worktree_with_a_relative_gitdir_is_not_reported(tmp_path, monkeypatch):
    # git writes a relative gitdir under worktree.useRelativePaths; it resolves against the worktree.
    public = _mirror_tree(tmp_path)
    wt = _linked_worktree(public, "thing-wt150")
    # git for Windows marks this file hidden, and Windows refuses a truncating write to a
    # hidden file (PermissionError), so replace it rather than overwrite it.
    (wt / ".git").unlink()
    (wt / ".git").write_text("gitdir: ../thing/.git/worktrees/thing-wt150\n", encoding="utf-8")

    assert RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors=THING) == []


def test_a_linked_worktree_of_an_unlisted_twin_repo_is_still_reported(tmp_path, monkeypatch):
    public = _mirror_tree(tmp_path)
    _linked_worktree(public, "thing-wt150")

    found = RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors={})

    assert found == [("coding-python-thing", "libs/thing/skills/python-thing"),
                     ("coding-python-thing", "libs/thing-wt150/skills/python-thing")]


def test_a_separate_clone_of_a_listed_twin_repo_is_still_reported(tmp_path, monkeypatch):
    # A clone has its own .git directory: nothing ties it to the listed repo, so it stays visible.
    public = _mirror_tree(tmp_path)
    _linked_worktree(public, "thing-wt150")
    _git("clone", "-q", str(public / "libs" / "thing"), str(public / "libs" / "thing-copy"), cwd=public)

    found = RG.unlisted_mirrors(public / "KI" / "bitranox-skills", public, mirrors=THING)

    assert found == [("coding-python-thing", "libs/thing-copy/skills/python-thing")]


def test_every_manifest_entry_points_at_a_real_twin_on_this_machine():
    # Guards the other direction: an entry whose path no longer exists silently degrades
    # to "skipped forever". Only meaningful where the fleet is checked out.
    here = Path(RG.__file__).resolve()
    public = next((p for p in here.parents if p.name == "public"), None)
    if public is None:
        pytest.skip("not inside the shared public/ tree")
    missing = [rel for rel in RG.MIRRORED_SKILLS.values() if not (public / rel / "SKILL.md").is_file()]
    assert missing == [], "MIRRORED_SKILLS points at a twin that does not exist: %s" % missing


# --------------------------------------------------------------------------
# The tool-repo side of the gate: a mirrored skill edited in ITS OWN repo
# --------------------------------------------------------------------------


def _tool_repo_commit(monkeypatch, public, repo, command="git commit -m x"):
    """Drive hook mode as though the commit happened inside a tool repo, the session sitting there.

    A tree that is not a repository yet becomes one with everything STAGED and nothing committed,
    so the commit ships every file of its skill, the shape these fixtures stand for. ``public`` is
    the tree the gate is expected to find above ``repo`` by itself."""
    assert repo.resolve().is_relative_to(public.resolve())
    if not (repo / ".git").exists():
        _init_git(repo)
        _g(repo, "add", "-A")
    monkeypatch.chdir(repo)
    _hook_stdin(monkeypatch, command)


def test_a_commit_in_a_tool_repo_blocks_when_its_mirror_has_drifted(tmp_path, monkeypatch, capsys):
    # The asymmetry this closes: the gate already fires on every git commit, but used to
    # return 0 in any repo that is not the marketplace - so editing a mirrored skill in
    # its OWN repo was unguarded. Measured twice in practice: the network-probe mirror
    # described a subsystem as absent two releases after it shipped.
    public = _mirror_tree(tmp_path, twin_body=TWIN_BODY.replace(
        "One paragraph of content.", "DRIFTED: a capability the mirror never heard of."))
    _tool_repo_commit(monkeypatch, public, public / "libs" / "thing")

    assert RG.main(parts=_parts()) == 2
    # Everything actionable goes to STDERR: on a PreToolUse exit 2 that is the channel the model
    # reads, and stdout is not shown. The table and the diff used to go to stdout, leaving the
    # model a generic "blocked" line and no way to see what drifted.
    printed = capsys.readouterr()
    assert "DRIFT" in printed.err and "DRIFTED: a capability" in printed.err
    assert "blocked" in printed.err
    assert printed.out == ""


def test_a_commit_in_a_tool_repo_passes_when_the_mirror_is_in_sync(tmp_path, monkeypatch):
    public = _mirror_tree(tmp_path)
    _tool_repo_commit(monkeypatch, public, public / "libs" / "thing")

    assert RG.main(parts=_parts()) == 0


def _tagged_tool_repo(repo):
    """Make `repo` a git repository with tag `v1.0`, branch `main`, and `both` as tag AND branch."""
    def git(*args):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "README").write_text("x\n", encoding="utf-8")
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    git("tag", "v1.0")
    git("tag", "both")
    git("branch", "both")
    return repo


@pytest.mark.parametrize("command", [
    "git push origin v1.0",
    "git push origin refs/tags/v1.0",
    "git push --tags",
    "git push origin --tags",
    "git push origin +v1.0",
    "git push origin v1.0:refs/tags/v1.0",
    "git push origin :refs/tags/v1.0",
    "git push origin :v1.0",                      # deletes the remote tag
    "git push --delete origin v1.0",
    "git -c core.quotePath=false push origin v1.0",
    "git push -o ci.skip origin v1.0",
    # A redirection is the shell's, not a refspec ([880]): read as one, `2>&1` named no tag, so a
    # release's tag push was refused as a branch push. The four probe forms, then the other spellings.
    "git push origin refs/tags/v1.0",
    "git push origin refs/tags/v1.0 | tail -3",
    "git push origin refs/tags/v1.0 2>&1",
    "git push origin refs/tags/v1.0 > push.log",
    "git push origin v1.0 >/dev/null 2>&1",
    "git push origin v1.0 &> push.log",
    "git push origin v1.0 >> push.log 2>&1",
    "git push origin v1.0 2> err.log",
    "git push origin v1.0 < /dev/null",
    "git push origin v1.0 2>&1 | tail -3",
])
def test_a_push_of_tags_only_is_recognised(tmp_path, command):
    # The tool repo's release order pushes the TAG first, so PyPI publishes the version the
    # SKILL.md floors name, and syncs the marketplace twin only after that. A tag ships no
    # SKILL.md to installers (the marketplace serves the default branch), so gating it on the
    # mirror deadlocks the release: the twin may not name an unpublished version, and the tag
    # that publishes it may not be pushed while the twin differs.
    repo = _tagged_tool_repo(tmp_path / "repo")
    assert RG.pushes_only_tags(command, repo) is True


@pytest.mark.parametrize("command", [
    "git push",                                   # the default push sends a branch
    "git push origin",
    "git push origin main",
    "git push origin v1.0 main",                  # one tag, one branch
    "git push origin HEAD",
    "git push origin both",                       # a tag AND a branch of that name: ambiguous
    "git push origin v9.9",                       # resolves to nothing: fail closed
    "git push --follow-tags origin main",
    "git push --all origin",
    "git push --all --tags origin",               # every branch AND every tag
    "git push --branches --tags origin",
    "git push --mirror origin",
    "git push origin :main",                      # deletes a branch
    "git push --tags origin main",
    "git commit -m x && git push origin v1.0",    # the commit is still gated
    "git push origin v1.0 && git push origin main",
    "git push origin v1.0:refs/heads/v1.0",       # a tag pushed INTO a branch
    "git status",                                 # no push at all
    "git push origin main 2>&1",                  # a redirection does not hide the branch
    "git push origin main > push.log",
    "git push origin v1.0 main >/dev/null 2>&1",
    "git push > push.log 2>&1",                   # the default push, redirected
])
def test_a_push_that_can_carry_a_branch_is_not_tags_only(tmp_path, command):
    repo = _tagged_tool_repo(tmp_path / "repo")
    assert RG.pushes_only_tags(command, repo) is False


def test_a_tag_push_in_a_tool_repo_passes_while_its_mirror_has_drifted(tmp_path, monkeypatch, capsys):
    public = _mirror_tree(tmp_path, twin_body=TWIN_BODY.replace(
        "One paragraph of content.", "DRIFTED: a capability the mirror never heard of."))
    repo = _tagged_tool_repo(public / "libs" / "thing")
    _tool_repo_commit(monkeypatch, public, repo, command="git push origin v1.0")

    assert RG.main(parts=_parts()) == 0
    # Not a silent pass: the model is told the mirror was not checked, and why.
    assert "only tags" in capsys.readouterr().out


def test_a_branch_push_in_a_tool_repo_still_blocks_on_a_drifted_mirror(tmp_path, monkeypatch):
    public = _mirror_tree(tmp_path, twin_body=TWIN_BODY.replace(
        "One paragraph of content.", "DRIFTED: a capability the mirror never heard of."))
    repo = _tagged_tool_repo(public / "libs" / "thing")
    _tool_repo_commit(monkeypatch, public, repo, command="git push origin main")

    assert RG.main(parts=_parts()) == 2


def test_a_repo_that_ships_no_mirrored_skill_is_still_silent(tmp_path, monkeypatch, capsys):
    # The gate must not start narrating in every unrelated repo on the machine.
    public = _mirror_tree(tmp_path)
    _tool_repo_commit(monkeypatch, public, public / "libs" / "unrelated")

    assert RG.main(parts=_parts()) == 0
    assert capsys.readouterr().out == ""


def test_a_non_commit_command_in_a_tool_repo_is_not_checked(tmp_path, monkeypatch):
    public = _mirror_tree(tmp_path, twin_body=TWIN_BODY.replace(
        "One paragraph of content.", "DRIFTED: a capability the mirror never heard of."))
    _tool_repo_commit(monkeypatch, public, public / "libs" / "thing", command="git status")

    assert RG.main(parts=_parts()) == 0


def test_a_missing_marketplace_checkout_says_so_instead_of_passing_silently(tmp_path, monkeypatch, capsys):
    # THE failure mode that would make this whole guard worthless: with no marketplace
    # on the machine there is nothing to compare, and a bare exit 0 is indistinguishable
    # from "in sync". It must pass - blocking would break anyone without the checkout -
    # but it has to SAY it could not check, on the channel the model actually reads.
    public = tmp_path / "public"
    write(public / "libs" / "thing" / "skills" / "python-thing" / "SKILL.md", TWIN_BODY)
    _tool_repo_commit(monkeypatch, public, public / "libs" / "thing")

    assert RG.main(parts=_parts()) == 0
    printed = capsys.readouterr().out
    assert "additionalContext" in printed, "an unverifiable mirror must reach the model, not exit 0 in silence"
    assert "could not" in printed.lower() or "nothing to compare" in printed.lower()


# --- the commit and push gates read what the change SHIPS, never another session's edit ---------
#
# User decision 2026-10-05 (contribs #78/#84, #110/#111): the side being committed is read at its
# index on a commit and at HEAD on a push; the OTHER side at its published ref plus what it
# committed since forking from it. Newest text on both sides (the audits' reading) judged a
# tool-repo commit against another session's half-done marketplace edit (#84), and judged the
# committing repo by an unstaged edit its commit does not even carry (#111).

MP_SKILL = "plugins/bitranox/skills/coding-python-thing/SKILL.md"
TW_SKILL = "skills/python-thing/SKILL.md"
IN_PROGRESS = "An IN-PROGRESS paragraph nobody committed."


def _published_pair(tmp_path):
    """Marketplace and tool repo, both git, committed in sync and published (origin/master)."""
    public = tmp_path / "public"
    root, tool = public / "KI" / "bitranox-skills", public / "libs" / "thing"
    for top, rel, body in ((root, MP_SKILL, MIRROR_BODY), (tool, TW_SKILL, TWIN_BODY)):
        write(top / rel, body)
        _g(top, "init", "-q", ".")
        _g(top, "add", "-A")
        _g(top, "commit", "-qm", "base")
        _g(top, "update-ref", "refs/remotes/origin/master", "HEAD")
    return public, root, tool


def _drift(path, body):
    write(path, body.replace("One paragraph of content.", IN_PROGRESS))


def _touch_marketplace_skill(root):
    """Stage a change to the marketplace skill that is not drift (the H1 parenthetical is erased)."""
    write(root / MP_SKILL, MIRROR_BODY.replace("(coding-python-thing)", "(renamed)"))
    _g(root, "add", "-A")


def test_a_marketplace_commit_is_not_judged_against_an_uncommitted_tool_repo_edit(tmp_path, monkeypatch,
                                                                                   capsys):
    _public, root, tool = _published_pair(tmp_path)
    _drift(tool / TW_SKILL, TWIN_BODY)                      # another session, mid-edit, uncommitted
    _touch_marketplace_skill(root)

    assert RG.check_skill_mirrors(root, mirrors=THING) == []
    # The audit still reads newest text on both sides, so the edit in progress is reported there.
    assert RG.audit_mirrors(root, mirrors=THING) == 1
    assert IN_PROGRESS in capsys.readouterr().out


def test_a_tool_repo_edit_committed_since_its_fork_does_count(tmp_path, monkeypatch):
    # Control for the arm above: COMMITTED work in the other repo is part of what it ships.
    _public, root, tool = _published_pair(tmp_path)
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "drift")
    _touch_marketplace_skill(root)

    fails = RG.check_skill_mirrors(root, mirrors=THING)

    assert len(fails) == 1 and IN_PROGRESS in fails[0]


def test_a_tool_repo_commit_is_not_judged_against_an_uncommitted_marketplace_edit(tmp_path, monkeypatch,
                                                                                   capsys):
    public, root, tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)                    # the #84 incident: the marketplace mid-edit
    _touch_tool_skill(tool)                                 # the commit ships the skill, so it is compared
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 0
    assert "DRIFT" not in capsys.readouterr().err
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["repo-gate.py", "--mirror-of", str(tool)])
    assert RG.main(parts=_parts()) == 1                                   # the audit still sees it


def test_the_tool_repo_commit_gate_reads_the_index_not_an_unstaged_edit(tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    _touch_tool_skill(tool)                                 # the commit ships the skill, so it is compared
    _drift(tool / TW_SKILL, TWIN_BODY)                      # unstaged: this commit does not carry it
    _tool_repo_commit(monkeypatch, public, tool)
    assert RG.main(parts=_parts()) == 0

    _g(tool, "add", "-A")                                   # staged: it does
    write(tool / TW_SKILL, TWIN_BODY)                       # and the working tree no longer shows it
    _tool_repo_commit(monkeypatch, public, tool)
    assert RG.main(parts=_parts()) == 2
    assert IN_PROGRESS in capsys.readouterr().err


def test_the_marketplace_commit_gate_reads_the_index_not_an_unstaged_edit(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    assert RG.check_skill_mirrors(root, mirrors=THING) == []

    _g(root, "add", "-A")
    write(root / MP_SKILL, MIRROR_BODY)
    fails = RG.check_skill_mirrors(root, mirrors=THING)
    assert len(fails) == 1 and IN_PROGRESS in fails[0]


def test_the_push_gate_reads_head_not_the_index(tmp_path, monkeypatch, capsys):
    public, _root, tool = _published_pair(tmp_path)
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")                                   # staged but not committed: not pushed
    _tool_repo_commit(monkeypatch, public, tool, command="git push")
    assert RG.main(parts=_parts()) == 0

    _g(tool, "commit", "-qm", "drift")
    _tool_repo_commit(monkeypatch, public, tool, command="git push")
    assert RG.main(parts=_parts()) == 2
    assert IN_PROGRESS in capsys.readouterr().err


def test_pre_push_reads_the_marketplace_at_head(tmp_path, monkeypatch, capsys):
    _public, root, _tool = _published_pair(tmp_path)
    make_repo(root)
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "repo")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", "-A")                                   # staged, not committed: not pushed
    monkeypatch.chdir(root)
    _cli(monkeypatch, "--pre-push", "--no-pytest")

    RG.main(parts=_parts())
    assert "drifted from its twin" not in capsys.readouterr().err
    _g(root, "commit", "-qm", "drift")
    RG.main(parts=_parts())
    assert "drifted from its twin" in capsys.readouterr().err


# --- the commit gate checks the skills a commit SHIPS, not every skill that differs anywhere ------
#
# Measured 2026-10-24 ([740]): an OPEN-WORK.md-only commit was refused as DRIFT because a mirrored
# skill had an UNSTAGED edit, and before that because a peer's UNPUSHED commit had drifted one.
# Neither is in that commit, and pre-existing drift elsewhere must not block an unrelated commit.
# A commit counts the skills its own selection changes against HEAD; a push the skills its commits
# change since origin/master. A skill counts as changed when any file under it does.

def _unstaged_skill_edit(root):
    """An unstaged edit of the marketplace skill that is not itself drift (the H1 parenthetical)."""
    write(root / MP_SKILL, MIRROR_BODY.replace("(coding-python-thing)", "(renamed)"))


@pytest.mark.parametrize("command", ["git commit -m x", "git commit -m x -- README.md",
                                     "git commit -m x -i README.md"])
def test_an_unstaged_skill_edit_does_not_put_pre_existing_drift_into_an_unrelated_commit(
        tmp_path, monkeypatch, command):
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)                                       # drift this commit did not make
    _unstaged_skill_edit(root)
    write(root / "README.md", "readme\n")
    _g(root, "add", "README.md")

    stage = RG.mirror_stage(command, "Bash", str(root))
    assert RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING) == []


@pytest.mark.parametrize("command", ["git commit -m x", f"git commit -m x -- README.md {MP_SKILL}",
                                     "git commit -qam x"])
def test_a_commit_that_ships_the_drifted_skill_is_still_refused(tmp_path, monkeypatch, command):
    # The negative of the arm above: the same tree, with the skill's edit in what the commit takes.
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _unstaged_skill_edit(root)
    write(root / "README.md", "readme\n")
    _g(root, "add", "README.md")
    if command == "git commit -m x":                        # the others take the edit from disk
        _g(root, "add", MP_SKILL)

    stage = RG.mirror_stage(command, "Bash", str(root))
    fails = RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING)
    assert len(fails) == 1 and "coding-python-thing" in fails[0]


def test_an_unpushed_drift_does_not_block_an_unrelated_commit_but_blocks_the_push(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "a peer's commit, not pushed yet")
    write(root / "OPEN-WORK.md", "- an item\n")
    _g(root, "add", "OPEN-WORK.md")

    assert RG.check_skill_mirrors(root, stage=RG.STAGE_INDEX, notices=[], mirrors=THING) == []
    assert len(RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=[], mirrors=THING)) == 1


def test_a_commit_that_is_pushed_in_the_same_command_counts_the_unpushed_commits(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "unpushed")
    write(root / "OPEN-WORK.md", "- an item\n")
    _g(root, "add", "OPEN-WORK.md")

    fails = RG.check_skill_mirrors(root, stage=RG.STAGE_INDEX, notices=[], publishes=True, mirrors=THING)
    assert len(fails) == 1 and IN_PROGRESS in fails[0]


@pytest.mark.parametrize("command, publishes", [
    ("git commit -m x", False),
    ("git commit -m x && git push", True),
    ("git commit -m x && gh pr create --fill", True),
    ("git push", True),
    ("git commit -m x <<'EOF'\ngit push\nEOF", False),
])
def test_command_publishes_names_a_push_or_a_pr(command, publishes):
    assert RG.command_publishes(command, "Bash") is publishes


# The tool-repo side asks the same question ([800]): it used to check EVERY mirrored skill the tool
# repo owns on every commit, so a commit touching only a README was refused over a twin it did not
# change. A commit counts what its own selection changes against HEAD; a push what its commits
# change since the published ref.

def _touch_tool_skill(top):
    """Stage a change to the tool repo's skill that is not itself drift (the H1 parenthetical)."""
    path = top / TW_SKILL
    write(path, path.read_text(encoding="utf-8").replace("(python-thing)", "(renamed)"))
    _g(top, "add", TW_SKILL)


def _marketplace_moved_ahead(root):
    """The marketplace commits an edit the tool repo has not caught up with: drift this repo did not make."""
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "the marketplace moved ahead")


def test_an_unrelated_tool_repo_commit_passes_beside_a_drifted_twin(tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    _marketplace_moved_ahead(root)
    write(tool / "README.md", "readme\n")
    _g(tool, "add", "README.md")
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 0
    assert "DRIFT" not in capsys.readouterr().err


def test_a_tool_repo_commit_that_ships_the_drifted_skill_is_still_refused(tmp_path, monkeypatch, capsys):
    # The negative of the arm above: the same tree, with a change to the skill in what the commit takes.
    public, root, tool = _published_pair(tmp_path)
    _marketplace_moved_ahead(root)
    write(tool / "README.md", "readme\n")
    _g(tool, "add", "README.md")
    _touch_tool_skill(tool)
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    assert IN_PROGRESS in capsys.readouterr().err


def test_an_unrelated_tool_repo_push_passes_beside_a_drifted_twin_but_a_skill_push_does_not(
        tmp_path, monkeypatch):
    public, root, tool = _published_pair(tmp_path)
    _marketplace_moved_ahead(root)
    write(tool / "README.md", "readme\n")
    _g(tool, "add", "README.md")
    _g(tool, "commit", "-qm", "readme only")
    _tool_repo_commit(monkeypatch, public, tool, command="git push")
    assert RG.main(parts=_parts()) == 0

    _touch_tool_skill(tool)
    _g(tool, "commit", "-qm", "the skill too")
    _tool_repo_commit(monkeypatch, public, tool, command="git push")
    assert RG.main(parts=_parts()) == 2


def test_a_tool_repo_commit_that_also_pushes_counts_the_unpushed_commits(tmp_path, monkeypatch):
    public, root, tool = _published_pair(tmp_path)
    _marketplace_moved_ahead(root)
    _touch_tool_skill(tool)
    _g(tool, "commit", "-qm", "unpushed skill change")
    write(tool / "README.md", "readme\n")
    _g(tool, "add", "README.md")
    _tool_repo_commit(monkeypatch, public, tool)
    assert RG.main(parts=_parts()) == 0                                   # the commit alone ships no skill change

    _tool_repo_commit(monkeypatch, public, tool, command="git commit -m x && git push")
    assert RG.main(parts=_parts()) == 2                                   # the push sends the unpushed one too


# A commit refused only because the fix sits UNSTAGED says so ([920]). Measured 2026-10-26 in a
# lib_log_rich session: the commit was blocked as drift while `--mirror-of` reported the pair in
# sync, because the edited SKILL.md was not staged and the gate reads the index. The
# regenerate-the-stale-side advice sent the reader to fix text that was already right.

def test_a_tool_repo_commit_whose_fix_is_unstaged_says_git_add_not_regenerate(tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    _marketplace_moved_ahead(root)
    _touch_tool_skill(tool)                                 # an earlier edit, staged
    _drift(tool / TW_SKILL, TWIN_BODY)                      # the fix: in sync on disk, NOT staged
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2                                   # the commit still ships the stale text
    err = capsys.readouterr().err
    assert "modified but not staged" in err and "git add" in err
    assert "Regenerate" not in err, "the text on disk is right; regenerating is the wrong advice"
    assert "UNSTAGED " in err and "does not take it" in err  # the table and the summary say so too


def test_a_marketplace_commit_whose_fix_is_unstaged_says_git_add_not_regenerate(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _touch_marketplace_skill(root)
    _drift(root / MP_SKILL, MIRROR_BODY)                    # in sync on disk, NOT staged

    fails = RG.check_skill_mirrors(root, notices=[], mirrors=THING)

    assert len(fails) == 1 and "modified but not staged" in fails[0] and "SKILL.md" in fails[0]
    assert "Regenerate" not in fails[0]


def test_a_commit_whose_working_tree_also_drifts_keeps_the_regenerate_advice(tmp_path, monkeypatch):
    # Control: staging would not help, because the file on disk differs from the twin as well.
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _touch_marketplace_skill(root)
    write(root / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", "A DIFFERENT edit."))

    fails = RG.check_skill_mirrors(root, notices=[], mirrors=THING)

    assert len(fails) == 1 and "Regenerate" in fails[0] and "not staged" not in fails[0]


def test_a_push_never_gets_the_git_add_advice(tmp_path, monkeypatch):
    # A push ships HEAD: staging changes nothing it sends, so the advice would be wrong there.
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _touch_marketplace_skill(root)
    _g(root, "commit", "-qm", "stale")
    _drift(root / MP_SKILL, MIRROR_BODY)                    # in sync on disk only

    fails = RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=[], mirrors=THING)

    assert len(fails) == 1 and "not staged" not in fails[0]


def test_a_commit_that_drifts_only_a_reference_file_is_refused(tmp_path, monkeypatch):
    # A mirrored skill is a directory: a commit changing only `references/` ships drift as surely
    # as one changing SKILL.md.
    root = _with_extra(tmp_path)
    _g(root, "checkout", "--", MP_SKILL)                    # no SKILL.md change at all
    write(root / EXTRA, "drifted\n")
    _g(root, "add", EXTRA)

    fails = RG.check_skill_mirrors(root, stage=RG.STAGE_INDEX, notices=[], mirrors=THING)
    assert len(fails) == 1 and "references/extra.md" in fails[0]


# --- a coordinated two-repo change: the commit gate accepts a MATCHING uncommitted twin ----------
#
# User decision 2026-10-12 ([200], btx_lib_mail queue): with each side read at what it ships and the
# other at what it committed, a change made to BOTH copies could commit on neither side first.
# A COMMIT now also accepts the other side's uncommitted text when it matches exactly, and says
# to commit that side next. A non-matching edit, a push and the audits read as before.

def _same_edit_on_both_sides(root, tool):
    _drift(root / MP_SKILL, MIRROR_BODY)
    _drift(tool / TW_SKILL, TWIN_BODY)


def test_a_marketplace_commit_passes_when_the_twin_holds_the_same_edit_uncommitted(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    _same_edit_on_both_sides(root, tool)
    _g(root, "add", "-A")
    notices = []

    assert RG.check_skill_mirrors(root, notices=notices, mirrors=THING) == []
    assert len(notices) == 1
    assert "coding-python-thing" in notices[0] and "uncommitted" in notices[0]
    assert str(tool) in notices[0]                          # names the repo to commit next


def test_a_caller_that_collects_no_notices_keeps_the_strict_reading(tmp_path, monkeypatch):
    # The acceptance must be impossible to take without its notice: a caller that cannot pass the
    # notice on gets the old refusal, never a silent pass.
    _public, root, tool = _published_pair(tmp_path)
    _same_edit_on_both_sides(root, tool)
    _g(root, "add", "-A")

    assert len(RG.check_skill_mirrors(root, mirrors=THING)) == 1


def test_a_tool_repo_commit_passes_when_the_marketplace_holds_the_same_edit_uncommitted(tmp_path, monkeypatch,
                                                                                     capsys):
    public, root, tool = _published_pair(tmp_path)
    _same_edit_on_both_sides(root, tool)
    _g(tool, "add", "-A")
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 0
    printed = capsys.readouterr()
    assert "DRIFT" not in printed.err
    context = json.loads(printed.out)["hookSpecificOutput"]["additionalContext"]
    assert "uncommitted" in context and str(root) in context


def test_a_different_uncommitted_edit_on_the_other_side_still_blocks_the_commit(tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    write(root / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", "A DIFFERENT edit."))
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    assert IN_PROGRESS in capsys.readouterr().err
    notices = []
    _g(root, "add", "-A")
    write(tool / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", "A THIRD edit."))
    assert len(RG.check_skill_mirrors(root, notices=notices, mirrors=THING)) == 1 and notices == []


def test_a_push_never_accepts_an_uncommitted_twin(tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    _same_edit_on_both_sides(root, tool)
    _g(tool, "commit", "-qam", "edit")                      # the tool side is committed...
    _tool_repo_commit(monkeypatch, public, tool, command="git push")

    assert RG.main(parts=_parts()) == 2                                   # ...the marketplace side is not
    assert IN_PROGRESS in capsys.readouterr().err
    notices = []
    _g(root, "commit", "-qam", "edit")                      # now the reverse: marketplace committed,
    _g(tool, "reset", "-q", "--soft", "HEAD~1")             # the tool's same edit uncommitted again
    assert len(RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=notices, mirrors=THING)) == 1
    assert notices == []


# --- the marketplace side of a tool-repo COMMIT may live in a LINKED WORKTREE of the marketplace ---
#
# Measured 2026-10-20: a session parked in the tool repo, the mirror edit committed in a marketplace
# linked worktree. The tool-repo commit read the marketplace at its stale MAIN checkout and was
# refused as drift, while the worktree's push was refused because the tool repo had not committed:
# neither side could move. A commit now also accepts any linked worktree of the marketplace; a push
# still reads only the main checkout, so the pair cannot be published until both sides are.

def test_a_tool_repo_commit_passes_when_a_marketplace_worktree_committed_the_same_edit(tmp_path, monkeypatch,
                                                                                     capsys):
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt-edit")
    _drift(mwt / MP_SKILL, MIRROR_BODY)
    _g(mwt, "commit", "-qam", "edit in the marketplace worktree")
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 0
    assert "DRIFT" not in capsys.readouterr().err


def test_a_tool_repo_commit_passes_when_a_marketplace_worktree_holds_the_same_edit_uncommitted(
        tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt-edit")
    _drift(mwt / MP_SKILL, MIRROR_BODY)                     # uncommitted in the worktree
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 0
    printed = capsys.readouterr()
    assert "DRIFT" not in printed.err
    context = json.loads(printed.out)["hookSpecificOutput"]["additionalContext"]
    assert "uncommitted" in context and str(mwt) in context  # names the worktree to commit next


def test_a_tool_repo_commit_still_blocks_when_no_marketplace_worktree_holds_the_edit(tmp_path, monkeypatch,
                                                                                    capsys):
    # Control: worktrees exist, but neither they nor the main checkout carry the tool repo's edit.
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt-edit")
    write(mwt / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", "A DIFFERENT edit."))
    _g(mwt, "commit", "-qam", "a different edit")
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    assert IN_PROGRESS in capsys.readouterr().err


def test_a_tool_repo_push_does_not_read_a_marketplace_worktree(tmp_path, monkeypatch, capsys):
    # Control: a push publishes, so it reads the marketplace main checkout alone, as before.
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt-edit")
    _drift(mwt / MP_SKILL, MIRROR_BODY)                     # uncommitted in the worktree
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "edit")
    _tool_repo_commit(monkeypatch, public, tool, command="git push")

    assert RG.main(parts=_parts()) == 2
    assert IN_PROGRESS in capsys.readouterr().err
    _g(mwt, "commit", "-qam", "edit")                       # committed in the worktree, still unpublished
    _tool_repo_commit(monkeypatch, public, tool, command="git push")
    assert RG.main(parts=_parts()) == 2


def test_a_tool_repo_push_names_the_marketplace_worktree_that_already_committed_the_text(
        tmp_path, monkeypatch, capsys):
    # Measured 2026-10-26 (ipscout 2.4.0): the push was refused DRIFT with "Regenerate the stale
    # side", while the marketplace text it needed was already committed in a linked worktree, just
    # not on master. Nothing was stale; the remedy was to push that branch first.
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt-edit")
    _drift(mwt / MP_SKILL, MIRROR_BODY)
    _g(mwt, "commit", "-qam", "edit in the marketplace worktree")
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "edit")
    _tool_repo_commit(monkeypatch, public, tool, command="git push")

    assert RG.main(parts=_parts()) == 2                                   # still refused: master lacks the text
    err = capsys.readouterr().err
    assert str(mwt) in err and "mwt" in err, "names the worktree and its branch"
    assert "push that branch" in err
    assert "Regenerate" not in err, "nothing is stale, so regenerating is the wrong advice"


def test_a_tool_repo_push_with_no_worktree_holding_the_text_keeps_the_regenerate_advice(
        tmp_path, monkeypatch, capsys):
    # Control: a worktree exists but committed a DIFFERENT edit, so the drift is real.
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt-edit")
    write(mwt / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", "A DIFFERENT edit."))
    _g(mwt, "commit", "-qam", "a different edit")
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "edit")
    _tool_repo_commit(monkeypatch, public, tool, command="git push")

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "Regenerate" in err and "push that branch" not in err


# --- the twin side of a MARKETPLACE commit or push may live in a LINKED WORKTREE of the tool repo ---
#
# Measured 2026-10-26: the tool repo's main checkout was on a peer's branch, so the twin edit was
# committed in a linked worktree. The marketplace commit read the twin from the main checkout and
# was refused as drift, and the tool repo's push needs the marketplace published first: the only
# route that passed wrote the SKILL.md into the peer's working tree. The marketplace now also
# accepts a tool-repo linked worktree: its committed text for a commit and a push, its uncommitted
# text for a commit only.

def _tool_worktree(tool, where, *, branch):
    """A linked worktree of the tool repo at `where`, on a new `branch` from HEAD.

    One definition for the whole module: a second module-level `def` of this name used to
    replace the first for every caller, so the tests written for branch "twt" ran on "wt".
    """
    _g(tool, "worktree", "add", "-q", "-b", branch, str(where))
    return where


def test_a_marketplace_commit_passes_when_a_tool_worktree_committed_the_same_edit(tmp_path):
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-edit", branch="twt")
    _drift(twt / TW_SKILL, TWIN_BODY)
    _g(twt, "commit", "-qam", "edit in the tool worktree")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", "-A")
    notices = []

    assert RG.check_skill_mirrors(root, notices=notices, mirrors=THING) == []
    assert len(notices) == 1 and str(twt) in notices[0] and "committed" in notices[0]


def test_a_marketplace_push_passes_when_a_tool_worktree_committed_the_same_edit(tmp_path):
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-edit", branch="twt")
    _drift(twt / TW_SKILL, TWIN_BODY)
    _g(twt, "commit", "-qam", "edit in the tool worktree")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "edit")

    assert RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=[], mirrors=THING) == []


def test_a_marketplace_commit_accepts_an_uncommitted_tool_worktree_edit_and_names_it(tmp_path):
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-edit", branch="twt")
    _drift(twt / TW_SKILL, TWIN_BODY)                       # uncommitted in the tool worktree
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", "-A")
    notices = []

    assert RG.check_skill_mirrors(root, notices=notices, mirrors=THING) == []
    assert len(notices) == 1 and str(twt) in notices[0] and "uncommitted" in notices[0]


def test_a_marketplace_push_never_accepts_an_uncommitted_tool_worktree_edit(tmp_path):
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-edit", branch="twt")
    _drift(twt / TW_SKILL, TWIN_BODY)                       # uncommitted in the tool worktree
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "edit")

    assert len(RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=[], mirrors=THING)) == 1


def test_a_marketplace_commit_still_blocks_when_no_tool_worktree_holds_the_edit(tmp_path):
    # Control: a tool worktree exists, but it carries a different edit.
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-edit", branch="twt")
    write(twt / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", "A DIFFERENT edit."))
    _g(twt, "commit", "-qam", "a different edit")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", "-A")
    notices = []

    assert len(RG.check_skill_mirrors(root, notices=notices, mirrors=THING)) == 1
    assert notices == []


# --- a tool repo committed from a LINKED WORKTREE is still that tool repo -------------------------
#
# Measured 2026-10-12 (lib_layered_config 7.1.4): commits changing a mirrored SKILL.md were made in
# that repo's .claude/worktrees/yaml-omap. Both the gate and `--mirror-of` asked whether the twin's
# path lies inside the repo at hand, and a linked worktree never contains its main checkout's path:
# the gate was silent and `--mirror-of .` printed "ships no skill mirrored" with exit 0 while the
# pair had drifted. Only a later push from the main checkout caught it.

def test_a_tool_repo_commit_from_a_linked_worktree_blocks_on_drift(tmp_path, monkeypatch, capsys):
    public, _root, tool = _published_pair(tmp_path)
    wt = _tool_worktree(tool, tool / ".claude" / "worktrees" / "wt", branch="wt")
    _drift(wt / TW_SKILL, TWIN_BODY)
    _g(wt, "add", "-A")
    _tool_repo_commit(monkeypatch, public, wt)

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "DRIFT" in err and IN_PROGRESS in err


def test_a_tool_repo_commit_from_a_linked_worktree_reads_the_worktree_not_the_main_checkout(
        tmp_path, monkeypatch, capsys):
    # The worktree is in sync and the MAIN checkout committed drift after the worktree forked. The
    # commit ships the worktree's text, so a gate that recognised the worktree but still read the
    # twin at the main checkout's path would block an in-sync commit.
    public, _root, tool = _published_pair(tmp_path)
    wt = _tool_worktree(tool, tool / ".claude" / "worktrees" / "wt", branch="wt")
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "drift in the main checkout")
    _touch_tool_skill(wt)                                   # each commit ships a change to the skill
    _touch_tool_skill(tool)
    _tool_repo_commit(monkeypatch, public, wt)

    assert RG.main(parts=_parts()) == 0
    assert "DRIFT" not in capsys.readouterr().err
    _tool_repo_commit(monkeypatch, public, tool)             # control: the main checkout does block
    assert RG.main(parts=_parts()) == 2


def test_mirror_of_run_in_a_linked_worktree_compares_that_worktree(tmp_path, monkeypatch, capsys):
    _public, _root, tool = _published_pair(tmp_path)
    wt = _tool_worktree(tool, tool / ".claude" / "worktrees" / "wt", branch="wt")
    _drift(wt / TW_SKILL, TWIN_BODY)

    rc = RG.audit_mirror_of(wt, mirrors=THING)
    out = capsys.readouterr().out

    assert "ships no skill mirrored" not in out
    assert rc == 1 and "DRIFT" in out and IN_PROGRESS in out
    assert RG.audit_mirror_of(tool, mirrors=THING) == 0                     # the main checkout is still in sync


def test_mirror_of_finds_the_tree_through_a_worktree_outside_it(tmp_path, monkeypatch, capsys):
    # A worktree may live anywhere; the public/ tree is found from the main checkout it belongs to.
    _public, _root, tool = _published_pair(tmp_path)
    wt = _tool_worktree(tool, tmp_path / "elsewhere" / "wt", branch="wt")
    _drift(wt / TW_SKILL, TWIN_BODY)

    assert RG.audit_mirror_of(wt, mirrors=THING) == 1
    assert IN_PROGRESS in capsys.readouterr().out


def test_mirror_of_run_in_a_subdirectory_keeps_only_the_twins_beneath_it(tmp_path, monkeypatch, capsys):
    _public, _root, tool = _published_pair(tmp_path)
    (tool / "docs").mkdir()

    assert RG.audit_mirror_of(tool / "docs", mirrors=THING) == 0
    assert "ships no skill mirrored" in capsys.readouterr().out
    assert RG.audit_mirror_of(tool / "skills", mirrors=THING) == 0
    assert "in sync" in capsys.readouterr().out


@pytest.mark.parametrize("command, stage", [
    ("git commit -m x", "index"),
    ("git commit -m x && git push", "index"),
    ("git push", "HEAD"),
    ("git -C somewhere push origin master", "HEAD"),
    ("gh pr create --fill", "HEAD"),
    ("git push <<'EOF'\ngit commit -m data\nEOF", "HEAD"),
])
def test_the_hook_reads_index_for_a_commit_and_head_for_a_push(command, stage):
    assert RG.mirror_stage(command, "Bash") == stage


# --- a commit that names its own files (`-a`, a pathspec, `-i`) ships them from disk -------------
# Measured 2026-10-24: `git commit -F msg -- <paths>` with no `git add` was refused as DRIFT quoting
# the OLD SKILL.md, although the files on disk were in sync. Such a commit stages the files it names
# from the working tree only when it runs, so the index the gate read was not what it ships. Git
# defines that selection, so reading it needs no trust in what the command claims it will do.

def _tool_ahead(tool):
    """The tool repo commits the new text; the marketplace has not caught up yet."""
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "tool side first")


def test_a_pathspec_commit_is_judged_on_the_named_files_as_they_are_on_disk(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _drift(root / MP_SKILL, MIRROR_BODY)                    # in sync on disk, NOT staged
    stage = RG.mirror_stage(f"git commit -m x -- {MP_SKILL}", "Bash", str(root))

    assert RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING) == []


def test_a_plain_commit_still_judges_the_stale_index(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _touch_marketplace_skill(root)                          # the index changes the skill ([740])
    _drift(root / MP_SKILL, MIRROR_BODY)                    # in sync on disk, NOT staged
    stage = RG.mirror_stage("git commit -m x", "Bash", str(root))

    assert len(RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING)) == 1


def test_a_commit_all_is_judged_on_every_tracked_file_as_it_is_on_disk(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _drift(root / MP_SKILL, MIRROR_BODY)
    stage = RG.mirror_stage("git commit -am x", "Bash", str(root))

    assert RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING) == []


def test_an_include_commit_takes_the_named_files_from_disk(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _drift(root / MP_SKILL, MIRROR_BODY)
    stage = RG.mirror_stage(f"git commit -i -m x {MP_SKILL}", "Bash", str(root))

    assert RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING) == []


def test_a_staged_drift_a_pathspec_commit_does_not_name_is_not_shipped(tmp_path, monkeypatch):
    # `git commit -- <other>` takes every path it does not name from HEAD, so a drift staged in the
    # skill is not part of it - and a plain commit of the same index still is.
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    write(root / "README.md", "readme\n")
    _g(root, "add", "-A")

    named = RG.mirror_stage("git commit -m x -- README.md", "Bash", str(root))
    plain = RG.mirror_stage("git commit -m x", "Bash", str(root))

    assert RG.check_skill_mirrors(root, stage=named, notices=[], mirrors=THING) == []
    assert len(RG.check_skill_mirrors(root, stage=plain, notices=[], mirrors=THING)) == 1


def test_a_tool_repo_pathspec_commit_is_judged_on_disk_through_the_hook(tmp_path, monkeypatch):
    public, root, tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "marketplace first")
    _touch_tool_skill(tool)                                 # the index changes the skill ([800])
    _drift(tool / TW_SKILL, TWIN_BODY)                      # in sync on disk, NOT staged
    _hook_event(monkeypatch, tool, f"git commit -m x -- {TW_SKILL}")
    assert RG.main(parts=_parts()) == 0
    _hook_event(monkeypatch, tool, "git commit -m x")
    assert RG.main(parts=_parts()) == 2


@pytest.mark.parametrize("command, mode, pathspecs", [
    ("git commit -am x", "all", ()),
    ("git commit --all -m x", "all", ()),
    ("git commit -m x -- a b", "only", ("a", "b")),
    ("git commit -F msg.txt a", "only", ("a",)),
    ("git commit -m 'a b' c", "only", ("c",)),
    ("git commit -qsm x c", "only", ("c",)),
    ("git commit --only c", "only", ("c",)),
    ("git commit --message=x --author='A B' c", "only", ("c",)),
    ("git commit -i -m x a", "include", ("a",)),
    ("git commit -m x -- a && git push", "only", ("a",)),
    # Output redirections change where git's messages go, never what it commits.
    ("git commit -qm x -- README.md > /tmp/log 2>&1", "only", ("README.md",)),
    ("git commit -q -F m.txt a b >> $S/commit.log 2>&1", "only", ("a", "b")),
    ("git commit -qm x a &> /tmp/log", "only", ("a",)),
])
def test_mirror_stage_reads_the_files_a_commit_names(tmp_path, command, mode, pathspecs):
    stage = RG.mirror_stage(command, "Bash", str(tmp_path))

    assert (stage.mode, stage.pathspecs) == (mode, pathspecs)
    assert stage.where == str(tmp_path)


@pytest.mark.parametrize("command", [
    "git commit -p -m x",                                   # interactive: the text cannot say
    "git commit --interactive",
    "git commit --pathspec-from-file=list -m x",
    'git commit -m x -- "$F"',                              # the shell expands it, the text does not
    "git commit -m x -- `ls`",
    "git commit --some-future-option -m x -- f",            # an option this reader does not know
    "git commit -a -m x -- f",                              # git refuses paths with -a
    "git commit -m 'unbalanced -- f",                       # does not tokenize
    # The shapes below were each shown to make the reading differ from what git commits.
    "git commit -qm x *.md",                                # the shell expands the glob first
    "git commit -qm x -- d/{SKILL.md,other.md}",            # brace expansion
    "git commit -qm x -- README.md # and the skill: d/SKILL.md",
    "git commit -qm x -- README.md < /tmp/list",            # an INPUT redirect is not dropped
    "git commit -qm a -- README.md && git commit -qm b",    # the second commit takes the index
    "git --icase-pathspecs commit -qm x -- d/skill.md",     # changes how git matches the pathspec
    "GIT_ICASE_PATHSPECS=1 git commit -qm x -- d/skill.md",
    "git --work-tree=/x commit -qam x",
    "sudo git commit -qm x -- f",
    "git commit -m 'fix [x]' -- f",                         # a rewrite character anywhere is enough
    "git restore . && git commit -qam x",
    "export GIT_ICASE_PATHSPECS=1 && git commit -qm x -- d/skill.md",
    "cd sub && git commit -qm x -- a",                      # relative: an inherited CDPATH may move it
    "cd /r/lnk/.. && git commit -qm x -- a",
    "git -C lnk/.. commit -qm x -- SKILL.md",               # git chdir()s physically, past the link
    # An assignment the cd reads is resolved only when it is a plain literal, never GIT_*.
    "B=$(pwd); cd $B && git commit -qm x -- a",
    "GIT_ICASE_PATHSPECS=1; cd /r && git commit -qm x -- a",
    "B=/r; cd $C && git commit -qm x -- a",
    "B=sub; cd $B && git commit -qm x -- a",                # relative after resolving
    "export B=/r; cd $B && git commit -qm x -- a",
])
def test_a_commit_whose_selection_the_text_cannot_tell_is_judged_on_the_index(tmp_path, command):
    assert RG.mirror_stage(command, "Bash", str(tmp_path)) == "index"


@pytest.mark.parametrize("shape", ["B={d}; cd $B && {c}", 'B={d} && cd "$B" && {c}',
                                   "B={d}; cd ${{B}} && {c}"])
def test_a_cd_through_a_literal_assignment_is_read(tmp_path, shape):
    command = shape.format(d=_sh(tmp_path), c="git commit -m x -- a > /tmp/log 2>&1")
    stage = RG.mirror_stage(command, "Bash", "/")

    assert (stage.mode, stage.pathspecs, stage.where) == ("only", ("a",), str(tmp_path))


def test_a_commit_after_a_cd_to_an_absolute_directory_is_read(tmp_path):
    stage = RG.mirror_stage(f"cd {_sh(tmp_path)} && git commit -m x -- a", "Bash", "/")

    assert (stage.mode, stage.pathspecs) == ("only", ("a",))


def test_a_pathspec_commit_with_no_readable_directory_is_judged_on_the_index():
    assert RG.mirror_stage("git commit -m x -- a", "Bash") == "index"
    assert RG.mirror_stage("git commit -qam x", "Bash") == "index"


def test_a_powershell_commit_is_judged_on_the_index(tmp_path):
    # `@f` splats an array the text never shows; PowerShell's grammar is not modelled here.
    assert RG.mirror_stage("$f = @('d/SKILL.md'); git commit -q -m x @f", "PowerShell", str(tmp_path)) == "index"
    assert RG.mirror_stage("git commit -q -m x -- d/SKILL.md", "PowerShell", str(tmp_path)) == "index"


# The repository states below each made the reading differ from what git commits. Every test runs
# the command for real and checks the property that matters: the gate never PASSES a commit whose
# real HEAD differs from the twin.

SKILL_DIR = "plugins/bitranox/skills/coding-python-thing"
#: These tests run the command through bash; on a Windows runner a bare `bash` can be WSL's, which
#: does not see the test's temporary repository. The decision logic they guard is not OS-specific.
_POSIX_SHELL = pytest.mark.skipif(sys.platform == "win32", reason="bash on Windows may be WSL's")


def _gate_then_commit(root, command):
    """(the gate's verdict on `command`, whether the commit it really made differs from the twin)."""
    stage = RG.mirror_stage(command, "Bash", str(root))
    blocked = bool(RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING))
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    out = subprocess.run(["bash", "-c", command], cwd=str(root), env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    return blocked, bool(RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=None, mirrors=THING))


def _with_extra(tmp_path):
    """The published pair with a second, in-sync file `references/extra.md` on both sides."""
    _public, root, tool = _published_pair(tmp_path)
    for top, skill in ((root, SKILL_DIR), (tool, "skills/python-thing")):
        write(top / skill / "references" / "extra.md", "same\n")
        _g(top, "add", "-A")
        _g(top, "commit", "-qm", "extra")
        _g(top, "update-ref", "refs/remotes/origin/master", "HEAD")
    write(root / MP_SKILL, MIRROR_BODY.replace("(coding-python-thing)", "(renamed)"))   # in scope, no drift
    return root


def test_a_pathspec_commit_that_leaves_the_fix_out_says_to_name_it_not_to_stage_it(tmp_path, monkeypatch):
    # `git commit -- <paths>` takes every path it does not name from HEAD, so `git add` would not
    # bring the unstaged SKILL.md fix into it; naming the file in the commit would ([920]).
    root = _with_extra(tmp_path)
    tool = tmp_path / "public" / "libs" / "thing"
    _drift(tool / TW_SKILL, TWIN_BODY)
    write(tool / "skills" / "python-thing" / "references" / "extra.md", "new\n")
    _g(tool, "commit", "-qam", "tool side first")
    _drift(root / MP_SKILL, MIRROR_BODY)                    # the fix, on disk only
    write(root / EXTRA, "new\n")
    stage = RG.mirror_stage(f"git commit -m x -- {EXTRA}", "Bash", str(root))

    fails = RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING)

    assert len(fails) == 1 and "SKILL.md is modified but not staged" in fails[0]
    assert "name it among the commit's paths" in fails[0] and "git add" not in fails[0]

@_POSIX_SHELL
def test_a_pathspec_commit_of_a_file_git_rm_removed_deletes_it(tmp_path, monkeypatch):
    root = _with_extra(tmp_path)
    _g(root, "rm", "-q", SKILL_DIR + "/references/extra.md")

    blocked, shipped_drift = _gate_then_commit(root, f"git commit -qm x -- {MP_SKILL} {SKILL_DIR}/references/extra.md")
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_a_pathspec_commit_of_a_file_rm_cached_then_edited_ships_the_edit(tmp_path, monkeypatch):
    root = _with_extra(tmp_path)
    _g(root, "rm", "-q", "--cached", SKILL_DIR + "/references/extra.md")
    write(root / SKILL_DIR / "references" / "extra.md", "changed\n")

    blocked, shipped_drift = _gate_then_commit(root, f"git commit -qm x -- {MP_SKILL} {SKILL_DIR}/references/extra.md")
    assert shipped_drift and blocked


@pytest.mark.skipif(sys.platform == "win32", reason="creating a symlink needs a privilege on Windows")
@_POSIX_SHELL
def test_a_commit_all_over_a_symlinked_skill_file_reads_the_link_git_stores(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    target = tmp_path / "elsewhere" / "SKILL.md"
    write(target, MIRROR_BODY)
    (root / MP_SKILL).unlink()
    os.symlink(str(target), str(root / MP_SKILL))
    _g(root, "add", MP_SKILL)

    blocked, shipped_drift = _gate_then_commit(root, "git commit -qam x")
    assert shipped_drift and blocked


@pytest.mark.skipif(sys.platform == "win32", reason="creating a symlink needs a privilege on Windows")
@_POSIX_SHELL
def test_a_commit_all_behind_a_symlinked_directory_reads_the_files_as_deleted(tmp_path, monkeypatch):
    root = _with_extra(tmp_path)
    other = tmp_path / "elsewhere" / "refs"
    write(other / "extra.md", "same\n")
    shutil.rmtree(root / SKILL_DIR / "references")
    os.symlink(str(other), str(root / SKILL_DIR / "references"))

    blocked, shipped_drift = _gate_then_commit(root, "git commit -qam x")
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_a_commit_all_keeps_an_assume_unchanged_entry_from_the_index(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", MP_SKILL)
    _g(root, "update-index", "--assume-unchanged", MP_SKILL)
    write(root / MP_SKILL, MIRROR_BODY)                     # in sync on disk, drift in the index

    blocked, shipped_drift = _gate_then_commit(root, "git commit -qam x")
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_a_commit_all_through_a_clean_filter_reads_the_cleaned_text(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    _g(root, "config", "filter.x.clean", "sed s/One/Changed/")
    _g(root, "config", "filter.x.smudge", "cat")
    (root / ".git" / "info").mkdir(exist_ok=True)
    (root / ".git" / "info" / "attributes").write_text("SKILL.md filter=x\n", encoding="utf-8")
    write(root / MP_SKILL, MIRROR_BODY + "\n")              # touched, so -a re-cleans it

    blocked, shipped_drift = _gate_then_commit(root, "git commit -qam x")
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_a_restore_before_the_commit_is_judged_on_the_index(tmp_path, monkeypatch):
    # The hook reads the disk before `git restore` runs, so reading it would see the pre-restore
    # copy; the commit ships the staged drift either way and must be blocked.
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", MP_SKILL)
    write(root / MP_SKILL, MIRROR_BODY)

    blocked, shipped_drift = _gate_then_commit(root, f"git restore {MP_SKILL} && git commit -qm x -- {MP_SKILL}")
    assert shipped_drift and blocked


EXTRA = SKILL_DIR + "/references/extra.md"
_RESTAGING = ["git commit -qam x", f"git commit -qm x -i -- {EXTRA}"]


def _stat_clean_drift(tmp_path, config):
    """A drift staged in `extra.md`, then the disk copy put back in sync with the SAME size and mtime."""
    root = _with_extra(tmp_path)
    for key, value in config:
        _g(root, "config", key, value)
    path = root / EXTRA
    path.write_bytes(b"XXXX\n")                            # the drift: same size as "same\n"
    before = os.stat(path)
    time.sleep(1.1)                                         # out of git's racy-timestamp window
    _g(root, "add", EXTRA)
    with open(path, "r+b") as handle:                       # same inode, same size
        handle.write(b"same\n")
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    return root


@_POSIX_SHELL
@pytest.mark.parametrize("config", [[("core.trustctime", "false")], [("core.checkStat", "minimal")]])
@pytest.mark.parametrize("command", _RESTAGING)
def test_a_stat_clean_entry_keeps_its_staged_blob(tmp_path, monkeypatch, config, command):
    # `-a` and `-i` re-stage through the stat cache: an entry whose stat matches keeps the STAGED
    # drift although the disk copy is in sync. Reading the disk passed it.
    root = _stat_clean_drift(tmp_path, config)

    blocked, shipped_drift = _gate_then_commit(root, command)
    assert shipped_drift and blocked


@_POSIX_SHELL
@pytest.mark.parametrize("command", _RESTAGING)
def test_a_crlf_blob_already_in_the_index_is_not_converted(tmp_path, monkeypatch, command):
    # Git's safer-CRLF rule: with `text=auto` added after a CRLF blob was staged, re-staging keeps
    # the CRLF. `hash-object --path` never reads the index and converts, which passed it.
    root = _with_extra(tmp_path)
    (root / EXTRA).write_bytes(b"same\r\n")
    _g(root, "add", EXTRA)
    (root / ".git" / "info").mkdir(exist_ok=True)
    (root / ".git" / "info" / "attributes").write_text("* text=auto\n", encoding="utf-8")
    later = time.time() + 5
    os.utime(root / EXTRA, (later, later))                  # changed stat, so `-a` re-reads it

    blocked, shipped_drift = _gate_then_commit(root, command)
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_a_pathspec_commit_keeps_a_skip_worktree_entry_at_head(tmp_path, monkeypatch):
    # A partial commit keeps HEAD's blob for a skip-worktree entry whatever is on disk; a HEAD-built
    # throwaway index has no such bit, so the reading must fall back to the index. The commit
    # also adds a file both sides share, so it changes the skill and is checked at all ([740]).
    _public, root, tool = _published_pair(tmp_path)
    write(tool / "skills" / "python-thing" / "references" / "new.md", "shared\n")
    _g(tool, "add", "-A")
    _g(tool, "commit", "-qm", "new reference")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "commit", "-qam", "drift reaches HEAD")
    _g(root, "update-index", "--skip-worktree", MP_SKILL)
    write(root / MP_SKILL, MIRROR_BODY)                     # in sync on disk, hidden from git
    write(root / SKILL_DIR / "references" / "new.md", "shared\n")
    _g(root, "add", SKILL_DIR + "/references/new.md")

    blocked, shipped_drift = _gate_then_commit(root, f"git commit -qm x --allow-empty -- {SKILL_DIR}")
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_a_pathspec_commit_keeps_a_skip_worktree_file_missing_from_disk(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    write(root / EXTRA, "marketplace only\n")
    _g(root, "add", EXTRA)
    _g(root, "commit", "-qm", "extra")
    _g(root, "update-index", "--skip-worktree", EXTRA)
    (root / EXTRA).unlink()
    write(root / MP_SKILL, MIRROR_BODY.replace("(coding-python-thing)", "(renamed)"))

    blocked, shipped_drift = _gate_then_commit(root, f"git commit -qm x -- {SKILL_DIR}")
    assert shipped_drift and blocked


@_POSIX_SHELL
def test_the_check_runs_no_user_git_hook(tmp_path, monkeypatch):
    _public, root, _tool = _published_pair(tmp_path)
    marker = tmp_path / "hook-ran"
    hook = root / ".git" / "hooks" / "post-index-change"
    hook.write_text("#!/bin/sh\ntouch '%s'\n" % marker.as_posix(), encoding="utf-8")
    hook.chmod(0o755)
    write(root / MP_SKILL, MIRROR_BODY.replace("(coding-python-thing)", "(renamed)"))

    for command in ("git commit -qam x", f"git commit -qm x -- {MP_SKILL}"):
        RG.check_skill_mirrors(root, stage=RG.mirror_stage(command, "Bash", str(root)), notices=[], mirrors=THING)
    assert not marker.exists()


@_POSIX_SHELL
def test_a_relative_pathspec_after_an_absolute_cd_is_judged_on_disk(tmp_path, monkeypatch):
    # The control the review ran: the selection must also BLOCK an unstaged drift the old index
    # reading passed, or the change only ever loosens the gate.
    _public, root, _tool = _published_pair(tmp_path)
    _drift(root / MP_SKILL, MIRROR_BODY)

    blocked, shipped_drift = _gate_then_commit(root, f"cd {_sh(root / SKILL_DIR)} && git commit -qm x -- SKILL.md")
    assert shipped_drift and blocked


@_POSIX_SHELL
@pytest.mark.parametrize("in_sync", [True, False])
def test_the_2026_10_29_pathspec_commit_is_judged_on_what_it_ships(tmp_path, in_sync):
    """The reported refusal: `B=<marketplace>; cd $B && git commit -q -F msg <paths> > log 2>&1`
    with the regenerated SKILL.md on disk but not staged. The `$` and the redirect sent it to the
    index reading, which still held the OLD text, so a correct commit was refused as DRIFT while
    `git add` plus a plain commit of the same files passed. Both directions are checked against the
    commit git really makes."""
    _public, root, tool = _published_pair(tmp_path)
    _tool_ahead(tool)
    _drift(root / MP_SKILL, MIRROR_BODY if in_sync else MIRROR_BODY.replace("Doing", "Making"))
    # A new file a pathspec commit can name only once it is added: it puts the skill in scope.
    checklist = SKILL_DIR + "/.skillwriter/checklist.md"
    write(root / checklist, "- [x] done\n")
    _g(root, "add", checklist)
    log = tmp_path / "commit.log"
    blocked, shipped_drift = _gate_then_commit(
        root, "B=%s; cd $B && git commit -q -m x %s %s > %s 2>&1"
        % (_sh(root), MP_SKILL, checklist, _sh(log)))

    assert blocked == shipped_drift == (not in_sync)



# --- the audits name a published ref that has not been fetched for over a week -------------------

def _fetched(repo, days, gitdir=None):
    """Write a FETCH_HEAD into `gitdir` (default the repo's own) dated `days` ago."""
    path = (gitdir or repo / ".git") / "FETCH_HEAD"
    path.write_bytes(b"0000000000000000000000000000000000000000\t\tbranch 'master' of x\n")
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))


def test_ref_age_is_the_newest_fetch_head_a_linked_worktree_included(tmp_path):
    repo = tmp_path / "r"
    write(repo / "f", "x\n")
    _g(repo, "init", "-q", ".")
    _g(repo, "add", "-A")
    _g(repo, "commit", "-qm", "a")
    assert RG.ref_age_days(repo) is None                    # never fetched, never cloned: unknown

    _fetched(repo, 40)
    assert 39.9 < RG.ref_age_days(repo) < 40.1

    # A fetch run from a linked worktree writes ITS OWN FETCH_HEAD and leaves the common one alone.
    _g(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "wt"))
    _fetched(repo, 2, gitdir=repo / ".git" / "worktrees" / "wt")
    assert 1.9 < RG.ref_age_days(repo) < 2.1
    assert 1.9 < RG.ref_age_days(tmp_path / "wt") < 2.1


def test_a_fresh_clone_dates_its_ref_from_the_clone(tmp_path):
    src = tmp_path / "src"
    write(src / "f", "x\n")
    _g(src, "init", "-q", ".")
    _g(src, "add", "-A")
    _g(src, "commit", "-qm", "a")
    _g(tmp_path, "clone", "-q", str(src), "cl")

    age = RG.ref_age_days(tmp_path / "cl")

    assert age is not None and age < 0.1


def test_the_audits_name_a_ref_older_than_seven_days_and_not_a_younger_one(tmp_path, monkeypatch, capsys):
    _public, root, tool = _published_pair(tmp_path)
    _fetched(tool, 6)
    assert RG.audit_mirrors(root, mirrors=THING) == 0
    assert "last fetched" not in capsys.readouterr().out

    _fetched(tool, 8)
    assert RG.audit_mirrors(root, mirrors=THING) == 0
    out = capsys.readouterr().out
    assert "last fetched 8.0 days ago" in out and str(tool) in out

    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "drift")
    assert RG.audit_mirror_of(tool, mirrors=THING) == 1
    drift_message = capsys.readouterr().out.split("has drifted from its twin")[-1]
    assert "last fetched 8.0 days ago" in drift_message


def test_a_gate_drift_block_names_the_other_side_s_stale_ref(tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    _fetched(root, 9)
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "last fetched 9.0 days ago" in err and str(root) in err


# ---- duplicate .py basenames ---------------------------------------------------------------------

def _repo_with(tmp_path, rel_paths):
    """A git repo whose tracked files are `rel_paths` (the check enumerates via git ls-files)."""
    for rel in rel_paths:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


def test_duplicate_basenames_are_reported(tmp_path):
    """Two modules with one name: whichever is collected FIRST wins for the whole pytest run, so
    the other directory's tests silently exercise a file nobody changed. Both suites stay green."""
    root = _repo_with(tmp_path, ["a/helper.py", "b/helper.py"])
    fails = RG.check_duplicate_basenames(root)
    assert fails, "a duplicate basename was not reported"
    assert any("helper.py" in f for f in fails)


def test_unique_basenames_pass(tmp_path):
    root = _repo_with(tmp_path, ["a/one.py", "b/two.py"])
    assert RG.check_duplicate_basenames(root) == []


def test_conftest_duplicates_are_benign(tmp_path):
    """pytest handles per-directory conftest.py specially; every test dir legitimately has one."""
    root = _repo_with(tmp_path, ["a/tests/conftest.py", "b/tests/conftest.py"])
    assert RG.check_duplicate_basenames(root) == []


def test_vendored_demos_and_examples_are_exempt(tmp_path):
    """Same exemption the pytest run already makes: those trees are documentation, not convention."""
    root = _repo_with(tmp_path, ["a/helper.py", "x/demos/helper.py", "y/examples/helper.py"])
    assert RG.check_duplicate_basenames(root) == []


def test_three_copies_are_all_named(tmp_path):
    root = _repo_with(tmp_path, ["a/dup.py", "b/dup.py", "c/dup.py"])
    joined = "\n".join(RG.check_duplicate_basenames(root))
    for d in ("a/dup.py", "b/dup.py", "c/dup.py"):
        assert d in joined, d


def test_the_real_repo_has_no_duplicate_basenames():
    """Guards the consolidation this check was written for: the plugin ships each module once."""
    root = Path(__file__).resolve().parents[3].parent
    assert (root / ".git").exists(), "expected to run inside the repo checkout"
    assert RG.check_duplicate_basenames(root) == []


# --------------------------------------------------------------------------
# Test-dependency preflight: a missing optional dep must name itself, not
# surface as an unrelated assertion failure inside somebody's test.
# --------------------------------------------------------------------------


def _workflow(tmp_path, install_line):
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text(
        "jobs:\n"
        "  test:\n"
        "    steps:\n"
        "      - run: |\n"
        "          python -m pip install --upgrade pip\n"
        "          %s\n" % install_line,
        encoding="utf-8",
    )
    return tmp_path


def test_dependency_list_is_read_from_the_ci_workflow(tmp_path):
    """Reading the workflow is what stops the gate's idea of CI drifting from CI's."""
    root = _workflow(tmp_path, "pip install pytest PyYAML lxml")
    assert RG.ci_test_dependencies(root) == ["pytest", "PyYAML", "lxml"]


def test_the_pip_upgrade_line_is_not_read_as_a_dependency(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    names = RG.ci_test_dependencies(root)
    assert "--upgrade" not in names and names == ["pytest", "lxml"]


def test_a_missing_dependency_is_named_with_the_command_that_installs_it(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    msgs = RG.check_test_dependencies(root, is_installed=lambda mod: mod != "lxml")
    joined = "\n".join(msgs)
    assert msgs, "a missing dependency must be reported"
    assert "missing: lxml" in joined
    assert "pip install lxml" in joined


def test_an_installed_dependency_is_not_reported_as_missing(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    joined = "\n".join(RG.check_test_dependencies(root, is_installed=lambda mod: mod != "lxml"))
    assert "missing: lxml" in joined and "pytest" not in joined.split("missing:")[1].splitlines()[0]


def test_all_dependencies_present_reports_nothing(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    assert RG.check_test_dependencies(root, is_installed=lambda mod: True) == []


@pytest.mark.parametrize("package, module", [("PyYAML", "yaml"), ("markdown-it-py", "markdown_it")])
def test_a_package_is_probed_by_its_import_name(tmp_path, package, module):
    """Some install under one name and import under another; probing the pip name always misses."""
    root = _workflow(tmp_path, f"pip install {package}")
    probed = []

    def record(mod):
        probed.append(mod)
        return True

    RG.check_test_dependencies(root, is_installed=record)
    assert probed == [module]


def test_a_workflow_that_cannot_be_read_reports_nothing(tmp_path):
    """No workflow means no claim about CI parity to make - stay silent rather than guess."""
    assert RG.ci_test_dependencies(tmp_path) == []
    assert RG.check_test_dependencies(tmp_path, is_installed=lambda mod: False) == []


def test_the_default_probe_finds_a_module_that_is_installed():
    """The injected seam must agree with the real import system, or the tests prove nothing."""
    assert RG.module_installed("json") is True
    assert RG.module_installed("a_module_that_is_not_installed_anywhere") is False


def test_a_missing_dependency_does_not_also_report_a_pytest_failure(tmp_path, monkeypatch):
    """One cause, one message: running pytest anyway files the dep problem as a test defect."""
    root = _workflow(tmp_path, "pip install lxml")
    parts = _parts(which=lambda name: None,                 # and no uv to provide them either
                   pytest_check=lambda *a, **k: pytest.fail("pytest must not run"))
    joined = "\n".join(RG.run_checks(root, ci=True, is_installed=lambda mod: False, parts=parts))
    assert "missing: lxml" in joined


def test_the_real_workflow_names_the_dependencies_this_gate_relies_on():
    root = Path(__file__).resolve().parents[3].parent
    names = RG.ci_test_dependencies(root)
    assert "pytest" in names and "lxml" in names


# --- the suite runs under an interpreter that HAS the CI set, not whatever python3 the session found
# Measured 2026-10-24 and twice on 2026-10-26: a bitranox-skills commit made from a session launched
# inside another project's venv (libs/ipscout/.venv) was refused "Test dependencies missing from
# <that venv>" although the change was fine and the uv-run --ci gate had just passed. The python3
# the hook starts on is the SESSION's choice; the test set is this repo's. When the hook's own
# interpreter lacks the set, uv provides it, and only with no way to get it is the gate refused.

class _FakeRun:
    """Stands in for subprocess.run at the uv edge: records the call, answers with `stdout`."""

    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout, self.returncode, self.stderr, self.calls = stdout, returncode, stderr, []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, self.returncode, self.stdout, self.stderr)


def test_an_interpreter_with_the_ci_set_runs_the_suite_itself(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    run = _FakeRun()
    launcher, problems = RG.pytest_interpreter(root, is_installed=lambda m: True, which=lambda n: "/x/uv",
                                               run=run)
    assert (launcher.argv, launcher.env, problems) == ([sys.executable], None, [])
    assert run.calls == [], "uv is not consulted when the hook's own interpreter has the set"


def test_without_the_ci_set_uv_provides_an_interpreter_that_has_it(tmp_path, monkeypatch):
    root = _workflow(tmp_path, "pip install pytest lxml ruamel.yaml")
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "other-project" / ".venv"))
    run = _FakeRun(stdout="OK\n")

    launcher, problems = RG.pytest_interpreter(root, is_installed=lambda m: False, which=lambda n: "/x/uv",
                                               run=run)

    assert problems == []
    assert launcher.argv[:3] == ["/x/uv", "run", "--no-project"] and launcher.argv[-1] == "python"
    argv = launcher.argv
    assert [argv[i + 1] for i, tok in enumerate(argv) if tok == "--with"] == ["pytest", "lxml", "ruamel.yaml"]
    assert "VIRTUAL_ENV" not in launcher.env, "the caller's venv must not become uv's base environment"
    (cmd, kwargs), = run.calls                               # the probe ran in that same launcher
    assert cmd[:len(argv)] == argv and cmd[-3:] == ["pytest", "lxml", "ruamel.yaml"]
    assert kwargs["env"] is launcher.env and kwargs["cwd"] == str(root)


def test_without_the_ci_set_and_without_uv_the_gate_could_not_run(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    _launcher, problems = RG.pytest_interpreter(root, is_installed=lambda m: m != "lxml", which=lambda n: None,
                                                run=_FakeRun())
    joined = "\n".join(problems)
    assert RG.is_could_not_run(problems)
    assert "missing: lxml" in joined and "uv" in joined and "not found" in joined


def test_a_uv_that_fails_is_named_in_the_refusal(tmp_path):
    root = _workflow(tmp_path, "pip install pytest lxml")
    run = _FakeRun(returncode=2, stderr="error: Failed to fetch: `https://pypi.org/simple/lxml/`\n")
    _python, problems = RG.pytest_interpreter(root, is_installed=lambda m: False, which=lambda n: "/x/uv",
                                              run=run)
    joined = "\n".join(problems)
    assert RG.is_could_not_run(problems)
    assert "missing: pytest lxml" in joined and "Failed to fetch" in joined


def test_a_uv_interpreter_still_lacking_a_module_is_not_used(tmp_path):
    # The probe runs INSIDE the interpreter uv provides, so a set it could not complete is refused
    # with that interpreter's own answer rather than trusted because uv exited 0.
    root = _workflow(tmp_path, "pip install pytest lxml")
    run = _FakeRun(stdout="MISSING lxml\n")
    _python, problems = RG.pytest_interpreter(root, is_installed=lambda m: False, which=lambda n: "/x/uv",
                                              run=run)
    assert RG.is_could_not_run(problems) and "lxml" in "\n".join(problems)


def test_the_suite_runs_on_the_launcher_it_was_given(tmp_path):
    uv = RG.SuiteLauncher(["/x/uv", "run", "python"])
    assert RG.pytest_argv(tmp_path, [tmp_path], uv)[:5] == ["/x/uv", "run", "python", "-m", "pytest"]
    assert RG.pytest_argv(tmp_path, [tmp_path])[:3] == [sys.executable, "-m", "pytest"]


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv on PATH, the edge this test exercises")
def test_a_session_interpreter_without_the_ci_set_still_runs_the_suite_through_uv(tmp_path):
    """End to end through run_checks and the real uv: the incident, with the ambient interpreter
    reporting the CI set absent, must run the suite rather than refuse for missing packages."""
    root = _workflow(tmp_path, "pip install pytest")
    write(root / "tests" / "test_ok.py", "import pytest\n\n\ndef test_ok():\n    assert pytest\n")

    # The hook's own interpreter lacks the set, so uv must supply it.
    joined = "\n".join(RG.run_checks(root, ci=True, is_installed=lambda mod: False,
                                     parts=RG.GateParts(plugin_check=lambda root: [])))

    assert "Test dependencies missing" not in joined
    assert "pytest failed" not in joined and "pytest did not complete" not in joined
    assert "pytest collected no tests" not in joined


# --------------------------------------------------------------------------
# The TypeScript side ([480]): `claude plugin validate` and the mod tests, where `claude` exists
#
# CI has no `claude` binary, so before this check nothing at all ran hooks/mods/register.test.ts or
# the manifest validator. It runs at the whole-suite moments (--ci, the pre-push hook), and where
# `claude` is missing it is skipped and says so, because a quiet pass would read as validated.
# --------------------------------------------------------------------------


class _ClaudeRun:
    """Stands in for subprocess.run at the `claude` edge: one outcome per step, in order."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        outcome = self.outcomes.pop(0) if self.outcomes else 0
        if isinstance(outcome, BaseException):
            raise outcome
        return subprocess.CompletedProcess(cmd, outcome, "out line\n", "err line\n")


def test_the_plugin_check_runs_both_validations_and_the_mod_tests_where_claude_is(tmp_path):
    run = _ClaudeRun(0, 0, 0)

    assert RG.check_claude_plugin(tmp_path, which=lambda name: "/x/claude", run=run) == []
    assert [cmd for cmd, _kw in run.calls] == [
        ["/x/claude", "plugin", "validate", "."],
        ["/x/claude", "plugin", "validate", "plugins/bitranox"],
        ["/x/claude", "plugin", "test", "plugins/bitranox"],
    ]
    assert all(kw["cwd"] == str(tmp_path) and kw["timeout"] for _cmd, kw in run.calls)


def test_without_claude_the_plugin_check_is_skipped_and_says_why(tmp_path, capsys):
    run = _ClaudeRun()

    assert RG.check_claude_plugin(tmp_path, which=lambda name: None, run=run) == []
    assert run.calls == []
    out = capsys.readouterr().out
    assert "skipped" in out and "no `claude` on PATH" in out and "register.test.ts" in out


@pytest.mark.parametrize("step", [0, 1, 2], ids=["marketplace", "plugin", "mod-tests"])
def test_a_failed_validation_or_mod_test_is_a_finding(tmp_path, step):
    outcomes = [0, 0, 0]
    outcomes[step] = 1
    lines = RG.check_claude_plugin(tmp_path, which=lambda name: "/x/claude", run=_ClaudeRun(*outcomes))

    assert lines and "failed (exit 1)" in lines[0] and "err line" in "\n".join(lines)
    assert not RG.is_could_not_run(lines)


@pytest.mark.parametrize("outcome", [2, -9, OSError("no such file"),
                                     subprocess.TimeoutExpired("claude", 1)],
                         ids=["exit-2", "signal", "oserror", "timeout"])
def test_a_plugin_step_that_gives_no_answer_could_not_run(tmp_path, outcome):
    lines = RG.check_claude_plugin(tmp_path, which=lambda name: "/x/claude", run=_ClaudeRun(outcome, 0, 0))

    assert RG.is_could_not_run(lines)


@pytest.mark.parametrize("ci, full_pytest, runs", [
    (True, None, True),                                     # --ci
    (False, True, True),                                    # the pre-push hook
    (False, False, False),                                  # a commit's hook-mode check
], ids=["ci", "pre-push", "hook-mode"])
def test_the_plugin_check_runs_at_the_whole_suite_moments_only(tmp_path, ci, full_pytest, runs):
    make_repo(tmp_path)
    seen = []
    parts = _parts(plugin_check=lambda root: seen.append(root) or ["PLUGIN_SENTINEL"])

    failures = RG.run_checks(tmp_path, ci=ci, full_pytest=full_pytest, parts=parts)

    assert (seen == [tmp_path]) is runs
    assert ("PLUGIN_SENTINEL" in failures) is runs


def test_the_pre_push_hook_reports_a_plugin_finding(tmp_path, monkeypatch, capsys):
    """End to end through main(): the check is reached by the pre-push path, not merely defined."""
    make_repo(tmp_path, good_skill=True)
    _in_repo(monkeypatch, tmp_path)
    _cli(monkeypatch, "--pre-push")
    parts = _parts(plugin_check=lambda root: RG.check_claude_plugin(
        root, which=lambda name: "/x/claude", run=_ClaudeRun(0, 0, 1)))

    assert RG.main(parts=parts) == 1
    assert "run the mod tests" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("claude") is None, reason="needs `claude` on PATH, the edge this test exercises")
def test_the_real_plugin_passes_the_real_claude():
    """The shipped plugin must satisfy the check, or every pre-push from here on is refused."""
    root = Path(RG.__file__).resolve().parents[3]
    assert RG.check_claude_plugin(root) == []


# --------------------------------------------------------------------------
# check_pytest: the run must be fail-CLOSED
#
# Every other test in this file patches check_pytest out, so its own behaviour
# was never exercised - which is how the zero-collection fail-open below shipped.
# These drive the real function against real pytest runs in tmp_path.
# --------------------------------------------------------------------------


def test_a_passing_suite_is_reported_as_no_failures(tmp_path):
    tests = tmp_path / "tests"
    write(tests / "test_ok.py", "def test_ok():\n    assert True\n")
    assert RG.check_pytest(tmp_path, [tests]) == []


def test_a_failing_suite_is_reported(tmp_path):
    tests = tmp_path / "tests"
    write(tests / "test_bad.py", "def test_bad():\n    assert False\n")
    problems = RG.check_pytest(tmp_path, [tests])
    assert problems and "pytest failed:" in problems[0]


def test_a_path_that_does_not_exist_is_not_an_empty_run(tmp_path):
    """The one legitimate empty case: hook mode points at a tests dir that is absent."""
    assert RG.check_pytest(tmp_path, [tmp_path / "nope"]) == []


def test_a_test_dir_that_collects_nothing_is_a_failure(tmp_path):
    """pytest exits 5 on zero collected. Treating that as success means a broken
    glob, a renamed dir or a conftest import error reads as 'all checks passed'
    while nothing ran at all."""
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "not_a_test.py").write_text("x = 1\n", encoding="utf-8")
    problems = RG.check_pytest(tmp_path, [tests])
    assert problems, "zero collected tests must be reported, not silently passed"
    assert any("no tests" in p.lower() for p in problems)


def test_collecting_under_the_floor_is_a_failure(tmp_path):
    """A partial collapse never reaches zero, so the rc-5 check alone cannot see it."""
    tests = tmp_path / "tests"
    write(tests / "test_one.py", "def test_one():\n    assert True\n")
    problems = RG.check_pytest(tmp_path, [tests], baseline=500)
    assert problems, "a collected count under the floor must be reported"
    assert any("floor" in p.lower() or "baseline" in p.lower() for p in problems)


# --------------------------------------------------------------------------
# --pytest-only: the CI test step. Streams pytest to the log (so a run is
# visible) and counts from the junit XML rather than from scraped stdout.
# --------------------------------------------------------------------------


def _junit(tmp_path, tests, failures=0, errors=0):
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<testsuites><testsuite name="pytest" errors="%d" failures="%d" tests="%d">'
        "</testsuite></testsuites>" % (errors, failures, tests)
    )
    path = tmp_path / "junit.xml"
    path.write_text(xml, encoding="utf-8")
    return path


def test_junit_total_reads_the_test_count(tmp_path):
    assert RG.junit_total(_junit(tmp_path, tests=3122)) == 3122


def test_junit_total_returns_none_when_the_report_is_missing(tmp_path):
    assert RG.junit_total(tmp_path / "absent.xml") is None


def test_junit_total_returns_none_on_a_corrupt_report(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text("<testsuites", encoding="utf-8")
    assert RG.junit_total(path) is None


def test_floor_problems_accepts_a_count_at_or_above_the_floor(tmp_path):
    assert RG.floor_problems(_junit(tmp_path, tests=3000), baseline=3000) == []


def test_floor_problems_rejects_a_count_under_the_floor(tmp_path):
    problems = RG.floor_problems(_junit(tmp_path, tests=12), baseline=3000)
    assert problems and "12" in problems[0]


def test_floor_problems_rejects_an_unreadable_report(tmp_path):
    """A missing report means the count is unknown - that must not read as 'above the floor'."""
    problems = RG.floor_problems(tmp_path / "absent.xml", baseline=3000)
    assert problems, "an unknown count must fail closed, not pass"


def test_the_real_ci_workflow_still_declares_the_dependency_set():
    """ci_test_dependencies() scrapes `pip install` lines out of the real ci.yml, and the
    pre-push hook builds its `uv run --with ...` line from the result. A workflow edit that
    leaves zero or duplicate `pip install` lines silently empties or doubles that list, and
    nothing else would notice: the preflight just stops preflighting."""
    root = Path(__file__).resolve().parents[4]
    assert (root / ".github" / "workflows" / "ci.yml").exists(), root
    deps = RG.ci_test_dependencies(root)
    assert deps == ["pytest", "PyYAML", "lxml", "defusedxml", "ruamel.yaml", "httpx2", "mdit_py_plugins"], deps
    assert len(deps) == len(set(deps)), "duplicated pip install lines double the dependency set"


# --------------------------------------------------------------------------
# The floor is derived from a checked-in baseline, not a hardcoded constant,
# and it is measured on COLLECTED tests rather than passed ones: skips are
# platform-dependent (Windows and macOS legitimately skip POSIX-only tests),
# so a floor on "passed" would drift by platform rather than by real coverage.
# --------------------------------------------------------------------------


def test_baseline_is_checked_in_and_matches_the_real_suite():
    root = Path(__file__).resolve().parents[4]
    baseline = RG.expected_collected(root)
    assert baseline > 3000, baseline


def test_floor_from_baseline_allows_a_small_dip(tmp_path):
    """Marking a handful of tests POSIX-only must not trip the gate."""
    assert RG.floor_problems(_junit(tmp_path, tests=2980), baseline=3000) == []


def test_floor_from_baseline_rejects_a_real_collapse(tmp_path):
    problems = RG.floor_problems(_junit(tmp_path, tests=2000), baseline=3000)
    assert problems and "2000" in problems[0]


def test_floor_names_the_baseline_to_update(tmp_path):
    """A gate that blocks must say how to unblock it deliberately."""
    problems = RG.floor_problems(_junit(tmp_path, tests=10), baseline=3000)
    assert any("baseline" in p.lower() for p in problems)


def test_a_grown_suite_is_never_a_failure(tmp_path):
    assert RG.floor_problems(_junit(tmp_path, tests=9999), baseline=3000) == []


# --------------------------------------------------------------------------
# Non-ASCII tracked paths. Git C-quotes them (core.quotePath), so a scanner that
# opens the file by the name git printed opens nothing, and a fail-open turns
# that into a clean verdict on a file it never read.
# The name is built from an escape so this file itself stays ASCII.
# --------------------------------------------------------------------------

UMLAUT_NAME = "f\u00e4hig.py"


def test_git_paths_returns_names_that_open_a_real_file(tmp_path):
    """The seam every scanner enumerates through.

    Without -z, git prints the literal "f\\303\\244hig.py", quotes included, which names no file
    on disk. Both names must come back as paths that exist, or the caller skips one in silence.
    """
    git_repo(tmp_path, {"plain.py": "x = 1\n", UMLAUT_NAME: "x = 1\n"})
    rc, paths = RG._git_paths(tmp_path, "ls-files")
    assert rc == 0
    assert sorted(paths) == sorted(["plain.py", UMLAUT_NAME])
    assert all((tmp_path / p).exists() for p in paths)


@pytest.mark.parametrize("name", ["plain.py", UMLAUT_NAME])
def test_secrets_scans_a_file_whatever_its_name_encodes(tmp_path, name):
    """The ASCII twin is the control: it must pass for the same reason the other must.

    Proven 2026-08-28 with exactly this pair - the quoted path raised inside read_bytes, the
    `except OSError` swallowed it, and the file carrying the token was never scanned while the
    gate reported clean. This check is the automated enforcement of the no-secrets rule, and the
    tree it guards is SMB-exported and edited from Windows, so an umlaut in a filename is
    ordinary rather than exotic.
    """
    git_repo(tmp_path, {name: "token = " + GH_TOKEN + "\n"})
    assert any("GitHub token" in f for f in RG.check_secrets(tmp_path))


@pytest.mark.parametrize("name", ["plain.py", UMLAUT_NAME])
def test_lf_endings_flags_crlf_whatever_the_name_encodes(tmp_path, name):
    """Same defect, second scanner - and nothing previously proved this check FIRES at all."""
    (tmp_path / name).write_bytes(b"x = 1\r\ny = 2\r\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert any(name in f for f in RG.check_lf_endings(tmp_path))


# The LF check reads the BLOB a commit or push ships, never the checkout ([620]). Under Git for
# Windows' default core.autocrlf=true an LF blob is checked out with CRLF, so a check reading the
# working tree blocked every correct commit there, and passed a CRLF blob whose checkout was LF.
# The CRLF checkout is written byte for byte, so the case runs on any OS.

def _committed_py(tmp_path, data):
    """A repo whose HEAD and index hold `a.py` with ``data``."""
    (tmp_path / "a.py").write_bytes(data)
    _g(tmp_path, "init", "-q", ".")
    _g(tmp_path, "add", "-A")
    _g(tmp_path, "commit", "-qm", "base")
    return tmp_path


def test_lf_endings_passes_an_lf_blob_with_a_crlf_checkout(tmp_path):
    root = _committed_py(tmp_path, b"x = 1\ny = 2\n")
    (root / "a.py").write_bytes(b"x = 1\r\ny = 2\r\n")      # what autocrlf=true checks out

    assert RG.check_lf_endings(root) == []
    assert RG.check_lf_endings(root, stage=RG.STAGE_HEAD) == []


def test_lf_endings_flags_a_staged_crlf_blob_whatever_the_checkout_holds(tmp_path):
    root = _committed_py(tmp_path, b"x = 1\n")
    (root / "a.py").write_bytes(b"x = 1\r\n")
    _g(root, "add", "a.py")
    (root / "a.py").write_bytes(b"x = 1\n")                 # the checkout no longer shows it

    assert any("a.py" in f for f in RG.check_lf_endings(root))
    assert RG.check_lf_endings(root, stage=RG.STAGE_HEAD) == []   # staged is not pushed


def test_lf_endings_flags_a_committed_crlf_blob_on_a_push(tmp_path):
    root = _committed_py(tmp_path, b"x = 1\r\n")
    (root / "a.py").write_bytes(b"x = 1\n")

    assert any("a.py" in f for f in RG.check_lf_endings(root, stage=RG.STAGE_HEAD))


def test_lf_endings_reads_a_commit_all_from_disk(tmp_path):
    # `git commit -a` stages the checkout when it runs, so its CRLF is what it ships; a plain
    # commit of the same index ships the LF blob.
    root = _committed_py(tmp_path, b"x = 1\n")
    (root / "a.py").write_bytes(b"x = 1\r\n")

    every = RG.mirror_stage("git commit -qam x", "Bash", str(root))
    assert any("a.py" in f for f in RG.check_lf_endings(root, stage=every))
    assert RG.check_lf_endings(root, stage=RG.STAGE_INDEX) == []


def test_a_replayed_commit_keeps_the_git_config_its_environment_carries(tmp_path):
    # The real commit sees the GIT_CONFIG_* entries of the environment it runs in; here the module
    # fixture pins core.autocrlf=false over a repo whose own config says true, as Git for Windows'
    # system config does. The replay once set GIT_CONFIG_COUNT to its own two entries, dropped the
    # pin, staged with autocrlf=true and reported an LF blob for a commit that ships CRLF.
    root = _committed_py(tmp_path, b"x = 1\n")
    _g(root, "config", "core.autocrlf", "true")
    (root / "a.py").write_bytes(b"x = 1\r\n")

    every = RG.mirror_stage("git commit -qam x", "Bash", str(root))
    assert any("a.py" in f for f in RG.check_lf_endings(root, stage=every))
    _g(root, "commit", "-qam", "x")
    assert any("a.py" in f for f in RG.check_lf_endings(root, stage=RG.STAGE_HEAD))


def git_repo_with_origin(tmp_path, files):
    """A repo carrying an origin/master ref, so the origin-comparing checks actually run.

    Both checks below return [] whenever `git merge-base HEAD origin/master` does not resolve, so
    without this ref they pass while asserting nothing.
    """
    git_repo(tmp_path, files)
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                    "commit", "-q", "--no-verify", "-m", "base"], cwd=tmp_path, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path,
                          capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "update-ref", "refs/remotes/origin/master", head],
                   cwd=tmp_path, check=True)
    return tmp_path


def test_changed_vs_origin_returns_a_non_ascii_path_unquoted(tmp_path):
    """`git diff --name-only` quotes exactly like `ls-files` does.

    These paths feed a regex that decides whether a changed SKILL.md needs its skill-writer
    receipt, so a quoted name does not merely look wrong - it stops matching, and the receipt
    requirement silently lapses for that skill.
    """
    git_repo_with_origin(tmp_path, {UMLAUT_NAME: "x = 1\n", "plain.py": "x = 1\n"})
    (tmp_path / UMLAUT_NAME).write_text("x = 2\n", encoding="utf-8")
    (tmp_path / "plain.py").write_text("x = 2\n", encoding="utf-8")
    assert sorted(RG._changed_vs_origin(tmp_path)) == sorted(["plain.py", UMLAUT_NAME])


def test_version_bumped_fires_when_a_plugin_file_changes_without_a_bump(tmp_path):
    """Coverage for a check that had none, in both directions.

    Quoting cannot change THIS verdict - the function only tests the changed list for emptiness,
    and a quoted path is just as non-empty - so this is not a quoting regression test. It is here
    because the check now enumerates through a helper it did not use before, and nothing else
    proves it still fires, or still goes quiet once the version moves.
    """
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _stage(tmp_path, "plugins/bitranox/hooks/x.py", "x = 2\n")
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path))
    _stage(tmp_path, pj, '{"version": "1.0.1"}\n')
    assert RG.check_version_bumped(tmp_path) == []


def test_version_bumped_fires_for_a_new_staged_plugin_file(tmp_path):
    """A brand-new file under plugins/bitranox ships once it is staged, and needs a bump then."""
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    write(tmp_path / "plugins" / "bitranox" / "hooks" / "new_hook.py", "y = 1\n")
    assert RG.check_version_bumped(tmp_path) == []          # untracked: this commit ships none of it
    subprocess.run(["git", "add", "plugins/bitranox/hooks/new_hook.py"], cwd=tmp_path, check=True)
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path))


def test_version_bumped_ignores_a_peers_unstaged_plugin_edit(tmp_path):
    """The gate rule [98]/[99] share: a half-done edit nobody staged never blocks a commit."""
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    (tmp_path / "plugins" / "bitranox" / "hooks" / "x.py").write_text("x = 2\n", encoding="utf-8")
    _stage(tmp_path, "notes.md", "unrelated\n")
    assert RG.check_version_bumped(tmp_path) == []
    # `git commit -a` takes the edit from disk itself, so it ships and needs the bump.
    selection = RG.CommitSelection("all", where=str(tmp_path))
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path, stage=selection))


def _commit_tracked(root, msg):
    """`git commit -am`: commit the index plus every tracked file's edit, never an untracked file.

    Distinct from `_commit_all` further down (`add -A` first): a second module-level `def` of one
    name used to replace this one for every caller, so these tests ran with `add -A`.
    """
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit",
                    "-q", "--no-verify", "-am", msg], cwd=root, check=True)


def _origin_moves_on(root, version, rel="plugins/bitranox/hooks/peer.py"):
    """Advance origin/master past HEAD by a commit that changes plugins/ and sets ``version``,
    leaving HEAD where it was: a checkout behind its origin."""
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                          text=True, check=True).stdout.strip()
    _stage(root, rel, "peer = 1\n")
    _stage(root, "plugins/bitranox/.claude-plugin/plugin.json", '{"version": "%s"}\n' % version)
    _commit_tracked(root, "peer release")
    subprocess.run(["git", "update-ref", "refs/remotes/origin/master", "HEAD"], cwd=root, check=True)
    subprocess.run(["git", "reset", "-q", "--hard", head], cwd=root, check=True)


def test_version_bumped_passes_a_behind_checkout_whose_commit_leaves_plugins_alone(tmp_path):
    """[99]: diffed against origin's TIP, origin's own plugins/ change read as this commit's."""
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _origin_moves_on(tmp_path, "1.0.0")      # origin changed plugins/ and kept the version
    _stage(tmp_path, "notes.md", "unrelated\n")
    assert RG.check_version_bumped(tmp_path) == []
    assert RG.check_version_bumped(tmp_path, stage=RG.STAGE_HEAD) == []


def test_version_bumped_refuses_an_unbumped_change_in_a_behind_checkout(tmp_path):
    """The tip-only comparison let this through: origin's version differs from ours, so ours
    'looked' bumped while this change never moved it from the fork point."""
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _origin_moves_on(tmp_path, "1.1.0")
    _stage(tmp_path, "plugins/bitranox/hooks/x.py", "x = 2\n")
    fails = RG.check_version_bumped(tmp_path)
    assert any("still 1.0.0" in f and "fork point" in f for f in fails), fails


def test_version_refusal_names_a_bump_left_unstaged_in_the_working_tree(tmp_path):
    """The check reads the STAGED plugin.json: a bump written to disk but never `git add`ed was
    refused as 'still 1.0.0', which sent the reader looking for a bump that had already happened."""
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _stage(tmp_path, "plugins/bitranox/hooks/x.py", "x = 2\n")
    (tmp_path / pj).write_text('{"version": "1.0.1"}\n', encoding="utf-8")   # bumped, not staged
    fails = RG.check_version_bumped(tmp_path)
    assert any("staged plugin.json" in f and "still 1.0.0" in f for f in fails), fails
    assert any("working tree" in f and "1.0.1" in f and "git add" in f for f in fails), fails


def test_version_refusal_adds_no_unstaged_hint_when_the_working_tree_is_not_bumped(tmp_path):
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _stage(tmp_path, "plugins/bitranox/hooks/x.py", "x = 2\n")
    fails = RG.check_version_bumped(tmp_path)
    assert any("still 1.0.0" in f for f in fails), fails
    assert not any("git add" in f for f in fails), fails


def test_version_bumped_refuses_a_bump_to_the_number_origin_already_published(tmp_path):
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _origin_moves_on(tmp_path, "1.0.1")
    _stage(tmp_path, "plugins/bitranox/hooks/x.py", "x = 2\n")
    _stage(tmp_path, pj, '{"version": "1.0.1"}\n')
    fails = RG.check_version_bumped(tmp_path)
    assert any("1.0.1" in f and "origin/master" in f for f in fails), fails
    _stage(tmp_path, pj, '{"version": "1.0.2"}\n')           # control: bumped past origin's
    assert RG.check_version_bumped(tmp_path) == []


def test_version_bumped_on_a_push_reads_head(tmp_path):
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n"})
    _stage(tmp_path, "plugins/bitranox/hooks/x.py", "x = 2\n")
    _commit_tracked(tmp_path, "change")
    _stage(tmp_path, pj, '{"version": "1.0.1"}\n')           # staged, not committed: not pushed
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path, stage=RG.STAGE_HEAD))
    _commit_tracked(tmp_path, "bump")
    assert RG.check_version_bumped(tmp_path, stage=RG.STAGE_HEAD) == []


def test_version_bumped_ignores_untracked_files_outside_the_plugin_and_ignored_ones(tmp_path):
    """Control for the untracked branch: it is scoped to plugins/bitranox and honours .gitignore."""
    pj = "plugins/bitranox/.claude-plugin/plugin.json"
    git_repo_with_origin(tmp_path, {pj: '{"version": "1.0.0"}\n',
                                    "plugins/bitranox/hooks/x.py": "x = 1\n",
                                    ".gitignore": "*.log\n"})
    write(tmp_path / "notes.txt", "outside the plugin\n")
    write(tmp_path / "plugins" / "bitranox" / "hooks" / "run.log", "ignored\n")
    assert RG.check_version_bumped(tmp_path) == []


PJ_REL = "plugins/bitranox/.claude-plugin/plugin.json"


def bumped_repo(tmp_path, changelog):
    """A repo whose plugin.json is bumped past origin/master, carrying `changelog` as its
    CHANGELOG.md. Pass None to ship no changelog at all."""
    files = {PJ_REL: '{"version": "1.0.0"}\n', "plugins/bitranox/hooks/x.py": "x = 1\n"}
    if changelog is not None:
        files["CHANGELOG.md"] = changelog
    git_repo_with_origin(tmp_path, files)
    (tmp_path / PJ_REL).write_text('{"version": "1.0.1"}\n', encoding="utf-8")
    return tmp_path


def test_changelog_fires_when_a_bump_ships_without_an_entry(tmp_path):
    """The motivating case: a version reaches installs with nothing recorded about it.

    This is the direction that actually happened - 153 shipped versions had no entry when the
    check was written - so it is the one that must stay covered.
    """
    bumped_repo(tmp_path, "# Changelog\n\n## [1.0.0]\n\n- the previous one\n")
    failures = RG.check_changelog_current_version(tmp_path)
    assert any("1.0.1" in f and "no `## [1.0.1]` heading" in f for f in failures)


def test_changelog_is_quiet_once_the_entry_exists(tmp_path):
    """The check must be able to report the other answer, or it asserts nothing above."""
    bumped_repo(tmp_path, "# Changelog\n\n## [1.0.1]\n\n- the new one\n\n## [1.0.0]\n")
    assert RG.check_changelog_current_version(tmp_path) == []


def test_changelog_accepts_the_older_dated_heading_shape(tmp_path):
    """Two heading shapes ship in the real file: `## [5.290.0]` and `## [5.207.0] - 2026-08-16`.

    264 of the historical headings carry the dated suffix. A matcher built only against the
    current shape passes every recent version and rejects every old one, so it would fire on a
    correct entry the day anyone wrote one in the older style.
    """
    bumped_repo(tmp_path, "# Changelog\n\n## [1.0.1] - 2026-08-31\n\n- dated shape\n")
    assert RG.check_changelog_current_version(tmp_path) == []


def test_version_sync_fires_when_pyproject_and_manifest_disagree(tmp_path):
    """The drift this check exists for, in the direction that actually happened.

    A wheel built at one version shipping a CLI that reports another: every test passed,
    because nothing compared the two files.
    """
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json",
          json.dumps({"name": "bitranox", "version": "1.0.0"}))
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\nversion = "1.1.0"\n')
    failures = RG.check_version_sync(tmp_path)
    assert any("1.1.0" in f and "1.0.0" in f for f in failures)


def test_version_sync_is_quiet_when_they_match(tmp_path):
    """It must be able to report the other answer, or the test above asserts nothing."""
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json",
          json.dumps({"name": "bitranox", "version": "2.3.4"}))
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\nversion = "2.3.4"\n')
    assert RG.check_version_sync(tmp_path) == []


def test_version_sync_skips_a_repo_with_no_pyproject(tmp_path):
    """Not every checkout is a Python distribution; absence is not a violation."""
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json",
          json.dumps({"name": "bitranox", "version": "2.3.4"}))
    assert RG.pyproject_version(tmp_path) is None
    assert RG.check_version_sync(tmp_path) == []


def test_version_sync_fires_when_pyproject_carries_no_readable_version(tmp_path):
    """A pyproject that is PRESENT but whose version cannot be read is a finding, not a pass.

    Absence of the file means "not a distribution" and is the legitimate skip tested above. A
    file that is there and unreadable is a different answer: reporting no failures asserts the
    two versions AGREE, which is the one thing this check cannot know when it never learned
    either of them.
    """
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json",
          json.dumps({"name": "bitranox", "version": "2.3.4"}))
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\n')
    failures = RG.check_version_sync(tmp_path)
    assert failures, "a present pyproject with no readable version must be reported"
    assert any("pyproject.toml" in f for f in failures)


def test_version_sync_fires_when_the_manifest_cannot_be_read(tmp_path):
    """The same argument from the manifest's side.

    plugin.json is what the installed CLI reports at runtime, so a malformed one is exactly the
    state that ships a tool misreporting its own version - the defect this check was written for.
    """
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json", "{ not json")
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\nversion = "2.3.4"\n')
    failures = RG.check_version_sync(tmp_path)
    assert failures, "an unreadable manifest must be reported, not skipped"
    assert any("plugin.json" in f for f in failures)


def test_version_sync_fires_when_the_manifest_is_missing_beside_a_pyproject(tmp_path):
    """run_checks only ever runs against the marketplace root, where the manifest is not optional.

    The --mirror-of entry point returns before run_checks, so no tool repo reaches this check
    and an absent manifest here means the marketplace checkout is incomplete.
    """
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\nversion = "2.3.4"\n')
    failures = RG.check_version_sync(tmp_path)
    assert failures, "a missing manifest must be reported, not skipped"


def test_version_sync_fires_on_a_pyproject_that_is_not_valid_toml(tmp_path):
    """Invalid TOML is a file to repair, and the message must say so rather than blaming a key.

    The version line here is perfectly readable to the eye, which is exactly why a line-scanning
    fallback would have answered "1.2.3" and passed while tomllib rejects the file.
    """
    write(tmp_path / "plugins/bitranox/.claude-plugin/plugin.json",
          json.dumps({"name": "bitranox", "version": "1.2.3"}))
    write(tmp_path / "pyproject.toml", '[project\nname = "x"\nversion = "1.2.3"\n')
    failures = RG.check_version_sync(tmp_path)
    assert failures, "a pyproject that cannot be parsed must be reported, not skipped"
    assert any("not valid TOML" in f for f in failures)


def _versions_across_origin(root: Path) -> tuple[object, object] | None:
    """(origin/master's plugin.json version, the checkout's), or None with no origin/master: what
    a fixture below must show before its check means anything."""
    rc, old_blob, _ = RG._git(root, "show", "origin/master:" + PJ_REL)
    if rc != 0:
        return None
    new: object = json.loads((root / PJ_REL).read_text(encoding="utf-8")).get("version")
    old: object = json.loads(old_blob).get("version")
    return old, new


def test_changelog_fires_on_an_undocumented_version_with_no_bump(tmp_path):
    """The discriminating case against the diff-shaped predecessor.

    Nothing changed here - the version on disk equals the one on origin/master - and the check
    must STILL fire, because the invariant is about what the manifest NAMES, not about what
    moved. The diff form went quiet on exactly this state, which is why it was inert in CI on a
    push to master: by then the commit that made the bump IS origin/master.
    """
    git_repo_with_origin(tmp_path, {PJ_REL: '{"version": "1.0.0"}\n',
                                    "CHANGELOG.md": "# Changelog\n\n## [0.9.0]\n"})
    assert _versions_across_origin(tmp_path) == ("1.0.0", "1.0.0"), "fixture must show NO bump"
    assert any("1.0.0" in f for f in RG.check_changelog_current_version(tmp_path))


def test_changelog_reports_a_missing_changelog_file(tmp_path):
    """A tree with no CHANGELOG.md at all is a violation, not a skip - otherwise deleting the
    file is the way to silence the check."""
    bumped_repo(tmp_path, None)
    assert any("no CHANGELOG.md" in f for f in RG.check_changelog_current_version(tmp_path))


def test_changelog_needs_no_origin_master(tmp_path):
    """It must answer in a repo with no remote-tracking ref at all.

    A CI checkout need not have one, and dropping the diff is precisely what frees the check
    from depending on a ref being fetched. The predecessor returned [] here, which reads as a
    pass on a tree that is actually undocumented.
    """
    git_repo(tmp_path, {PJ_REL: '{"version": "2.0.0"}\n', "CHANGELOG.md": "# Changelog\n"})
    assert _versions_across_origin(tmp_path) is None, "fixture must have no origin/master"
    assert any("2.0.0" in f for f in RG.check_changelog_current_version(tmp_path))


def test_changelog_heading_matcher_rejects_a_version_that_merely_appears(tmp_path):
    """A prose mention of the version is not an entry.

    `changelog_documents` anchors on a heading, so a body line naming 1.0.1 - which is what a
    "still missing" note looks like - must not satisfy the requirement it is complaining about.
    """
    body = "# Changelog\n\n## [1.0.0]\n\n- 1.0.1 is still missing and not covered here\n"
    bumped_repo(tmp_path, body)
    assert RG.changelog_documents(tmp_path, "1.0.1") is False
    assert RG.check_changelog_current_version(tmp_path) != []


# --------------------------------------------------------------------------
# check_ragged_tables - the repo opts itself into the tool's --strict behaviour
# --------------------------------------------------------------------------


def _repo_with_table(tmp_path, table_md):
    """A tree carrying the real reformat_tables.py, since the check imports it rather than
    re-implementing the fence walk."""
    make_repo(tmp_path)
    real = Path(RG.__file__).resolve().parents[1] / "skills" / "docs-md-table-formatting" \
        / "reformat_tables.py"
    dest = tmp_path / "plugins/bitranox/skills/docs-md-table-formatting/reformat_tables.py"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
    write(tmp_path / "docs/page.md", table_md)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


def test_ragged_tables_flags_a_long_row(tmp_path):
    root = _repo_with_table(tmp_path, "| a | b |\n|---|---|\n| 1 | 2 | 3 |\n")
    failures = RG.check_ragged_tables(root)
    assert failures, failures
    assert "docs/page.md:3:" in "\n".join(failures[1:]), failures


def test_ragged_tables_names_the_file_the_way_git_does(tmp_path):
    """The finding names a repo-relative POSIX path, on every platform.

    The tool echoes back whatever path it is handed, so handing it an absolute one put the
    runner's home directory into the message - and on Windows the native separator made the
    assertion above fail while the check itself was working (CI, windows-latest py3.13,
    2026-08-31). Asserting the RELATIVE form fails on POSIX too, so the platform bug is
    reproducible here rather than only on a runner.
    """
    root = _repo_with_table(tmp_path, "| a | b |\n|---|---|\n| 1 | 2 | 3 |\n")
    body = "\n".join(RG.check_ragged_tables(root)[1:])
    assert body.strip().startswith("docs/page.md:"), body
    assert str(root) not in body, body
    assert "\\" not in body, body


def test_ragged_tables_flags_a_short_row(tmp_path):
    root = _repo_with_table(tmp_path, "| a | b | c |\n|---|---|---|\n| 1 | 2 |\n")
    failures = RG.check_ragged_tables(root)
    assert failures, failures
    assert "docs/page.md:3:" in "\n".join(failures[1:]), failures


def test_ragged_tables_passes_a_clean_table(tmp_path):
    """The control: a well-formed table must NOT be reported, or the check blocks every push."""
    root = _repo_with_table(tmp_path, "| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert RG.check_ragged_tables(root) == []


def test_ragged_tables_fails_open_without_the_tool(tmp_path):
    """Unable to enumerate is not evidence of a violation - same contract as the other checks."""
    make_repo(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert RG.check_ragged_tables(tmp_path) == []


# ---- a shipped tool must be routable, or say why it is not ---------------------------------------

def _real_nudge():
    return RG._toolbox_nudge_module(Path(RG.__file__).resolve().parents[3])


def _tmp_toolbox(tmp_path, *tools):
    """A tree holding a compuse-toolbox scripts dir, with every exempt tool present.

    Two things this fixture has to get right, both learned by getting them wrong. The hook must be
    INJECTED by the caller, because the check loads it from the tree it is given and a tmp tree has
    no hooks dir - without that, these tests all pass by degrading to silence, asserting nothing
    while looking exactly like tests that work. And every currently-exempt tool must EXIST here,
    or the stale-exemption arm fires seven times and drowns the finding under test.
    """
    scripts = tmp_path / "plugins" / "bitranox" / "skills" / "compuse-toolbox" / "scripts"
    scripts.mkdir(parents=True)
    for tool in (*_real_nudge().NO_COMMAND_SHAPE, *tools):
        (scripts / (tool + ".py")).write_text("x", encoding="utf-8")
    return scripts


def test_toolbox_rule_coverage_passes_on_the_shipped_tree():
    """The real tree must satisfy the gate, or it would block every commit from now on."""
    assert RG.toolbox_rule_coverage_failures(Path(RG.__file__).resolve().parents[3]) == []


def test_toolbox_rule_coverage_fails_for_a_tool_with_neither_a_rule_nor_a_reason(tmp_path,
                                                                                monkeypatch):
    """The whole point of the sweep: adding a tool must not be able to leave it unroutable.

    Five tools shipped with no trigger at all while every gate stayed green, because the check
    beside this one lints CHANGED paths only and nothing ever re-examined the rest.
    """
    _tmp_toolbox(tmp_path, "brand_new_tool")
    nudge = _real_nudge()
    fails = RG.toolbox_rule_coverage_failures(tmp_path, nudge=nudge)
    assert len(fails) == 1 and "brand_new_tool" in fails[0]


def test_toolbox_rule_coverage_accepts_a_recorded_reason(tmp_path, monkeypatch):
    """A tool whose chore is a QUESTION has no command shape, and forcing a rule would invent a
    bad one. An explicit, committed reason is the escape hatch - and it must be explicit."""
    _tmp_toolbox(tmp_path, "unshaped_tool")
    nudge = _real_nudge()
    monkeypatch.setitem(nudge.NO_COMMAND_SHAPE, "unshaped_tool",
                        ("asked while reading, not typed",
                         "no candidate exists: the chore produces no command of its own"))
    assert RG.toolbox_rule_coverage_failures(tmp_path, nudge=nudge) == []


def test_toolbox_rule_coverage_reports_an_exemption_for_a_tool_that_no_longer_ships(tmp_path,
                                                                                    monkeypatch):
    """A stale exemption stops meaning anything and nothing says so - the same silent rot the
    gate exists to prevent, one level up."""
    _tmp_toolbox(tmp_path)
    nudge = _real_nudge()
    monkeypatch.setitem(nudge.NO_COMMAND_SHAPE, "retired_tool", "gone")
    fails = RG.toolbox_rule_coverage_failures(tmp_path, nudge=nudge)
    assert any("retired_tool" in f for f in fails)


def test_an_exemption_without_evidence_fails_the_gate(tmp_path, monkeypatch):
    """A bare reason is an opinion, and a gate an author satisfies by typing a sentence is advice.

    The entry has to say what was TRIED. This test exists because the map was restructured from a
    string to a (reason, evidence) pair and the whole suite stayed green - the gate only ever read
    the KEYS, so nothing noticed the values had changed shape at all.
    """
    _tmp_toolbox(tmp_path, "opinion_only")
    nudge = _real_nudge()
    monkeypatch.setitem(nudge.NO_COMMAND_SHAPE, "opinion_only", "no shape, trust me")
    fails = RG.toolbox_rule_coverage_failures(tmp_path, nudge=nudge)
    assert any("opinion_only" in f and "evidence" in f for f in fails)


def test_an_exemption_with_an_empty_evidence_half_fails_too(tmp_path, monkeypatch):
    """The pair shape alone is satisfiable with an empty string, which is the same non-answer."""
    _tmp_toolbox(tmp_path, "half_filled")
    nudge = _real_nudge()
    monkeypatch.setitem(nudge.NO_COMMAND_SHAPE, "half_filled", ("a real reason", "   "))
    assert any("half_filled" in f for f in RG.toolbox_rule_coverage_failures(tmp_path, nudge=nudge))


def test_every_shipped_exemption_carries_both_halves():
    """The live map must satisfy the rule it enforces on everyone else."""
    assert RG.toolbox_rule_coverage_failures(Path(RG.__file__).resolve().parents[3]) == []


# --------------------------------------------------------------------------
# --mirrors: the full sweep of every mirrored pair (audit_mirrors)
# --------------------------------------------------------------------------


def _marketplace_in(public):
    root = public / "KI" / "bitranox-skills"
    write(root / "plugins" / "bitranox" / ".claude-plugin" / "plugin.json",
          json.dumps({"name": "bitranox", "version": "1.0.0"}))
    return root


def test_audit_mirrors_counts_a_drifted_pair_and_names_it(tmp_path, monkeypatch, capsys):
    public = _mirror_tree(tmp_path, TWIN_BODY.replace("One paragraph", "A DIFFERENT paragraph"))

    assert RG.audit_mirrors(_marketplace_in(public), mirrors=THING) == 1
    out = capsys.readouterr().out
    assert "DRIFT   coding-python-thing" in out
    assert "1 of 1 mirrored pairs have drifted." in out


def test_audit_mirrors_reports_in_sync_skipped_and_unlisted_pairs(tmp_path, monkeypatch, capsys):
    # An in-sync pair and a twin that is not checked out are both zero; a twin the manifest does
    # not list is a finding of its own - unlisted, that pair is never checked at all - so it counts
    # toward the exit code without being called drift.
    public = _mirror_tree(tmp_path)
    write(public / "KI" / "bitranox-skills" / "plugins" / "bitranox" / "skills" / "coding-python-other"
          / "SKILL.md", MIRROR_BODY.replace("the thing", "the other thing"))
    write(public / "libs" / "other" / "skills" / "python-other" / "SKILL.md",
          TWIN_BODY.replace("the thing", "the other thing"))
    table = {**THING, "coding-python-absent": "libs/absent/skills/python-absent"}
    root = _marketplace_in(public)

    assert RG.audit_mirrors(root, mirrors=table) == 1
    out = capsys.readouterr().out
    assert "in sync coding-python-thing" in out
    assert "SKIP    coding-python-absent" in out
    assert "UNLISTED coding-python-other" in out
    assert "0 of 2 mirrored pairs have drifted." in out
    assert "1 twin is not listed in MIRRORED_SKILLS" in out

    _in_repo(monkeypatch, root)
    _cli(monkeypatch, "--mirrors")
    assert RG.main(parts=_parts(mirrors=table)) == 1


def test_audit_mirrors_with_no_public_tree_compares_nothing(tmp_path, capsys):
    assert RG.audit_mirrors(tmp_path / "elsewhere" / "bitranox-skills", mirrors=THING) == 0
    assert "no public/ tree" in capsys.readouterr().out


@pytest.mark.parametrize("twin_body, expected", [
    (TWIN_BODY.replace("One paragraph", "A DIFFERENT paragraph"), 1),
    (TWIN_BODY, 0),
], ids=["drifted", "in-sync"])
def test_the_mirrors_flag_exits_on_the_drift_count(tmp_path, monkeypatch, twin_body, expected):
    public = _mirror_tree(tmp_path, twin_body)
    root = _marketplace_in(public)
    _in_repo(monkeypatch, root)
    _cli(monkeypatch, "--mirrors")

    assert RG.main(parts=_parts()) == expected


# --------------------------------------------------------------------------
# --pytest-only, end to end: the exits CI relies on, driven through a real subprocess
# --------------------------------------------------------------------------

_GATE = Path(RG.__file__).resolve()


def _pytest_only(repo):
    # A git hook or a linked worktree can export GIT_DIR and friends; git reads them before cwd,
    # so the child must not inherit them or it would resolve the wrong repo.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTEST_"))}
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=env)
    return subprocess.run([sys.executable, str(_GATE), "--pytest-only"], cwd=repo, env=env,
                          capture_output=True, text=True, timeout=120)


def _suite_repo(tmp_path, tests, floor=None):
    repo = tmp_path / "repo"
    for rel, body in tests.items():
        write(repo / rel, body)
    if floor is not None:
        write(repo / "plugins" / "bitranox" / "hooks" / RG.BASELINE_FILE, json.dumps({"collected": floor}))
    return repo


def test_pytest_only_fails_when_the_suite_collects_nothing(tmp_path):
    # pytest exits 5 on zero collected; passing that through as success is how a renamed dir or
    # a broken glob reads as a green CI run with nothing tested.
    # A run that tested nothing could not answer the question, so it is 2, not the 1 of a failure.
    proc = _pytest_only(_suite_repo(tmp_path, {"pkg/not_a_test.py": "x = 1\n"}))
    assert proc.returncode == 2, proc.stderr
    assert "collected no tests" in proc.stderr


def test_pytest_only_maps_a_collection_error_to_could_not_run(tmp_path):
    # pytest exits 2 (interrupted) when a test module cannot be imported; 3 and 4 likewise leave
    # the 0/1 answer set. None of them is a test result, so none may read as one.
    proc = _pytest_only(_suite_repo(tmp_path, {"t/test_broken.py": "import no_such_module_xyz\n",
                                               "t/test_ok.py": "def test_ok():\n    assert True\n"}))
    assert proc.returncode == 2, proc.stderr


def test_pytest_only_fails_when_the_count_is_under_the_floor(tmp_path):
    proc = _pytest_only(_suite_repo(tmp_path, {"t/test_one.py": "def test_one():\n    assert True\n"},
                                    floor=500))
    assert proc.returncode == 1, proc.stderr
    assert RG.BASELINE_FILE in proc.stderr


def test_pytest_only_passes_a_suite_at_the_floor(tmp_path):
    # Control: the same one-test suite with a floor it meets.
    proc = _pytest_only(_suite_repo(tmp_path, {"t/test_one.py": "def test_one():\n    assert True\n"},
                                    floor=1))
    assert proc.returncode == 0, proc.stderr


def test_pytest_only_passes_a_failing_run_s_exit_code_through(tmp_path):
    proc = _pytest_only(_suite_repo(tmp_path, {"t/test_bad.py": "def test_bad():\n    assert False\n"},
                                    floor=1))
    assert proc.returncode == 1
    assert "collected no tests" not in proc.stderr


# --------------------------------------------------------------------------
# Which repository the hook judges: the one the gated command TARGETS
# --------------------------------------------------------------------------


def _init_git(root):
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


def _sh(path):
    """`path` as a Bash command operand: double-quoted, forward slashes.

    Unquoted, a Windows path loses its backslashes to the shell - bash reads `cd C:\\a\\b` as
    `cd C:ab` - and the gate's tokenizer reads it the same way, so a fixture written with the raw
    path tests the fallback instead of the move on Windows."""
    return '"%s"' % path.as_posix()


def _hook_event(monkeypatch, cwd, command):
    """Drive hook mode the way Claude Code does: the session sits in `cwd`, the command may move."""
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["repo-gate.py"])
    event = {"cwd": str(cwd), "tool_name": "Bash", "tool_input": {"command": command}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))


def test_a_commit_that_cds_into_the_marketplace_is_judged_there(tmp_path, monkeypatch, capsys):
    # Measured 2026-09-27: commits made with `cd <worktree> && git commit` from a session sitting in
    # a stale main checkout were judged against that checkout, so five unbumped plugins/ commits
    # PASSED and two later ones were blocked for a version they did not carry. The session's cwd
    # is not where the commit lands; the gate must follow the command.
    session = _init_git(tmp_path / "elsewhere")
    target = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, f"cd {_sh(target)} && git commit -m x")

    assert RG.main(parts=_parts()) == 2
    assert "blocked" in capsys.readouterr().err


def test_a_commit_with_dash_c_into_the_marketplace_is_judged_there(tmp_path, monkeypatch):
    session = _init_git(tmp_path / "elsewhere")
    target = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, f"git -C {_sh(target)} commit -m x")

    assert RG.main(parts=_parts()) == 2


def test_a_commit_that_cds_out_of_the_marketplace_is_not_judged_by_it(tmp_path, monkeypatch):
    # The other direction: a session sitting in a marketplace checkout with a violation must not
    # block a commit the command makes in an unrelated repository.
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    target = _init_git(tmp_path / "elsewhere")
    _hook_event(monkeypatch, session, f"cd {_sh(target)} && git commit -m x")

    assert RG.main(parts=_parts()) == 0


def test_a_push_that_cds_into_the_marketplace_is_judged_there(tmp_path, monkeypatch):
    session = _init_git(tmp_path / "elsewhere")
    target = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, f"cd {_sh(target)} && git push origin master")

    assert RG.main(parts=_parts()) == 2


def test_a_commit_into_a_directory_outside_any_repo_is_not_judged(tmp_path, monkeypatch):
    # git fails there by itself; blocking it for the session repo's violations would be noise.
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    plain = tmp_path / "plain"
    plain.mkdir()
    _hook_event(monkeypatch, session, f"cd {_sh(plain)} && git commit -m x")

    assert RG.main(parts=_parts()) == 0


def test_a_target_that_does_not_exist_falls_back_to_the_session_repo(tmp_path, monkeypatch):
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, f"cd {_sh(tmp_path / 'no-such-dir')} && git commit -m x")

    assert RG.main(parts=_parts()) == 2


def test_an_unquoted_backslash_path_falls_back_to_the_session_repo(tmp_path, monkeypatch):
    # Bash reads `cd C:\a\b` as `cd C:ab`, and so does the tokenizer; the mangled name exists
    # nowhere, so the gate judges the session's repository rather than guess.
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, "cd C:\\no\\such\\repo && git commit -m x")

    assert RG.main(parts=_parts()) == 2


def test_a_commit_that_does_not_move_is_judged_in_the_session_repo(tmp_path, monkeypatch):
    # Control for the three above: the same violating checkout, no cd, must still block.
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, "git commit -m x")

    assert RG.main(parts=_parts()) == 2


def test_an_unreadable_target_falls_back_to_the_session_repo(tmp_path, monkeypatch):
    # `cd "$X"` cannot be resolved from the text. Guessing would judge a repo the commit may not
    # touch, so the gate keeps judging the session's own checkout, as it always did.
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    _hook_event(monkeypatch, session, 'cd "$X" && git commit -m x')

    assert RG.main(parts=_parts()) == 2


def test_mirror_of_compares_the_checkout_it_is_run_from(tmp_path, monkeypatch, capsys):
    # Measured 2026-09-27: run from a worktree on origin/master while the main checkout was 194
    # commits behind, --mirror-of reported DRIFT whose '-' lines were the NEW text, while --mirrors
    # from the same worktree said in sync. The main checkout is only a fallback for a caller that
    # is not standing in a marketplace checkout at all (a tool repo's release pipeline).
    public = _mirror_tree(tmp_path)
    stale = public / "KI" / "bitranox-skills" / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md"
    stale.write_text(MIRROR_BODY.replace("One paragraph", "An OLD paragraph"), encoding="utf-8")
    worktree = make_repo(public / "KI" / "bitranox-skills" / ".claude" / "worktrees" / "wt")
    write(worktree / "plugins" / "bitranox" / "skills" / "coding-python-thing" / "SKILL.md", MIRROR_BODY)
    _init_git(worktree)
    monkeypatch.chdir(worktree)

    rc = RG.audit_mirror_of(public / "libs" / "thing", mirrors=THING)

    assert "in sync" in capsys.readouterr().out
    assert rc == 0


def test_a_continued_line_push_with_a_quoted_dash_c_is_judged_where_it_lands(tmp_path, monkeypatch):
    # The verb walk lost a `git -c credential.helper='!gh auth git-credential' push` written on
    # continued lines, git_verb_dir returned None, and the gate fell back to judging the SESSION repo.
    session = _init_git(make_repo(tmp_path / "bitranox-skills", bad_skill=True))
    target = _init_git(tmp_path / "elsewhere")
    cmd = (f"cd {_sh(target)} \\\n && git add f \\\n"
           " && git -c credential.helper='!gh auth git-credential' push origin main")
    _hook_event(monkeypatch, session, cmd)

    assert RG.main(parts=_parts()) == 0


# --- a commit whose target sits in a variable, and a marketplace worktree outside public/ ---------
#
# Measured 2026-10-19: `W=<marketplace worktree under /tmp>; cd "$W" && git commit` from a session
# parked in a tool repo was refused DRIFT. The gate could not read `cd "$W"`, fell back to the
# session's repository and judged THAT repo's mirror - a repo the commit was not touching - and the
# message said "a skill this repo ships", naming neither repo. Had it followed the cd, the worktree
# sat outside public/, where the marketplace side found no twin tree and checked nothing at all.

def _marketplace_worktree(root, where):
    _g(root, "worktree", "add", "-q", "-b", "mwt", str(where))
    return where


def test_hook_root_follows_a_cd_into_a_variable_the_command_assigned(tmp_path):
    session = _init_git(tmp_path / "session")
    target = _init_git(tmp_path / "target")
    event = {"cwd": str(session), "tool_name": "Bash",
             "tool_input": {"command": f'W={_sh(target)}; cd "$W" && git commit -m x'}}

    assert RG.hook_root(event).resolve() == target.resolve()


def test_a_fallback_block_names_the_repo_it_judged_and_why(tmp_path, monkeypatch, capsys):
    public, _root, tool = _published_pair(tmp_path)
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    _hook_event(monkeypatch, tool, 'cd "$SOMEWHERE" && git commit -m x')

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert str(tool) in err, "the block must name the repository it judged"
    assert "could not be read" in err, "and say it judged the session's repo because the cd was unreadable"
    # The remedy must name a spelling the gate can read on Windows too: there a rooted path that is
    # not a drive (/path/to/repo itself) is a Git Bash mount, which reads as unknown.
    assert "/c/..." in err and "mount table" in err


def test_a_block_after_a_readable_cd_names_the_repo_without_a_fallback_note(tmp_path, monkeypatch, capsys):
    # Control: the note is about the fallback, so a commit the gate followed must not carry it.
    public, _root, tool = _published_pair(tmp_path)
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "add", "-A")
    _hook_event(monkeypatch, tool, f"cd {_sh(tool)} && git commit -m x")

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert str(tool) in err and "could not be read" not in err


def test_a_marketplace_worktree_outside_public_still_checks_its_mirror(tmp_path, monkeypatch):
    _public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, tmp_path / "elsewhere" / "mwt")
    _drift(tool / TW_SKILL, TWIN_BODY)
    _g(tool, "commit", "-qam", "drift")
    _touch_marketplace_skill(mwt)

    fails = RG.check_skill_mirrors(mwt, mirrors=THING)

    assert len(fails) == 1 and IN_PROGRESS in fails[0]


def test_a_marketplace_worktree_outside_public_passes_when_in_sync(tmp_path, monkeypatch):
    # Control for the arm above: the same worktree with the twin unchanged has nothing to report.
    _public, root, _tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, tmp_path / "elsewhere" / "mwt")
    _touch_marketplace_skill(mwt)

    assert RG.check_skill_mirrors(mwt, mirrors=THING) == []


def test_the_mirror_audit_runs_from_a_marketplace_worktree_outside_public(tmp_path, monkeypatch, capsys):
    _public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, tmp_path / "elsewhere" / "mwt")
    _drift(tool / TW_SKILL, TWIN_BODY)

    assert RG.audit_mirrors(mwt, mirrors=THING) == 1
    assert IN_PROGRESS in capsys.readouterr().out


def test_changed_vs_origin_does_not_list_a_peer_s_pushed_path_as_ours(tmp_path):
    """A checkout BEHIND origin listed every path origin gained since as its own change.

    The checklist rule only survived that because reading the peer's missing file raised OSError
    and was skipped; the decision ledger check reads the shipped text and would refuse on it.
    """
    git_repo_with_origin(tmp_path, {"mine.md": "a\n", "theirs.md": "b\n"})
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, capture_output=True,
                          text=True, check=True).stdout.strip()
    (tmp_path / "theirs.md").write_text("b2\n", encoding="utf-8")
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit",
                    "-qam", "peer", "--no-verify"], cwd=tmp_path, check=True)
    subprocess.run(["git", "update-ref", "refs/remotes/origin/master", "HEAD"], cwd=tmp_path,
                   check=True)
    subprocess.run(["git", "reset", "-q", "--hard", base], cwd=tmp_path, check=True)
    (tmp_path / "mine.md").write_text("a2\n", encoding="utf-8")

    assert RG._changed_vs_origin(tmp_path) == ["mine.md"]


def test_changed_vs_origin_on_a_diverged_checkout_lists_our_commit_not_the_peer_s(tmp_path):
    """Local commits ahead of origin AND origin moved ahead: only our side is ours.

    Diffed against origin's tip, the peer's pushed path shows up too, because HEAD lacks it.
    """
    git_repo_with_origin(tmp_path, {"mine.md": "a\n", "theirs.md": "b\n"})
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, capture_output=True,
                          text=True, check=True).stdout.strip()
    ident = ["-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    (tmp_path / "theirs.md").write_text("b2\n", encoding="utf-8")
    subprocess.run(["git", *ident, "commit", "-qam", "peer", "--no-verify"], cwd=tmp_path,
                   check=True)
    subprocess.run(["git", "update-ref", "refs/remotes/origin/master", "HEAD"], cwd=tmp_path,
                   check=True)
    subprocess.run(["git", "reset", "-q", "--hard", base], cwd=tmp_path, check=True)
    (tmp_path / "mine.md").write_text("a2\n", encoding="utf-8")
    subprocess.run(["git", *ident, "commit", "-qam", "ours", "--no-verify"], cwd=tmp_path,
                   check=True)

    assert RG._changed_vs_origin(tmp_path) == ["mine.md"]


def test_merge_base_is_none_without_an_origin_ref(tmp_path):
    git_repo(tmp_path, {"x.md": "a\n"})
    assert RG._merge_base(tmp_path) is None


# --------------------------------------------------------------------------
# The skill decision ledger: the commit and push gate (check_skill_decisions) and the CI sweep
# --------------------------------------------------------------------------

LEDGER_SKILL = "plugins/bitranox/skills/devops-bmk"
LEDGER_REL = LEDGER_SKILL + "/.skillwriter/decisions.jsonl"
RULE_TEXT = "Intro.\n\nbmk alone, shared across projects.\n"


@pytest.fixture
def _bare_git_env(monkeypatch):
    """No inherited variable may point the tests' git, or the gate's, at another repository.

    A push from a linked worktree exports GIT_DIR to its hooks, and this suite runs from one. The
    GIT_CONFIG_* pins of `_lf_git_eol_config` stay.
    """
    for key in list(os.environ):
        if key.startswith("GIT_") and not key.startswith("GIT_CONFIG_"):
            monkeypatch.delenv(key)


def _ledger_line(text_anchor="bmk alone, shared across projects", *, ensure_ascii=True, **over):
    entry = {"v": 1, "date": "2026-11-05", "kind": "rule", "topic": "env-model",
             "decision": "bmk installs alone.", "why": "Measured on bmk 3.8.0.",
             "evidence": {"tier": "measured", "text": "release notes"},
             "reopen_if": "bmk changes its env model.", "anchors": [text_anchor],
             "supersedes": [], "refs": [], "origin": "authored"}
    entry.update(over)
    entry["id"] = SD.entry_id(entry)
    return json.dumps(entry, ensure_ascii=ensure_ascii) + "\n", entry


def _ledger_repo(tmp_path, ledger_lines):
    """A repo whose HEAD and origin/master hold the skill with ``ledger_lines`` as its ledger.

    Written byte for byte (`write`), not through `git_repo`'s text mode: a CRLF fixture on Windows
    would differ from the LF ledger a test stages, which the append-only check would refuse.
    """
    write(tmp_path / LEDGER_SKILL / "SKILL.md", RULE_TEXT)
    write(tmp_path / LEDGER_REL, "".join(ledger_lines))
    return git_repo_with_origin(tmp_path, {})


def _stage(root, rel, data):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    subprocess.run(["git", "add", rel], cwd=root, check=True)


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_change_that_drops_a_live_anchor_is_refused_with_the_reason(tmp_path):
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "Intro.\n\nbmk installs per project now.\n")
    logged = []
    fails = RG.check_skill_decisions(root, RG.STAGE_INDEX, log=logged.append)
    assert len(fails) == 1 and entry["id"] in fails[0] and entry["why"] in fails[0]
    assert "skill_decisions.py add" in fails[0]
    assert [r["entry_id"] for r in logged] == [entry["id"]]
    assert set(logged[0]) == {"time", "skill", "entry_id", "problem"}
    assert logged[0]["skill"] == "devops-bmk"


@pytest.mark.usefixtures("_bare_git_env")
def test_a_superseding_entry_staged_with_the_change_passes(tmp_path):
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    new_line, _ = _ledger_line("each project gets its own bmk env", decision="per project",
                               supersedes=[entry["id"]])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "Intro.\n\nNow each project gets its own bmk env.\n")
    _stage(root, LEDGER_REL, line + new_line)
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_an_unstaged_edit_does_not_block_a_commit(tmp_path):
    """The index is what the commit carries: a half-done working copy is not part of it."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    write(root / LEDGER_SKILL / "SKILL.md", "half-done rewrite\n")
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_push_reads_head_not_the_index(tmp_path):
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "dropped\n")
    assert RG.check_skill_decisions(root, RG.STAGE_HEAD, log=lambda r: None) == []
    # The control: the same tree read at the index is refused, so HEAD's pass is not vacuous.
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) != []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_removed_ledger_line_is_refused(tmp_path):
    line, _ = _ledger_line()
    second, _ = _ledger_line(topic="second")
    root = _ledger_repo(tmp_path, [line, second])
    _stage(root, LEDGER_REL, second)
    logged = []
    fails = RG.check_skill_decisions(root, RG.STAGE_INDEX, log=logged.append)
    assert any("append-only" in f for f in fails)
    assert any("append-only" in r["problem"] for r in logged)


@pytest.mark.usefixtures("_bare_git_env")
def test_an_appended_ledger_line_is_not_an_append_only_breach(tmp_path):
    line, _ = _ledger_line()
    second, _ = _ledger_line(topic="second")
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_REL, line + second)
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_deleting_the_ledger_but_keeping_the_skill_is_refused(tmp_path):
    """The ledger is gone from disk and index alike, so only HEAD and the fork point still hold
    it."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    subprocess.run(["git", "rm", "-q", LEDGER_REL], cwd=root, check=True)
    fails = RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None)
    assert any("append-only" in f and "line 1" in f for f in fails)


@pytest.mark.usefixtures("_bare_git_env")
def test_deleting_the_whole_skill_takes_its_ledger_with_it(tmp_path):
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    subprocess.run(["git", "rm", "-rq", LEDGER_SKILL], cwd=root, check=True)
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_another_skill_s_broken_ledger_does_not_block_an_unrelated_commit(tmp_path):
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    write(root / LEDGER_SKILL / "SKILL.md", "dropped, but not staged and not this commit\n")
    _stage(root, "plugins/bitranox/hooks/x.py", "x = 1\n")
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_ledger_holding_a_raw_u2028_in_a_string_passes(tmp_path):
    """One JSON line holding a raw U+2028 is ONE line: only b"\\n" ends a ledger line.

    str.splitlines would cut the line at the U+2028 into two halves that are not JSON, so a valid
    ledger written with ensure_ascii=False would be refused.
    """
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    wide, _ = _ledger_line(topic="wide", ensure_ascii=False,
                           decision="bmk installs alone." + chr(0x2028) + "Still one entry.")
    assert chr(0x2028) in wide
    _stage(root, LEDGER_REL, line + wide)
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_non_utf8_ledger_line_is_refused_naming_skill_ledger_and_line(tmp_path):
    """A byte that is not UTF-8 is refused, never read as U+FFFD.

    The bad line is built so that a lenient decode (errors="replace") turns it into a VALID entry:
    its decision holds U+FFFD and its id was computed over that, so only a strict per-line decode
    can tell the shipped bytes are not the entry.
    """
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    fake, _ = _ledger_line(topic="fake", ensure_ascii=False,
                           decision="bmk installs alone " + chr(0xFFFD) + ".")
    bad = fake.encode("utf-8").replace(chr(0xFFFD).encode("utf-8"), b"\xff")
    _stage(root, LEDGER_REL, line.encode("utf-8") + bad)
    logged = []
    fails = RG.check_skill_decisions(root, RG.STAGE_INDEX, log=logged.append)
    assert len(fails) == 1
    assert "devops-bmk" in fails[0] and LEDGER_REL in fails[0]
    assert "line 2" in fails[0] and "not UTF-8" in fails[0]
    assert "\n" not in fails[0]
    assert [r["entry_id"] for r in logged] == [""]


@pytest.mark.usefixtures("_bare_git_env")
def test_the_default_log_appends_to_the_audit_dir_and_never_raises(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path / "repo", [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "dropped\n")
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX) != []
    sink = home / ".claude" / "self-improve-audit" / "skill-decision-gate.jsonl"
    records = [json.loads(x) for x in sink.read_text(encoding="utf-8").splitlines()]
    assert [r["entry_id"] for r in records] == [entry["id"]]
    # An audit dir that cannot hold the log (a FILE where the dir should be) still refuses cleanly.
    sink.unlink()
    sink.parent.rmdir()
    sink.parent.write_text("not a dir\n", encoding="utf-8")
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX) != []


@pytest.mark.usefixtures("_bare_git_env")
def test_ci_sweeps_every_ledger_in_the_working_tree(tmp_path):
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    write(root / LEDGER_SKILL / "SKILL.md", "dropped\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    fails = RG.check_all_skill_decisions(root)
    assert len(fails) == 1 and entry["id"] in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_ci_sweep_names_the_ledger_and_line_of_a_malformed_one(tmp_path):
    root = _ledger_repo(tmp_path, ["{not json\n"])
    fails = RG.check_all_skill_decisions(root)
    assert len(fails) == 1 and LEDGER_REL in fails[0] and "line 1" in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_run_checks_wires_the_decision_check_in_both_modes(tmp_path, monkeypatch):
    """The hook judges the index of a touched skill; --ci sweeps every ledger on disk."""
    # run_checks logs a refusal through the default sink, which must not land in the real HOME.
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "dropped\n")
    parts = RG.GateParts(mirrors={})
    hook = RG.run_checks(root, ci=False, run_pytest=False, parts=parts)
    ci = RG.run_checks(root, ci=True, run_pytest=False, parts=parts)
    assert any(entry["id"] in f for f in hook)
    assert any(entry["id"] in f for f in ci)
    # The sweep and the per-change check both see this anchor: CI reports it once.
    assert len([f for f in ci if entry["id"] in f]) == 1


def _commit_all(root, message):
    """Commit everything under ``root`` with a fixed identity, so no user config is needed."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    subprocess.run(["git", "add", "-A"], cwd=root, check=True, env=env)
    subprocess.run(["git", "commit", "-q", "--no-verify", "-m", message], cwd=root, check=True,
                   env=env)


def _git_out(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          check=True).stdout.strip()


@pytest.mark.usefixtures("_bare_git_env")
def test_a_push_judges_a_committed_ledger_change_whose_index_and_working_copy_were_reverted(
        tmp_path):
    """A push ships HEAD: a ledger line removed in a commit is judged even once the index and the
    working copy hold the fork point's ledger again, which leaves nothing for the merge-base
    diff."""
    line, _ = _ledger_line()
    second, _ = _ledger_line(topic="second")
    root = _ledger_repo(tmp_path, [line, second])
    base = _git_out(root, "rev-parse", "HEAD")
    write(root / LEDGER_REL, second)
    _commit_all(root, "drop a ledger line")
    subprocess.run(["git", "checkout", base, "--", LEDGER_REL], cwd=root, check=True)
    assert RG._changed_vs_origin(root) == []
    fails = RG.check_skill_decisions(root, RG.STAGE_HEAD, log=lambda r: None)
    assert any("append-only" in f and "line 1" in f for f in fails)
    # The commit carries the restored index, so the same tree judged as a commit passes.
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.parametrize("stage", [RG.STAGE_INDEX, RG.STAGE_HEAD])
@pytest.mark.usefixtures("_bare_git_env")
def test_a_skill_dir_removed_from_disk_but_still_shipped_is_judged_on_what_ships(tmp_path, stage):
    """`rm -rf` without `git rm` deletes nothing a commit or push ships: the index (and HEAD)
    still carry the skill, so its staged or committed text is what is judged, not the empty disk."""
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "Intro.\n\nbmk installs per project now.\n")
    if stage == RG.STAGE_HEAD:
        _commit_all(root, "drop the anchor")
    shutil.rmtree(root / LEDGER_SKILL)
    fails = RG.check_skill_decisions(root, stage, log=lambda r: None)
    assert len(fails) == 1 and entry["id"] in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_a_skill_deleted_with_git_rm_after_a_staged_edit_passes(tmp_path):
    """The control for the removed-dir case: here the stage itself ships no SKILL.md, so the
    skill is deleted and its ledger goes with it."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", "Intro.\n\nbmk installs per project now.\n")
    subprocess.run(["git", "rm", "-rqf", LEDGER_SKILL], cwd=root, check=True)
    assert not (root / LEDGER_SKILL).exists()
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.parametrize("stage", [RG.STAGE_INDEX, RG.STAGE_HEAD])
@pytest.mark.usefixtures("_bare_git_env")
def test_a_checkout_behind_origin_is_not_judged_on_origin_s_newer_ledger(tmp_path, stage):
    """Origin gained an entry in another skill's ledger after this checkout forked. Judged against
    origin's tip instead of the merge-base, this checkout would read as having removed it."""
    other = "plugins/bitranox/skills/other-skill"
    other_line, _ = _ledger_line("other rule text", topic="other")
    write(tmp_path / other / "SKILL.md", "Other rule text.\n")
    write(tmp_path / other / ".skillwriter/decisions.jsonl", other_line)
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    newer, _ = _ledger_line("a newer rule", topic="newer")
    write(root / other / "SKILL.md", "Other rule text.\n\nA newer rule.\n")
    write(root / other / ".skillwriter/decisions.jsonl", other_line + newer)
    _commit_all(root, "origin moves on")
    subprocess.run(["git", "update-ref", "refs/remotes/origin/master", "HEAD"], cwd=root,
                   check=True)
    subprocess.run(["git", "reset", "-q", "--hard", "HEAD~1"], cwd=root, check=True)
    _stage(root, LEDGER_SKILL + "/references/notes.md", "A note.\n")
    _stage(root, "plugins/bitranox/hooks/x.py", "x = 1\n")
    if stage == RG.STAGE_HEAD:
        _commit_all(root, "an unrelated change")
    assert RG.check_skill_decisions(root, stage, log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_commit_naming_paths_is_judged_on_its_selection_not_the_working_tree(tmp_path):
    """`git commit -- SKILL.md` takes SKILL.md from disk and leaves the unstaged ledger change out,
    so the superseding entry sitting in the working copy is not part of what this commit ships."""
    line, entry = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    new_line, _ = _ledger_line("each project gets its own bmk env", decision="per project",
                               supersedes=[entry["id"]])
    write(root / LEDGER_SKILL / "SKILL.md", "Intro.\n\nNow each project gets its own bmk env.\n")
    write(root / LEDGER_REL, line + new_line)
    only_md = RG.CommitSelection("only", [LEDGER_SKILL + "/SKILL.md"], where=root)
    fails = RG.check_skill_decisions(root, only_md, log=lambda r: None)
    assert len(fails) == 1 and entry["id"] in fails[0]
    # The controls: naming the ledger too ships the supersede, and the plain index ships neither.
    both = RG.CommitSelection("only", [LEDGER_SKILL + "/SKILL.md", LEDGER_REL], where=root)
    assert RG.check_skill_decisions(root, both, log=lambda r: None) == []
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


@pytest.mark.parametrize("target", ["docs/old.jsonl",
                                    "plugins/bitranox/skills/other-skill/kept.jsonl"])
@pytest.mark.usefixtures("_bare_git_env")
def test_a_ledger_moved_out_of_its_skill_with_git_mv_is_refused(tmp_path, target):
    """git's rename detection lists a move under its NEW path only, so the skill the ledger left
    was no candidate and the move passed; the old path must be listed as removed."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    (root / target).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "mv", LEDGER_REL, target], cwd=root, check=True)
    fails = RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None)
    assert any("present at the fork point, was changed or removed" in f and LEDGER_REL in f
               for f in fails)


@pytest.mark.usefixtures("_bare_git_env")
def test_ci_on_a_pull_request_refuses_a_ledger_line_removed_with_its_anchor(tmp_path, monkeypatch):
    """A PR's HEAD sits above origin/master, so the append-only half has a fork point to read in
    CI too. Line 1 and its anchor are both gone, which leaves the sweep nothing to object to: the
    remaining ledger matches the remaining text."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    first, _ = _ledger_line()
    second, _ = _ledger_line("release names its version", topic="second")
    write(tmp_path / LEDGER_SKILL / "SKILL.md",
          RULE_TEXT + "\nEach release names its version.\n")
    write(tmp_path / LEDGER_REL, first + second)
    root = git_repo_with_origin(tmp_path, {})
    write(root / LEDGER_SKILL / "SKILL.md", "Intro.\n\nEach release names its version.\n")
    write(root / LEDGER_REL, second)
    _commit_all(root, "drop the first rule and its entry")
    parts = RG.GateParts(mirrors={})
    assert RG.check_all_skill_decisions(root) == []           # the sweep alone passes it
    ci = RG.run_checks(root, ci=True, run_pytest=False, parts=parts)
    assert any("append-only" in f and "line 1" in f for f in ci)


RENAMED_SKILL = "plugins/bitranox/skills/devops-bmk2"
#: Long enough that dropping the rule line leaves git's rename detection pairing the SKILL.md.
LONG_RULE_TEXT = ("Intro.\n\n" + "".join("Unchanged context line %d.\n" % n for n in range(12))
                  + "\nbmk alone, shared across projects.\n")


def _renamed_skill_repo(tmp_path, *, keep_ledger):
    """A repo whose skill was renamed with `git mv` after its fork point; with ``keep_ledger``
    False the moved SKILL.md lost the rule line and the moved ledger was emptied, on disk."""
    line, _ = _ledger_line()
    write(tmp_path / LEDGER_SKILL / "SKILL.md", LONG_RULE_TEXT)
    write(tmp_path / LEDGER_REL, line)
    root = git_repo_with_origin(tmp_path, {})
    subprocess.run(["git", "mv", LEDGER_SKILL, RENAMED_SKILL], cwd=root, check=True)
    if not keep_ledger:
        write(root / RENAMED_SKILL / "SKILL.md",
              LONG_RULE_TEXT.replace("\nbmk alone, shared across projects.\n", ""))
        write(root / RENAMED_SKILL / ".skillwriter/decisions.jsonl", "")
    return root


def _renamed_stage(root, kind):
    if kind == "index":
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        return RG.STAGE_INDEX
    if kind == "head":
        _commit_all(root, "rename the skill")
        return RG.STAGE_HEAD
    # `git commit -- <old dir> <new dir>` takes the moved files from disk, unstaged edits included.
    return RG.CommitSelection("only", [LEDGER_SKILL, RENAMED_SKILL], where=root)


@pytest.mark.parametrize("kind", ["index", "head", "selection"])
@pytest.mark.usefixtures("_bare_git_env")
def test_a_renamed_skill_carries_its_ledger_into_the_append_only_check(tmp_path, kind):
    """Renamed with `git mv`, the old name reads as deleted and the new one had no ledger at the
    fork point, so an emptied ledger passed. The new ledger answers to the old path's bytes."""
    root = _renamed_skill_repo(tmp_path, keep_ledger=False)
    fails = RG.check_skill_decisions(root, _renamed_stage(root, kind), log=lambda r: None)
    new_ledger = RENAMED_SKILL + "/.skillwriter/decisions.jsonl"
    assert any("append-only" in f and new_ledger in f and LEDGER_REL in f and "line 1" in f
               for f in fails), fails


@pytest.mark.parametrize("kind", ["index", "head", "selection"])
@pytest.mark.usefixtures("_bare_git_env")
def test_a_renamed_skill_with_its_ledger_and_text_intact_passes(tmp_path, kind):
    root = _renamed_skill_repo(tmp_path, keep_ledger=True)
    assert RG.check_skill_decisions(root, _renamed_stage(root, kind), log=lambda r: None) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_deleted_skill_plus_a_new_one_sharing_a_helper_file_is_no_rename(tmp_path):
    """git pairs ANY identical file, so a new skill holding the deleted one's conftest.py read as
    its rename and was refused for an empty ledger it never had. Only a paired SKILL.md or ledger
    makes a rename."""
    line, _ = _ledger_line()
    helper = "import sys\nsys.path.insert(0, 'scripts')\n"
    write(tmp_path / LEDGER_SKILL / "scripts/tests/conftest.py", helper)
    root = _ledger_repo(tmp_path, [line])
    subprocess.run(["git", "rm", "-r", "-q", LEDGER_SKILL], cwd=root, check=True)
    fresh = "plugins/bitranox/skills/totally-new"
    write(root / fresh / "SKILL.md",
          "---\nname: totally-new\n---\n# Totally new\n\nNothing in common with the old one.\n")
    write(root / fresh / "scripts/tests/conftest.py", helper)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    # control: git does pair the helper file, so the rule must look past that pairing
    pairs = RG._stage_renames(root, RG.STAGE_INDEX, RG._merge_base(root))
    assert (LEDGER_SKILL + "/scripts/tests/conftest.py",
            fresh + "/scripts/tests/conftest.py") in pairs
    assert RG.check_skill_decisions(root, RG.STAGE_INDEX, log=lambda r: None) == []


def test_jsonl_is_an_lf_checked_suffix():
    assert ".jsonl" in RG._LF_SUFFIXES


# --------------------------------------------------------------------------
# The skill-writer checklist states what the change decided: `Decisions: <ids>` or `none - <why>`
# --------------------------------------------------------------------------

def _review(tmp_path, checklist, ledger="", *, extra=None, changed_extra=()):
    """skill_review_failures over a changed SKILL.md plus ``checklist``, no git: the working
    tree."""
    rel = "plugins/bitranox/skills/s1/"
    files = {rel + "SKILL.md": "x\n", rel + ".skillwriter/checklist-1.md": checklist}
    if ledger:
        files[rel + ".skillwriter/decisions.jsonl"] = ledger
    for path, text in {**files, **(extra or {})}.items():
        write(tmp_path / path, text)
    return RG.skill_review_failures(tmp_path, list(files) + list(changed_extra),
                                    read_original=lambda rel: None)


def test_a_checklist_without_a_decisions_line_is_refused(tmp_path):
    fails = _review(tmp_path, "- [x] RED\n- [x] GREEN\n")
    assert len(fails) == 1 and "Decisions:" in fails[0] and "skills/s1" in fails[0]


def test_decisions_none_with_a_reason_passes(tmp_path):
    assert _review(tmp_path, "- [x] RED\nDecisions: none - wording only, no rule changed\n") == []


@pytest.mark.parametrize("line", [
    "Decisions: none",                   # no reason at all
    "Decisions: none -",                 # the dash, still no reason
    "Decisions: none - ",                # a reason of whitespace only
    "Decisions: nothing - reworded",     # not the keyword
    "Decisions: d-2026110-0123abcd",     # a malformed id: seven date digits
    "Decisions: d-20261105-0123abcd d-20261105-0123abce",   # ids not separated by a comma
    "- [ ] Decisions: none - an open box",  # only a ticked box may precede the key
    "> Decisions: none - quoted",        # a blockquote is not a list marker
    "[x] Decisions: none - a box without a list marker",
])
def test_a_decisions_line_not_in_the_required_form_is_refused(tmp_path, line):
    fails = _review(tmp_path, "- [x] RED\n%s\n" % line)
    assert any("no 'Decisions:' line" in f for f in fails)
    # The refusal shows the forms it accepts, the list-item one included.
    assert any("- [x] Decisions:" in f for f in fails)


@pytest.mark.parametrize("line", [
    "- Decisions: none - in a list item",
    "* Decisions: none - a star item",
    "+ Decisions: none - a plus item",
    "1. Decisions: none - an ordered item",
    "- [x] Decisions: none - a ticked task item",
    "- [X] Decisions: none - an upper-case tick",
    "  Decisions: none - indented",
    "    - [x] Decisions: none - an indented task item",
])
def test_a_decisions_line_after_whitespace_a_list_marker_or_a_ticked_box_passes(tmp_path, line):
    assert _review(tmp_path, "- [x] RED\n%s\n" % line) == []


def test_ids_on_a_list_item_decisions_line_are_still_looked_up(tmp_path):
    fails = _review(tmp_path, "- [x] RED\n- [x] Decisions: d-20261105-0123abcd\n")
    assert len(fails) == 1 and "d-20261105-0123abcd" in fails[0] and "ledger" in fails[0]


def test_decisions_naming_an_id_the_ledger_lacks_is_refused(tmp_path):
    fails = _review(tmp_path, "- [x] RED\nDecisions: d-20261105-0123abcd\n")
    assert len(fails) == 1 and "d-20261105-0123abcd" in fails[0] and "ledger" in fails[0]


def test_decisions_naming_an_id_a_present_ledger_lacks_is_refused(tmp_path):
    line, entry = _ledger_line()
    fails = _review(tmp_path, "- [x] RED\nDecisions: %s, d-20261105-0123abcd\n" % entry["id"],
                    ledger=line)
    assert len(fails) == 1 and "d-20261105-0123abcd" in fails[0]
    assert entry["id"] not in fails[0]           # only the id the ledger lacks is named


def test_decisions_naming_a_ledger_id_passes(tmp_path):
    line, entry = _ledger_line()
    assert _review(tmp_path, "- [x] RED\nDecisions: %s\n" % entry["id"], ledger=line) == []


def test_a_decisions_line_inside_a_code_fence_does_not_count(tmp_path):
    """Read the way `has_open_checkbox` reads a checklist: a fenced line is an example, not a
    statement, so a checklist quoting the format has still not said what it decided."""
    fenced = "- [x] RED\n\n```text\nDecisions: none - an example of the line\n```\n"
    fails = _review(tmp_path, fenced)
    assert len(fails) == 1 and "no 'Decisions:' line" in fails[0]
    # control: the same line outside the fence counts
    assert _review(tmp_path, fenced + "Decisions: none - stated\n") == []


@pytest.mark.parametrize("checklist", [
    # a fence nested in a list item stands at the item's indent, past CommonMark's three spaces
    "- [x] RED\n- [x] Format:\n\n    ```\n    Decisions: none - <reason>\n    ```\n",
    "- [x] RED\n- [x] Format:\n\n      ~~~text\n      Decisions: none - <reason>\n      ~~~\n",
    # an indented code block: four spaces after a blank line, outside any list item
    "Checked:\n\n    Decisions: none - an example of the line\n",
    "    Decisions: none - a code block opening the file\n",
    # four spaces past a list item's own content indent is a code block inside that item
    "- [x] RED\n\n      Decisions: none - code inside the item\n",
])
def test_a_decisions_line_in_an_indented_fence_or_code_block_does_not_count(tmp_path, checklist):
    fails = _review(tmp_path, checklist)
    assert len(fails) == 1 and "no 'Decisions:' line" in fails[0], fails


@pytest.mark.parametrize("checklist", [
    # a list item's own continuation paragraph is prose, not code
    "- [x] RED\n- [x] Format:\n\n    Decisions: none - a paragraph of the item\n",
    # a closed indented fence hides only its own lines
    "- [x] Format:\n\n    ```\n    Decisions: none - quoted\n    ```\n\nDecisions: none - stated\n",
    # prose after an indented code block counts again
    "Checked:\n\n    some code\n\nDecisions: none - stated\n",
])
def test_a_decisions_line_beside_an_indented_fence_or_code_block_counts(tmp_path, checklist):
    assert _review(tmp_path, checklist) == []


@pytest.mark.parametrize("text, expected", [
    # has_open_checkbox keeps its own reading: an indented line is never hidden from it
    ("Prose.\n\n    - [ ] an open box indented after a blank line\n", True),
    ("- [x] A\n\n    ```\n    - [ ] inside a list item's fence\n    ```\n", True),
    ("- [x] A\n\n```\n- [ ] quoted in a fence\n```\n", False),
])
def test_has_open_checkbox_keeps_its_three_space_fence_reading(text, expected):
    assert RG.has_open_checkbox(text) is expected


def test_a_decisions_line_in_a_checklist_that_is_not_co_changed_does_not_count(tmp_path):
    old = "plugins/bitranox/skills/s1/.skillwriter/checklist-0.md"
    stale = {old: "- [x] RED\nDecisions: none - an earlier change\n"}
    fails = _review(tmp_path, "- [x] RED\n", extra=stale)
    assert len(fails) == 1 and "no 'Decisions:' line" in fails[0]
    # control: once that checklist is part of the change too, its line counts
    assert _review(tmp_path, "- [x] RED\n", extra=stale, changed_extra=[old]) == []


def test_a_broken_ledger_is_left_to_the_decision_check(tmp_path):
    """An id cannot be looked up in a ledger that does not parse; `check_skill_decisions` refuses
    that ledger by its line, so this rule does not add a second, false 'not in the ledger'."""
    assert _review(tmp_path, "- [x] RED\nDecisions: d-20261105-0123abcd\n",
                   ledger="{not json\n") == []


def _decision_change(tmp_path, *, stage_ledger):
    """A repo whose skill change names a NEW ledger entry, staged with it or only on disk."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    new_line, new = _ledger_line(decision="bmk installs alone, measured again.")
    checklist = LEDGER_SKILL + "/.skillwriter/checklist-1.md"
    _stage(root, LEDGER_SKILL + "/SKILL.md", RULE_TEXT + "More.\n")
    _stage(root, checklist, "- [x] RED\nDecisions: %s\n" % new["id"])
    if stage_ledger:
        _stage(root, LEDGER_REL, line + new_line)
    else:
        write(root / LEDGER_REL, line + new_line)
    return root, [LEDGER_SKILL + "/SKILL.md", checklist], new["id"]


@pytest.mark.usefixtures("_bare_git_env")
def test_an_id_only_in_the_working_tree_ledger_is_refused_at_the_index_stage(tmp_path):
    """The commit carries the index: an entry written but never staged is not in what ships."""
    root, changed, new_id = _decision_change(tmp_path, stage_ledger=False)
    fails = RG.skill_review_failures(root, changed, read_original=lambda rel: None,
                                     stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and new_id in fails[0]
    _stage(root, LEDGER_REL, (root / LEDGER_REL).read_bytes())          # control: stage it
    assert RG.skill_review_failures(root, changed, read_original=lambda rel: None,
                                    stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_run_checks_reads_the_ledger_at_the_stage_it_judges(tmp_path, monkeypatch):
    """A push ships HEAD: a ledger entry staged but not committed passes the commit, not the
    push."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    root, changed, new_id = _decision_change(tmp_path, stage_ledger=True)
    # HEAD must ship the checklist (the checklist is read at the stage too) and only the ledger
    # entry stay staged, or the push would be refused for a missing checklist instead.
    _commit_paths(root, "the skill change without its ledger entry", changed)
    parts = RG.GateParts(mirrors={})

    def named(stage):
        fails = RG.run_checks(root, ci=False, run_pytest=False, mirror_at=stage, parts=parts)
        return [f for f in fails if "'Decisions:' names" in f]

    assert named(RG.STAGE_INDEX) == []
    pushed = named(RG.STAGE_HEAD)
    assert len(pushed) == 1 and new_id in pushed[0]


def _commit_paths(root, message, paths):
    """`git commit -- <paths>` with a fixed identity: only ``paths`` go in, the rest stays
    staged."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    subprocess.run(["git", "commit", "-q", "--no-verify", "-m", message, "--", *paths],
                   cwd=root, check=True, env=env)


_CHECKLIST = LEDGER_SKILL + "/.skillwriter/checklist-1.md"


def _checklist_change(tmp_path, staged, on_disk=None):
    """A repo whose SKILL.md change is staged with ``staged`` as its checklist (None: untracked),
    the checklist's working copy then holding ``on_disk`` when given."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    _stage(root, LEDGER_SKILL + "/SKILL.md", RULE_TEXT + "More.\n")
    if staged is not None:
        _stage(root, _CHECKLIST, staged)
    if on_disk is not None:
        write(root / _CHECKLIST, on_disk)
    return root


@pytest.mark.usefixtures("_bare_git_env")
def test_a_decisions_line_only_in_the_working_copy_is_refused_at_the_index_stage(tmp_path):
    """The commit carries the index: a line written to the checklist but never staged is not in
    it."""
    root = _checklist_change(tmp_path, "- [x] RED\n", "- [x] RED\nDecisions: none - only on disk\n")
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "no 'Decisions:' line" in fails[0]
    _stage(root, _CHECKLIST, (root / _CHECKLIST).read_bytes())          # control: stage it
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_box_ticked_only_in_the_working_copy_is_refused_at_the_index_stage(tmp_path):
    """The checkbox rule reads the checklist through the same lens as the Decisions rule."""
    root = _checklist_change(tmp_path, "- [ ] RED\nDecisions: none - fixture\n",
                             "- [x] RED\nDecisions: none - fixture\n")
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "unchecked" in fails[0] and _CHECKLIST in fails[0]
    _stage(root, _CHECKLIST, (root / _CHECKLIST).read_bytes())          # control: stage it
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_an_untracked_checklist_is_no_checklist_of_the_change(tmp_path):
    """An untracked file ships nothing, though `_changed_vs_origin` lists it as changed."""
    root = _checklist_change(tmp_path, None, "- [x] RED\nDecisions: none - never staged\n")
    assert _CHECKLIST in RG._changed_vs_origin(root)
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0]
    assert "stage it" in fails[0]
    _stage(root, _CHECKLIST, (root / _CHECKLIST).read_bytes())          # control: stage it
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_checklist_staged_then_deleted_from_the_index_is_no_checklist(tmp_path):
    """`git rm --cached` leaves the file on disk and in the change list, yet the commit drops it."""
    root = _checklist_change(tmp_path, "- [x] RED\nDecisions: none - staged once\n")
    subprocess.run(["git", "rm", "-q", "--cached", _CHECKLIST], cwd=root, check=True)
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_ticked_checklist_with_a_decisions_line_passes(tmp_path):
    """The control for the lens tests: what the index ships is complete, the disk agrees."""
    root = _checklist_change(tmp_path, "- [x] RED\nDecisions: none - fixture\n")
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_commit_naming_the_checklist_is_judged_on_its_working_copy(tmp_path):
    """`git commit -- SKILL.md <checklist>` takes the checklist from disk, so its working copy
    counts."""
    root = _checklist_change(tmp_path, "- [x] RED\n",
                             "- [x] RED\nDecisions: none - taken from disk\n")
    both = RG.CommitSelection("only", [LEDGER_SKILL + "/SKILL.md", _CHECKLIST], where=root)
    assert RG.check_skill_review(root, stage=both) == []
    # controls: the plain index still holds the line-less copy, and a selection leaving the
    # checklist out commits HEAD's (none), so neither ships the line
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    only_md = RG.CommitSelection("only", [LEDGER_SKILL + "/SKILL.md"], where=root)
    fails = RG.check_skill_review(root, stage=only_md)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_a_checklist_that_is_not_utf_8_is_refused_in_one_line(tmp_path):
    root = _checklist_change(tmp_path, b"- [x] RED\nDecisions: none - fixture\n\xff\n")
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "UTF-8" in fails[0] and _CHECKLIST in fails[0]
    assert "\n" not in fails[0]


# --------------------------------------------------------------------------
# The review and CSO checks judge the SKILL.md the commit ships, never the working tree
# --------------------------------------------------------------------------
#
# Observed: a pathspec commit of four hook files was refused over a SKILL.md it did not carry,
# whose only change was another session's unstaged edit. `_changed_vs_origin` lists that path (it
# unions the working tree), so the checks must ask what the stage ships before judging a skill.

_SKILL_MD = LEDGER_SKILL + "/SKILL.md"
_UNRELATED = "plugins/bitranox/hooks/other.py"


def _peer_edit_repo(tmp_path):
    """A repo whose merge-base, HEAD and index hold one SKILL.md and an unrelated file; on disk
    the SKILL.md then carries a peer's half-done edit and the unrelated file this commit's."""
    line, _ = _ledger_line()
    write(tmp_path / _UNRELATED, "x = 1\n")
    root = _ledger_repo(tmp_path, [line])
    write(root / _SKILL_MD, RULE_TEXT + "A peer's unfinished sentence.\n")
    write(root / _UNRELATED, "x = 2\n")
    return root


@pytest.mark.usefixtures("_bare_git_env")
def test_an_unstaged_skill_edit_demands_no_checklist_of_a_commit_that_does_not_carry_it(tmp_path):
    root = _peer_edit_repo(tmp_path)
    assert _SKILL_MD in RG._changed_vs_origin(root)          # the superset still lists it
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []
    unrelated = RG.CommitSelection("only", [_UNRELATED], where=root)
    assert RG.check_skill_review(root, stage=unrelated) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_the_same_skill_edit_shipped_still_demands_the_checklist(tmp_path):
    """The control: the narrowing drops only what the stage does not ship."""
    root = _peer_edit_repo(tmp_path)
    taken = RG.CommitSelection("only", [_SKILL_MD], where=root)    # the commit takes it from disk
    fails = RG.check_skill_review(root, stage=taken)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0]
    subprocess.run(["git", "add", _SKILL_MD], cwd=root, check=True)
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_a_skill_deleted_in_what_ships_is_still_a_review_case(tmp_path):
    """Kept as it was: a staged deletion of a skill differs from the merge-base, so it is refused
    without a shipped checklist, and its description is not linted (there is none to read)."""
    root = _peer_edit_repo(tmp_path)
    subprocess.run(["git", "rm", "-q", "-r", "--cached", LEDGER_SKILL], cwd=root, check=True)
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0]
    assert RG.check_cso(root) == []


def _commit_then_restore(root, rel):
    """Commit the working copy of ``rel``, then put the fork point's text back in index and disk.

    What is left is a change only HEAD carries: the merge-base diff of index and working tree is
    empty, while a push ships the commit."""
    base = _git_out(root, "rev-parse", "--verify", "HEAD")
    _commit_all(root, "an unpushed edit of " + rel)
    subprocess.run(["git", "checkout", base, "--", rel], cwd=root, check=True)
    assert RG._changed_vs_origin(root) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_push_reviews_a_committed_skill_edit_whose_index_and_disk_were_reverted(tmp_path):
    """A push ships HEAD, so the unpushed commit's SKILL.md edit still needs its checklist."""
    line, _ = _ledger_line()
    root = _ledger_repo(tmp_path, [line])
    write(root / _SKILL_MD, RULE_TEXT + "More.\n")
    _commit_then_restore(root, _SKILL_MD)
    fails = RG.check_skill_review(root, stage=RG.STAGE_HEAD)
    assert len(fails) == 1 and "without an updated .skillwriter/checklist" in fails[0], fails
    # The commit carries the restored index, so the same tree judged as a commit passes.
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_push_lints_a_committed_description_whose_index_and_disk_were_reverted(tmp_path):
    """The description lint takes the same push candidates as the review check."""
    root = _cso_repo(tmp_path)
    _commit_then_restore(root, _CSO_MD)
    fails = RG.check_cso(root, stage=RG.STAGE_HEAD)
    assert len(fails) == 1 and "skills/kappa" in fails[0] and "scalar" in fails[0], fails
    assert RG.check_cso(root, stage=RG.STAGE_INDEX) == []


def _pad_repo(tmp_path):
    """The formatter plus a SKILL.md holding PAD_ORIG at the merge-base, HEAD and the index."""
    _skill_with_formatter(tmp_path, PAD_ORIG)
    _g(tmp_path, "init", "-q", ".")
    _g(tmp_path, "add", "-A")
    _g(tmp_path, "commit", "-qm", "base")
    _g(tmp_path, "update-ref", "refs/remotes/origin/master", "HEAD")
    return tmp_path, "plugins/bitranox/skills/alpha/SKILL.md"


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_re_pad_is_waived_whatever_the_working_copy_holds(tmp_path):
    root, rel = _pad_repo(tmp_path)
    _stage(root, rel, PAD_NEW)
    write(root / rel, PAD_NEW.replace("| short   |", "| shorter |"))     # unstaged, not a re-pad
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_real_edit_is_not_waived_by_a_working_copy_restored_to_the_base(tmp_path):
    root, rel = _pad_repo(tmp_path)
    _stage(root, rel, PAD_NEW.replace("| short   |", "| shorter |"))
    write(root / rel, PAD_ORIG)
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "cell" in fails[0], fails


@pytest.mark.usefixtures("_bare_git_env")
def test_a_re_pad_is_judged_against_the_merge_base_when_origin_changed_the_skill_since(tmp_path):
    """A checkout behind origin: origin's tip holds a newer SKILL.md, so comparing a re-pad of the
    fork point's text with the tip reads origin's own edit as a line this change altered."""
    root, rel = _pad_repo(tmp_path)
    write(root / rel, PAD_ORIG.replace("Prose line.", "Prose line, newer on origin."))
    _g(root, "commit", "-qam", "origin moves on")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    _g(root, "reset", "-q", "--hard", "HEAD~1")
    _stage(root, rel, PAD_NEW)
    assert RG.check_skill_review(root, stage=RG.STAGE_INDEX) == []
    # control: a changed cell against the same base is still refused
    _stage(root, rel, PAD_NEW.replace("| short   |", "| shorter |"))
    fails = RG.check_skill_review(root, stage=RG.STAGE_INDEX)
    assert len(fails) == 1 and "cell" in fails[0], fails


_CSO_MD = "plugins/bitranox/skills/kappa/SKILL.md"
_CSO_GOOD = ("---\nname: kappa\ndescription: Use when kappa gadgets fail with linker errors on "
             "windows runners\n---\n\n# kappa\n")
_CSO_BAD = _CSO_GOOD.replace("description: Use", "description: >-\n  Use")


def _cso_repo(tmp_path):
    """A repo whose merge-base, HEAD and index hold a good description; the disk a block scalar."""
    root = git_repo_with_origin(tmp_path, {_CSO_MD: _CSO_GOOD})
    write(root / _CSO_MD, _CSO_BAD)
    return root


@pytest.mark.usefixtures("_bare_git_env")
def test_an_unstaged_bad_description_is_not_linted(tmp_path):
    root = _cso_repo(tmp_path)
    assert RG.check_cso(root) == []


@pytest.mark.usefixtures("_bare_git_env")
def test_a_staged_bad_description_is_linted(tmp_path):
    """The control: what the index ships is the block scalar, so the lint fires."""
    root = _cso_repo(tmp_path)
    subprocess.run(["git", "add", _CSO_MD], cwd=root, check=True)
    fails = RG.check_cso(root)
    assert len(fails) == 1 and "skills/kappa" in fails[0] and "scalar" in fails[0]


@pytest.mark.usefixtures("_bare_git_env")
def test_the_description_lint_reads_the_stage_run_checks_judges(tmp_path, monkeypatch):
    """A push ships HEAD: a bad description staged but not committed blocks the commit only."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    root = _cso_repo(tmp_path / "repo")
    subprocess.run(["git", "add", _CSO_MD], cwd=root, check=True)

    def kappa(stage):
        fails = RG.run_checks(root, ci=False, run_pytest=False, mirror_at=stage,
                              parts=RG.GateParts(mirrors={}))
        return [f for f in fails if "skills/kappa:" in f]

    assert len(kappa(RG.STAGE_INDEX)) == 1
    assert kappa(RG.STAGE_HEAD) == []


def test_decisions_ids_separated_by_a_bare_comma_pass(tmp_path):
    first, one = _ledger_line()
    second, two = _ledger_line(topic="second")
    checklist = "- [x] RED\nDecisions: %s,%s\n" % (one["id"], two["id"])
    assert _review(tmp_path, checklist, ledger=first + second) == []


# --------------------------------------------------------------------------
# A tool repo's twin answers to the MARKETPLACE copy's decision ledger
# --------------------------------------------------------------------------
#
# The mirror check alone lets a twin drop an anchored sentence whenever the marketplace holds the
# same drop where a commit accepts it (uncommitted, or in a linked worktree), while the ledger that
# records the reason stays in the marketplace. Each refusal case below keeps the marketplace text
# equal to the twin's, so only the ledger can refuse it.

MP_LEDGER = "plugins/bitranox/skills/coding-python-thing/.skillwriter/decisions.jsonl"


def _ledgered_pair(tmp_path, monkeypatch):
    """`_published_pair` whose marketplace skill also publishes a ledger entry anchoring its
    paragraph. HOME is ``tmp_path / "home"``: a decision refusal is written to the audit log."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    public, root, tool = _published_pair(tmp_path)
    line, entry = _ledger_line("One paragraph of content")
    write(root / MP_LEDGER, line)
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "ledger")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    return public, root, tool, line, entry


def _edit_both(root, tool, edit):
    """The same ``edit`` on both sides: staged in the tool repo, left uncommitted in the
    marketplace."""
    write(root / MP_SKILL, edit(MIRROR_BODY))
    write(tool / TW_SKILL, edit(TWIN_BODY))
    _g(tool, "add", "-A")


def _replace(old, new):
    return lambda body: body.replace(old, new)


def _into_the_h1(body):
    """Move the anchored paragraph into the H1 parenthetical, which the mirror convention erases."""
    for own in ("(coding-python-thing)", "(python-thing)"):
        body = body.replace(own, "(One paragraph of content)")
    return body.replace("\nOne paragraph of content.\n", "\n")


@pytest.mark.usefixtures("_bare_git_env")
@pytest.mark.parametrize("edit", [_replace("One paragraph of content.", IN_PROGRESS), _into_the_h1],
                         ids=["dropped", "kept-only-in-the-h1-parenthetical"])
def test_a_twin_that_drops_a_marketplace_anchor_is_refused(tmp_path, monkeypatch, capsys, edit):
    public, root, tool, _line, entry = _ledgered_pair(tmp_path, monkeypatch)
    _edit_both(root, tool, edit)
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert entry["id"] in err and entry["why"] in err and "skill_decisions.py add" in err
    assert str(root / MP_LEDGER) in err                     # names the ledger to supersede in
    assert "DECISION" in err and "DRIFT" not in err


@pytest.mark.usefixtures("_bare_git_env")
def test_a_twin_decision_refusal_is_audited_once_and_names_a_stale_marketplace_ref(
        tmp_path, monkeypatch, capsys):
    """Two marketplace checkouts (the main one and a linked worktree) both refuse the twin, and the
    gate reports one of them: the audit log gets that one refusal, not one per checkout read."""
    public, root, tool, _line, entry = _ledgered_pair(tmp_path, monkeypatch)
    home = tmp_path / "home"
    _g(root, "worktree", "add", "-q", "-b", "side", str(tmp_path / "mp-wt"))
    _fetched(root, 9)
    _edit_both(root, tool, _replace("One paragraph of content.", IN_PROGRESS))
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "DECISION" in err and "last fetched 9.0 days ago" in err
    sink = home / ".claude" / "self-improve-audit" / "skill-decision-gate.jsonl"
    records = [json.loads(x) for x in sink.read_text(encoding="utf-8").splitlines()]
    assert [(r["skill"], r["entry_id"]) for r in records] == [("coding-python-thing", entry["id"])]
    assert set(records[0]) == {"time", "skill", "entry_id", "problem"}


@pytest.mark.usefixtures("_bare_git_env")
def test_a_superseding_entry_the_marketplace_committed_lets_the_twin_drop_pass(
        tmp_path, monkeypatch, capsys):
    public, root, tool, line, entry = _ledgered_pair(tmp_path, monkeypatch)
    _edit_both(root, tool, _replace("One paragraph of content.", IN_PROGRESS))
    newer, _ = _ledger_line(IN_PROGRESS.rstrip("."), decision="Superseded.",
                            supersedes=[entry["id"]])
    write(root / MP_LEDGER, line + newer)
    _tool_repo_commit(monkeypatch, public, tool)
    # Uncommitted in the marketplace, the superseding entry does not count yet...
    assert RG.main(parts=_parts()) == 2
    assert entry["id"] in capsys.readouterr().err

    _g(root, "commit", "-qam", "supersede")                 # ...committed there, it does.
    _hook_stdin(monkeypatch, "git commit -m x")
    assert RG.main(parts=_parts()) == 0
    assert "DECISION" not in capsys.readouterr().err


@pytest.mark.usefixtures("_bare_git_env")
def test_a_twin_edit_that_keeps_every_anchor_passes(tmp_path, monkeypatch):
    public, root, tool, _line, _entry = _ledgered_pair(tmp_path, monkeypatch)
    _edit_both(root, tool, _replace("One paragraph of content.",
                                    "One paragraph of content.\n\nAnother one."))
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 0


# --- an UNSTAGED tool-repo fix matched by a marketplace WORKTREE, not the main checkout -----------
#
# Measured 2026-11-17 (lib_layered_config 9670b44): the marketplace side of the edit sat committed
# in a marketplace linked worktree and the tool repo's SKILL.md was right on disk but not staged.
# The worktree was the checkout that matched, yet the refusal reported was the MAIN checkout's,
# where the disk text does not match either, so it said regenerate and bump. Staging SKILL.md in
# an earlier call made the identical commit pass.

def _stage_a_first_draft(tool):
    """Stage a tool-repo edit that matches no marketplace checkout: the index both arms ship."""
    write(tool / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", "A first draft."))
    _g(tool, "add", TW_SKILL)


def test_a_tool_repo_commit_matched_by_a_marketplace_worktree_says_stage_not_regenerate(
        tmp_path, monkeypatch, capsys):
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt")
    _drift(mwt / MP_SKILL, MIRROR_BODY)
    _g(mwt, "commit", "-qam", "the marketplace side, committed in a worktree")
    _stage_a_first_draft(tool)                              # an earlier draft, staged
    _drift(tool / TW_SKILL, TWIN_BODY)                      # the fix: in sync on disk, NOT staged
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "UNSTAGED " in err and "modified but not staged" in err
    assert "Regenerate" not in err and "bump" not in err, err
    assert "git add it, then commit again" in err, err


def test_a_tool_repo_commit_no_checkout_matches_on_disk_keeps_the_regenerate_advice(
        tmp_path, monkeypatch, capsys):
    # Control: the disk text matches neither the main checkout nor the worktree.
    public, root, tool = _published_pair(tmp_path)
    mwt = _marketplace_worktree(root, public / "KI" / "bitranox-skills-wt")
    _drift(mwt / MP_SKILL, MIRROR_BODY)
    _g(mwt, "commit", "-qam", "the marketplace side, committed in a worktree")
    _stage_a_first_draft(tool)
    write(tool / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", "A DIFFERENT edit."))
    _tool_repo_commit(monkeypatch, public, tool)

    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "Regenerate" in err and "not staged" not in err


# --- a DRIFT message diffs against the CLOSEST checkout of the twin, not only its published ref ----
#
# Measured 2026-11-17 shipping 11.10.2: the twin's own gate (bmk's make test) reformatted a code
# example in a linked worktree of the tool repo, and the marketplace commit was refused three times
# with "First lines" diffed against the twin's PUBLISHED text. Those lines were the change both sides
# had made; the real difference, a blank line and a comment's spacing further on, showed only by
# calling `_mirror_differences` on the worktree by hand.

_SHARED = IN_PROGRESS + "\n\n```python\nimport your_package as lib\nlib.run()\n```\n"
_FORMATTED = _SHARED + "\nA tail line,  formatted by the twin's gate."
_UNFORMATTED = _SHARED + "A tail line, as the marketplace wrote it."


def _twin_formatted_in_a_worktree(public, root, tool):
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-fmt", branch="twt")
    write(twt / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", _FORMATTED))
    _g(twt, "commit", "-qam", "the twin's edit, as its gate formatted it")
    write(root / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", _UNFORMATTED))
    _g(root, "add", "-A")
    return twt


@pytest.mark.parametrize("stage", [RG.STAGE_INDEX, RG.STAGE_HEAD])
def test_a_drift_message_shows_the_diff_against_the_closest_twin_checkout(tmp_path, stage):
    public, root, tool = _published_pair(tmp_path)
    twt = _twin_formatted_in_a_worktree(public, root, tool)
    if stage == RG.STAGE_HEAD:
        _g(root, "commit", "-qm", "the marketplace side")

    fails = RG.check_skill_mirrors(root, stage=stage, notices=[], mirrors=THING)

    assert len(fails) == 1
    first_lines = fails[0].split("First lines")[-1]
    assert "formatted by the twin's gate" in first_lines, fails[0]
    assert "-One paragraph of content." not in first_lines, "that is the change both sides made"
    assert str(twt) in fails[0], "the message must name the checkout it diffed against"


def test_a_drift_message_keeps_the_published_diff_when_no_worktree_is_closer(tmp_path):
    # Control: a tool worktree exists, but it is farther from the marketplace text than the
    # published twin, so the published diff stays the one shown and the worktree goes unnamed.
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-far", branch="twt")
    write(twt / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", "Far\naway\nfrom\nit."))
    _g(twt, "commit", "-qam", "unrelated")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", "-A")

    fails = RG.check_skill_mirrors(root, notices=[], mirrors=THING)

    assert len(fails) == 1 and "+" + IN_PROGRESS in fails[0].split("First lines")[-1]
    assert str(twt) not in fails[0]


# --- a failing suite reports EVERY failure, with its first error line ------------------------------
#
# Measured 2026-11-17: `repo-gate.py --ci` on a run with 69 failures in two directories printed the
# last 15 lines of pytest's output, 14 FAILED ids from one directory and no error text, so a second
# ten-minute run was needed to learn whether anything else had failed. These drive the real pytest.

def _failing_suite(tests, counts):
    """Write ``counts[dir]`` failing tests into each ``tests/<dir>``, each with its own message."""
    for directory, count in counts.items():
        body = "".join("def test_%s_%d():\n    assert False, 'boom-%s-%d'\n\n" % (directory, n, directory, n)
                       for n in range(count))
        write(tests / directory / ("test_%s.py" % directory), body + "def test_ok():\n    pass\n")


def test_a_failing_suite_names_every_failure_with_its_first_error_line(tmp_path):
    tests = tmp_path / "tests"
    _failing_suite(tests, {"alpha": 20, "beta": 5})

    problems = RG.check_pytest(tmp_path, [tests])
    joined = "\n".join(problems)

    assert "pytest failed:" in problems[0] and "25 failed" in problems[0]
    for directory, count in (("alpha", 20), ("beta", 5)):
        for n in range(count):
            node = "tests/%s/test_%s.py::test_%s_%d" % (directory, directory, directory, n)
            assert ("FAILED %s - " % node) in joined, node
            assert "boom-%s-%d" % (directory, n) in joined, "the first E line of %s" % node
    assert "tests/alpha 20" in joined and "tests/beta 5" in joined, "the per-directory tally"


def test_a_long_failure_list_is_capped_with_the_unshown_count_and_the_tally(tmp_path):
    tests = tmp_path / "tests"
    _failing_suite(tests, {"alpha": RG.PYTEST_FAILURES_SHOWN + 7, "beta": 3})

    problems = RG.check_pytest(tmp_path, [tests])
    joined = "\n".join(problems)

    assert sum(1 for line in problems if line.lstrip().startswith("FAILED ")) == RG.PYTEST_FAILURES_SHOWN
    assert "10 more failure" in joined
    assert "tests/alpha %d" % (RG.PYTEST_FAILURES_SHOWN + 7) in joined and "tests/beta 3" in joined



# --- review round: the closest-checkout diff and the junit failure report -------------------------

def test_a_drift_message_diffs_against_the_tool_main_checkouts_uncommitted_text(tmp_path):
    # A commit accepts the twin's uncommitted main-checkout text (`_matches_uncommitted_other_side`),
    # so that reading is a candidate too, not only the linked worktrees.
    public, root, tool = _published_pair(tmp_path)
    write(tool / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", _FORMATTED))   # uncommitted
    write(root / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", _UNFORMATTED))
    _g(root, "add", "-A")

    fails = RG.check_skill_mirrors(root, stage=RG.STAGE_INDEX, notices=[], mirrors=THING)

    assert len(fails) == 1
    first_lines = fails[0].split("First lines")[-1]
    assert "formatted by the twin's gate" in first_lines, fails[0]
    assert "-One paragraph of content." not in first_lines
    assert "uncommitted" in fails[0]


def test_a_push_never_diffs_against_the_tool_main_checkouts_uncommitted_text(tmp_path):
    # Control: a push reads the twin at what it committed, so uncommitted text is no candidate.
    public, root, tool = _published_pair(tmp_path)
    write(tool / TW_SKILL, TWIN_BODY.replace("One paragraph of content.", _FORMATTED))
    write(root / MP_SKILL, MIRROR_BODY.replace("One paragraph of content.", _UNFORMATTED))
    _g(root, "commit", "-qam", "the marketplace side")

    fails = RG.check_skill_mirrors(root, stage=RG.STAGE_HEAD, notices=[], mirrors=THING)

    assert len(fails) == 1 and "-One paragraph of content." in fails[0].split("First lines")[-1]


def test_a_drift_header_lists_the_files_of_the_reading_its_first_lines_come_from(tmp_path):
    # The worktree's SKILL.md matches the marketplace but it carries one extra file: it is the
    # closest reading, so the header must list ITS differing file, not the published SKILL.md.
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-extra", branch="twt")
    _drift(twt / TW_SKILL, TWIN_BODY)
    write(twt / "skills/python-thing/references/extra.md", "extra\n")
    _g(twt, "add", "-A")
    _g(twt, "commit", "-qm", "the edit plus an extra reference")
    _drift(root / MP_SKILL, MIRROR_BODY)
    _g(root, "add", "-A")

    fails = RG.check_skill_mirrors(root, notices=[], mirrors=THING)

    assert len(fails) == 1
    header = fails[0].split("Regenerate")[0]
    assert "references/extra.md" in header and "SKILL.md" not in header, fails[0]
    assert str(twt) in header


def _class_failure_ahead_of_many(tests):
    """A class-method failure collected FIRST, then enough failures that an output tail cannot hold it."""
    write(tests / "test_a_cls.py",
          "class TestThing:\n    def test_it(self):\n        raise ValueError('bad value')\n")
    _failing_suite(tests, {"zeta": 20})


def test_a_failing_class_method_beyond_any_output_tail_keeps_its_node_id(tmp_path):
    tests = tmp_path / "tests"
    _class_failure_ahead_of_many(tests)

    joined = "\n".join(RG.check_pytest(tmp_path, [tests]))

    assert "FAILED tests/test_a_cls.py::TestThing::test_it - ValueError: bad value" in joined, joined


def test_a_coloured_run_still_reports_its_summary(tmp_path, monkeypatch):
    # The harness exports FORCE_COLOR, which pytest honours on a pipe too.
    monkeypatch.setenv("FORCE_COLOR", "3")
    monkeypatch.delenv("NO_COLOR", raising=False)
    tests = tmp_path / "tests"
    _failing_suite(tests, {"alpha": 2})

    problems = RG.check_pytest(tmp_path, [tests])

    assert problems[0].startswith("pytest failed: 2 failed, 1 passed"), problems[0]
    assert "\x1b" not in "\n".join(problems)


def test_a_setup_error_is_labelled_error_and_counted_apart(tmp_path):
    tests = tmp_path / "tests"
    write(tests / "test_err.py",
          "import pytest\n\n@pytest.fixture\ndef broken():\n    raise RuntimeError('no fixture')\n\n"
          "def test_needs_it(broken):\n    pass\n")

    problems = RG.check_pytest(tmp_path, [tests])
    joined = "\n".join(problems)

    assert problems[0] == "pytest failed: 1 error" or problems[0].startswith("pytest failed: 1 error in"), problems[0]
    assert "ERROR tests/test_err.py::test_needs_it - RuntimeError: no fixture" in joined, joined
    assert "FAILED " not in joined


def _junit_cases(path, cases):
    write(path, '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite tests="%d">%s'
                "</testsuite></testsuites>" % (len(cases), "".join(cases)))


_JUNIT_PASS = '<testcase classname="tests.test_x" name="test_ok" file="tests/test_x.py" line="1"/>'
_JUNIT_FAIL = ('<testcase classname="tests.test_x" name="test_bad" file="tests/test_x.py" line="2">'
         '<failure message="AssertionError: nope">E   AssertionError: nope</failure></testcase>')
_JUNIT_ERROR = ('<testcase classname="tests.test_x" name="test_err" file="tests/test_x.py" line="3">'
          '<error message="failed on setup">E   RuntimeError: boom</error></testcase>')


def test_failure_report_counts_failures_and_errors_apart_without_a_summary(tmp_path):
    report = tmp_path / "junit.xml"
    _junit_cases(report, [_JUNIT_PASS, _JUNIT_FAIL, _JUNIT_ERROR])

    lines = RG.failure_report(report, "")

    assert lines[0] == "pytest failed: 1 failed, 1 error"
    assert "  FAILED tests/test_x.py::test_bad - AssertionError: nope" in lines
    assert "  ERROR tests/test_x.py::test_err - RuntimeError: boom" in lines


@pytest.mark.parametrize("shape", ["missing", "truncated", "no failures"])
def test_failure_report_gives_nothing_it_cannot_ground(tmp_path, shape):
    report = tmp_path / "junit.xml"
    if shape == "truncated":
        write(report, '<?xml version="1.0"?><testsuites><testsuite><testcase name="t"><fail')
    elif shape == "no failures":
        _junit_cases(report, [_JUNIT_PASS, _JUNIT_PASS])

    assert RG.failure_report(report, "1 failed in 0.1s") == []


@pytest.mark.parametrize("shape", ["missing", "truncated", "no failures"])
def test_a_failed_run_whose_report_cannot_ground_it_falls_back_to_the_output_tail(tmp_path, monkeypatch,
                                                                                 shape):
    said = "FAILED tests/test_x.py::test_bad - AssertionError: nope\n1 failed in 0.1s\n"

    def fake_run(cmd, **kw):
        report = Path(next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)[1])
        if shape == "truncated":
            write(report, "<testsuites><testsuite><testcase")
        elif shape == "no failures":
            _junit_cases(report, [_JUNIT_PASS])
        return _finished(1, said)(cmd, **kw)

    monkeypatch.setattr(RG.process_tree, "run_bounded", fake_run)
    tests = tmp_path / "tests"
    tests.mkdir()

    problems = RG.check_pytest(tmp_path, [tests])

    assert problems[0] == "pytest failed:" and not RG.is_could_not_run(problems)
    assert any("FAILED tests/test_x.py::test_bad" in line for line in problems)


def _peak_report_memory(tmp_path, cases):
    import tracemalloc

    report = tmp_path / ("junit-%d.xml" % cases)
    _junit_cases(report, [_JUNIT_PASS] * cases + [_JUNIT_FAIL])
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        lines = RG.failure_report(report, "")
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert lines and lines[0].startswith("pytest failed")
    return peak


def test_failure_report_memory_does_not_grow_with_the_report(tmp_path):
    # Growth ratio, not a byte limit: 8x the testcases must not cost anywhere near 8x the memory.
    small, large = _peak_report_memory(tmp_path, 5000), _peak_report_memory(tmp_path, 40000)
    assert large < 2 * small, (small, large)


# --- a commit chained after `git add` in the same command -------------------------------------
# The hook judges the whole command before any of it runs, so a `git add X && git commit` read on
# the index saw the state before the add: an unbumped plugins/ change passed the version check.

_PJ = "plugins/bitranox/.claude-plugin/plugin.json"
_X = "plugins/bitranox/hooks/x.py"


def _unbumped_edit_on_disk(root):
    git_repo_with_origin(root, {_PJ: '{"version": "1.0.0"}\n', _X: "x = 1\n"})
    (root / _X).write_text("x = 2\n", encoding="utf-8")


def test_a_chained_add_then_commit_is_judged_on_what_the_add_stages(tmp_path):
    _unbumped_edit_on_disk(tmp_path)
    stage = RG.mirror_stage(f"git add {_X} && git commit -F m", "Bash", str(tmp_path))
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path, stage=stage))
    assert RG.chained_commit_refusal(f"git add {_X} && git commit -F m", "Bash", str(tmp_path)) is None


def test_a_chained_add_carrying_the_bump_passes(tmp_path):
    _unbumped_edit_on_disk(tmp_path)
    (tmp_path / _PJ).write_text('{"version": "1.0.1"}\n', encoding="utf-8")
    stage = RG.mirror_stage(f"git add {_X} {_PJ} && git commit -F m", "Bash", str(tmp_path))
    assert RG.check_version_bumped(tmp_path, stage=stage) == []


def test_a_chained_add_after_an_absolute_cd_resolves_its_directory(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _unbumped_edit_on_disk(repo)
    session = tmp_path / "elsewhere"
    session.mkdir()
    cmd = f"cd {_sh(repo)} && git add {_X} && git commit -F m"
    stage = RG.mirror_stage(cmd, "Bash", str(session))
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(repo, stage=stage))


@pytest.mark.parametrize("cmd", [f"git add {_X} && git commit -F m", "git commit -a -F m"])
def test_a_racily_clean_edit_is_still_seen_in_the_throwaway_index(tmp_path, cmd):
    # git judges a file unchanged by its stat data, and trusts that only while the entry's mtime
    # is older than the index file's own mtime ("racy git"). A build that compares whole seconds
    # (macOS git) misses a same-size edit made in the second of the last commit unless the index
    # copy keeps the real index's mtime. checkStat=minimal plus trustctime=false emulates that
    # build on any host. The file and the index are backdated to one past instant, so the entry
    # is racy in the real index while a copy stamped "now" would call it clean.
    git_repo_with_origin(tmp_path, {_PJ: '{"version": "1.0.0"}\n', _X: "x = 1\n"})
    for key, value in (("core.checkStat", "minimal"), ("core.trustctime", "false")):
        subprocess.run(["git", "config", key, value], cwd=tmp_path, check=True)
    past = time.time_ns() - 10 * 10**9
    os.utime(tmp_path / _X, ns=(past, past))
    subprocess.run(["git", "update-index", "-q", "--refresh"], cwd=tmp_path, check=True)
    (tmp_path / _X).write_text("x = 2\n", encoding="utf-8")
    os.utime(tmp_path / _X, ns=(past, past))
    os.utime(tmp_path / ".git" / "index", ns=(past, past))
    stage = RG.mirror_stage(cmd, "Bash", str(tmp_path))
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path, stage=stage))


def test_a_plain_commit_after_a_non_git_statement_keeps_the_index_reading(tmp_path):
    _unbumped_edit_on_disk(tmp_path)
    assert RG.mirror_stage("make test && git commit -F m", "Bash", str(tmp_path)) == RG.STAGE_INDEX
    assert RG.chained_commit_refusal("make test && git commit -F m", "Bash", str(tmp_path)) is None


@pytest.mark.parametrize("cmd", [
    "git add -p && git commit -F m",
    "git add --interactive && git commit -F m",
    "git rm -q f.txt && git commit -F m",
    "git restore --staged f.txt && git commit -F m",
    "git stash && git commit -F m",
    "git add *.py && git commit -F m",
    "sed -i s/a/b/ f.txt && git commit -a -F m",
    "sed -i s/a/b/ f.txt && git commit -F m -- f.txt",
    "sed -i s/a/b/ f.txt && git add f.txt && git commit -F m",
])
def test_a_statement_the_gate_cannot_replay_before_a_commit_is_refused(tmp_path, cmd):
    _unbumped_edit_on_disk(tmp_path)
    message = RG.chained_commit_refusal(cmd, "Bash", str(tmp_path))
    assert message is not None and "in its own call first" in message


@pytest.mark.parametrize("cmd", [
    "git add -A && git commit -F m",
    "git status && git commit -a -F m",
    "git add f.txt && make test && git commit -F m",
    "git commit -F m && git push",
    "git commit -a -F m",
])
def test_a_replayable_or_harmless_prelude_is_not_refused(tmp_path, cmd):
    _unbumped_edit_on_disk(tmp_path)
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is None


@pytest.mark.parametrize("cmd", [
    "git -C /x push -q origin HEAD:master && git -C /x merge -q --ff-only origin/master",
    "git push && git stash && git rm -q f.txt",
    "git push origin master; git add -p",
])
def test_a_command_without_a_commit_gets_no_prelude_refusal(tmp_path, cmd):
    # An index-changing verb is a prelude only to a commit that follows it: a push followed by a
    # fast-forward merge was refused as running "before its `git commit`".
    _unbumped_edit_on_disk(tmp_path)
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is None


def test_a_heredoc_before_the_commit_still_leaves_its_prelude_judged(tmp_path):
    # The commit count must read the command, not its heredoc-stripped text: stripping twice reads
    # the bare `<<'EOF'` opener as an unterminated heredoc and drops the commit after it.
    _unbumped_edit_on_disk(tmp_path)
    cmd = "cat > m <<'EOF'\nsubject\nEOF\ngit stash && git commit -F m"
    message = RG.chained_commit_refusal(cmd, "Bash", str(tmp_path))
    assert message is not None and "in its own call first" in message


def test_the_hook_refuses_an_unreplayable_prelude_and_names_the_route(tmp_path, monkeypatch, capsys):
    target = _init_git(make_repo(tmp_path / "bitranox-skills"))
    _hook_event(monkeypatch, target, "git rm -q x.txt && git commit -m x")
    assert RG.main(parts=_parts()) == 2
    err = capsys.readouterr().err
    assert "git rm -q x.txt" in err and "in its own call first" in err


def test_a_paths_commit_after_a_plain_add_keeps_its_paths_reading(tmp_path):
    # `git add` writes no working-tree file, and a `<paths>` commit starts from HEAD, so the add
    # changes nothing this commit ships; it is carried, not refused.
    stage = RG.mirror_stage("git add f && git commit -m x -- a", "Bash", str(tmp_path))
    assert isinstance(stage, RG.CommitSelection)
    assert (stage.mode, stage.pathspecs) == ("only", ("a",))
    assert stage.staged_first == (RG.AddStep(str(tmp_path), ("f",)),)


def _outside(tmp_path):
    """A directory beside the test repository, never inside it, spelled as this OS's shell reads it.

    Not `/tmp`: under Git Bash on Windows that is a mount whose landing the gate cannot know, so it
    is refused there (`test_a_message_file_on_a_git_bash_mount_is_refused_on_windows`)."""
    scratch = tmp_path.parent / (tmp_path.name + "-scratch")
    scratch.mkdir(exist_ok=True)
    return scratch.as_posix()


@pytest.mark.parametrize("template", [
    "printf 'msg\\n' > {out}/msg.txt && git commit -a -F {out}/msg.txt",
    "git diff -U0 | grep -c x && git commit -a -F m",
    "grep -c x f.txt && git add f.txt && git commit -F m",
    "echo checked > /dev/null && git commit -F m -- f.txt",
])
def test_a_read_only_statement_before_a_commit_is_not_refused(tmp_path, template):
    # Measured over a week of real commits: most refusals of the first cut came from statements
    # that only read (grep, git diff | grep) or write a message file outside the repository.
    _unbumped_edit_on_disk(tmp_path)
    cmd = template.format(out=_outside(tmp_path))
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is None


@pytest.mark.skipif(os.name != "nt", reason="the Git Bash mount reading applies on Windows only")
def test_a_message_file_on_a_git_bash_mount_is_refused_on_windows(tmp_path):
    # `/tmp` is a Git Bash mount there: only its mount table says where it lands, possibly inside
    # the repository, so the gate refuses rather than guess.
    _unbumped_edit_on_disk(tmp_path)
    cmd = "printf 'msg\\n' > /tmp/repo-gate-msg.txt && git commit -a -F /tmp/repo-gate-msg.txt"
    message = RG.chained_commit_refusal(cmd, "Bash", str(tmp_path))
    assert message is not None and "in its own call first" in message


@pytest.mark.parametrize("template", [
    "printf x > f.txt && git commit -a -F m",
    "printf x > {repo}/f.txt && git commit -a -F m",
    "printf x >> f.txt && git add f.txt && git commit -F m",
    "cat $F && git commit -a -F m",
    "tee f.txt < /dev/null && git commit -a -F m",
])
def test_a_statement_that_may_write_into_the_repo_is_still_refused(tmp_path, template):
    _unbumped_edit_on_disk(tmp_path)
    cmd = template.format(repo=_sh(tmp_path))
    message = RG.chained_commit_refusal(cmd, "Bash", str(tmp_path))
    assert message is not None and "in its own call first" in message


def test_a_literal_variable_in_a_chained_add_is_resolved(tmp_path):
    _unbumped_edit_on_disk(tmp_path)
    cmd = "H=plugins/bitranox/hooks && git add $H/x.py && git commit -F m"
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is None
    stage = RG.mirror_stage(cmd, "Bash", str(tmp_path))
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path, stage=stage))


@pytest.mark.parametrize("template", [
    "S={out} && printf 'msg\\n' > $S/m.txt && git commit -a -F $S/m.txt",
    'S={out}; mkdir -p "$S" && git commit -a -F m',
    "LC_ALL=C grep -c x f.txt && git commit -a -F m",
])
def test_a_resolved_read_only_statement_is_not_refused(tmp_path, template):
    _unbumped_edit_on_disk(tmp_path)
    cmd = template.format(out=_outside(tmp_path))
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is None


@pytest.mark.parametrize("cmd", [
    "H=plugins; read H; git add $H/x.py && git commit -F m",     # a name the command reassigns
    "S=. && printf x > $S/f.txt && git commit -a -F m",          # resolves into the repository
    "GIT_DIR=x grep -c y f.txt && git commit -a -F m",
])
def test_an_unsafe_variable_or_prefix_still_refuses(tmp_path, cmd):
    _unbumped_edit_on_disk(tmp_path)
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is not None


def test_a_literal_built_from_an_earlier_literal_is_resolved(tmp_path):
    _unbumped_edit_on_disk(tmp_path)
    cmd = "P=plugins/bitranox; H=$P/hooks && git add $H/x.py && git commit -F m"
    assert RG.chained_commit_refusal(cmd, "Bash", str(tmp_path)) is None
    stage = RG.mirror_stage(cmd, "Bash", str(tmp_path))
    assert any("still 1.0.0" in f for f in RG.check_version_bumped(tmp_path, stage=stage))


# --------------------------------------------------------------------------
# Verdict reuse: a green --pre-push run on a clean tree is not repeated for the same state
# --------------------------------------------------------------------------

#: The fixed start of every verdict test's clock; each test moves it forward on its own.
T0 = 1_800_000_000.0


class _Counting:
    """A `pytest_check` stand-in that counts its calls and returns ``failures``."""

    def __init__(self, failures=()):
        self.calls = 0
        self.failures = list(failures)

    def __call__(self, root, paths, **kw):
        self.calls += 1
        return list(self.failures)


def _committed_marketplace(root, monkeypatch):
    """A clean marketplace repo with one commit, as the session's working directory."""
    make_repo(root, good_skill=True)
    _in_repo(monkeypatch, root)
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "base")
    return root


def _verdict_parts(suite, *, env=(("env", "A"),), now=T0):
    return _parts(pytest_check=suite, environment=lambda root: [list(p) for p in env],
                  clock=lambda: now)


def _push(monkeypatch, parts, *flags):
    _cli(monkeypatch, "--pre-push", *flags)
    return RG.main(parts=parts)


def _verdict_file(root):
    return root / ".git" / RG.VERDICT_FILE


def test_a_green_pre_push_on_a_clean_tree_is_reused_for_the_same_state(tmp_path, monkeypatch, capsys):
    root = _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    assert _push(monkeypatch, _verdict_parts(suite)) == 0
    assert _verdict_file(root).is_file()
    assert _push(monkeypatch, _verdict_parts(suite, now=T0 + 60)) == 0
    assert suite.calls == 1
    out = capsys.readouterr().out
    assert "reusing the green verdict" in out and RG.VERDICT_NO_REUSE_ENV in out


def test_a_new_commit_runs_the_gate_again(tmp_path, monkeypatch):
    root = _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite))
    write(root / "plugins/bitranox/hooks/somehook.py", "x = 2\n")
    _g(root, "commit", "-qam", "next")
    _push(monkeypatch, _verdict_parts(suite))
    assert suite.calls == 2


def test_a_moved_origin_master_runs_the_gate_again(tmp_path, monkeypatch):
    # The version-bump and merge-base checks read origin/master, so the same HEAD against another
    # origin/master is another question.
    root = _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite))
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    _push(monkeypatch, _verdict_parts(suite))
    assert suite.calls == 2


def test_a_changed_environment_runs_the_gate_again(tmp_path, monkeypatch):
    _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite, env=[("dists", "pytest==9.0")]))
    _push(monkeypatch, _verdict_parts(suite, env=[("dists", "pytest==9.1")]))
    assert suite.calls == 2


@pytest.mark.parametrize("dirt", ["modified", "untracked"])
def test_a_dirty_tree_neither_records_nor_reuses_a_verdict(tmp_path, monkeypatch, dirt):
    root = _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite))
    assert _verdict_file(root).is_file()
    if dirt == "modified":
        write(root / "plugins/bitranox/hooks/somehook.py", "x = 3\n")
    else:
        write(root / "plugins/bitranox/hooks/tests/test_new.py", "def test_x():\n    assert False\n")
    _push(monkeypatch, _verdict_parts(suite))
    assert suite.calls == 2
    assert not _verdict_file(root).exists()


def test_a_red_run_records_nothing_and_drops_the_old_verdict(tmp_path, monkeypatch):
    root = _committed_marketplace(tmp_path, monkeypatch)
    _push(monkeypatch, _verdict_parts(_Counting()))
    assert _verdict_file(root).is_file()
    assert _push(monkeypatch, _verdict_parts(_Counting(["boom"]), env=[("env", "B")])) == 1
    assert not _verdict_file(root).exists()


def test_a_verdict_past_its_age_limit_runs_the_gate_again(tmp_path, monkeypatch):
    _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite))
    _push(monkeypatch, _verdict_parts(suite, now=T0 + RG.VERDICT_MAX_AGE - 1))
    assert suite.calls == 1
    _push(monkeypatch, _verdict_parts(suite, now=T0 + RG.VERDICT_MAX_AGE + 1))
    assert suite.calls == 2


def test_a_verdict_dated_in_the_future_runs_the_gate_again(tmp_path, monkeypatch):
    # A clock set back after the verdict was written must not stretch its life.
    _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite, now=T0 + 600))
    _push(monkeypatch, _verdict_parts(suite, now=T0))
    assert suite.calls == 2


def test_ci_neither_records_nor_reuses_a_verdict(tmp_path, monkeypatch):
    # --ci runs a smaller check set (no version-bump, skill review, mirrors), so its green is not
    # a pre-push green, and a pre-push green is not asked of CI.
    root = _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _cli(monkeypatch, "--ci")
    RG.main(parts=_verdict_parts(suite))
    assert not _verdict_file(root).exists()
    _push(monkeypatch, _verdict_parts(suite))
    _cli(monkeypatch, "--ci")
    RG.main(parts=_verdict_parts(suite))
    assert suite.calls == 3


def test_a_run_without_pytest_records_no_verdict(tmp_path, monkeypatch):
    root = _committed_marketplace(tmp_path, monkeypatch)
    assert _push(monkeypatch, _verdict_parts(_Counting()), "--no-pytest") == 0
    assert not _verdict_file(root).exists()


def test_the_kill_switch_runs_the_gate_again(tmp_path, monkeypatch):
    _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _push(monkeypatch, _verdict_parts(suite))
    monkeypatch.setenv(RG.VERDICT_NO_REUSE_ENV, "1")
    _push(monkeypatch, _verdict_parts(suite))
    assert suite.calls == 2


@pytest.mark.parametrize("content", ["{not json", "[]", '{"mode": "pre-push"}',
                                     '{"mode": "pre-push", "digest": 5, "written": "x"}'])
def test_a_corrupt_verdict_file_runs_the_gate_again(tmp_path, monkeypatch, content):
    root = _committed_marketplace(tmp_path, monkeypatch)
    suite = _Counting()
    _verdict_file(root).write_text(content, encoding="utf-8")
    assert _push(monkeypatch, _verdict_parts(suite)) == 0
    assert suite.calls == 1


def test_a_head_moved_during_the_run_records_no_verdict(tmp_path, monkeypatch):
    # The verdict describes the state the run started on; a commit made while the suite ran is
    # not what was tested.
    root = _committed_marketplace(tmp_path, monkeypatch)

    def commit_meanwhile(root_, paths, **kw):
        write(root / "plugins/bitranox/hooks/somehook.py", "x = 4\n")
        _g(root, "commit", "-qam", "meanwhile")
        return []

    assert _push(monkeypatch, _verdict_parts(commit_meanwhile)) == 0
    assert not _verdict_file(root).exists()


def _no_verdict_line(capsys):
    """The one line a run prints when it records no verdict."""
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "no verdict recorded" in ln]
    assert len(lines) == 1, lines
    return lines[0]


def _push_while(monkeypatch, change, **parts):
    """A green pre-push run during which ``change()`` happens."""
    def suite(root, paths, **kw):
        change()
        return []

    assert _push(monkeypatch, _verdict_parts(suite, **parts)) == 0


def test_the_no_verdict_line_names_the_commit_and_nothing_else(tmp_path, monkeypatch, capsys):
    root = _committed_marketplace(tmp_path, monkeypatch)
    _push_while(monkeypatch, lambda: _g(root, "commit", "-q", "--allow-empty", "-m", "meanwhile"))
    line = _no_verdict_line(capsys)
    assert "(changed while the gate ran: HEAD)" in line
    assert not _verdict_file(root).exists()


def test_the_no_verdict_line_names_the_tree_when_only_the_tree_changed(tmp_path, monkeypatch, capsys):
    root = _committed_marketplace(tmp_path, monkeypatch)
    _push_while(monkeypatch, lambda: write(root / "stray.txt", "x\n"))
    assert "(changed while the gate ran: the working tree)" in _no_verdict_line(capsys)
    assert not _verdict_file(root).exists()


def test_the_no_verdict_line_names_each_changed_part_of_the_environment(tmp_path, monkeypatch, capsys):
    # A label that appears or vanishes changed too; one that stayed the same is not named. The
    # values stay out: they can hold a private name (the denylist) or thousands of characters.
    root = _committed_marketplace(tmp_path, monkeypatch)
    env = {"python": "3", "dists": "old-value", "twin gone": "x"}
    suite = _Counting()
    parts = _parts(pytest_check=suite, clock=lambda: T0,
                   environment=lambda root: [[k, v] for k, v in env.items()])

    def meanwhile(root_, paths, **kw):
        env.update({"dists": "new-value", "twin new": "y"})
        del env["twin gone"]
        return []

    parts.pytest_check = meanwhile
    assert _push(monkeypatch, parts) == 0
    line = _no_verdict_line(capsys)
    assert "(changed while the gate ran: dists, twin gone, twin new)" in line
    assert "value" not in line
    assert not _verdict_file(root).exists()


def test_the_no_verdict_line_names_the_commit_and_the_tree_together(tmp_path, monkeypatch, capsys):
    root = _committed_marketplace(tmp_path, monkeypatch)

    def both():
        _g(root, "commit", "-q", "--allow-empty", "-m", "meanwhile")
        write(root / "stray.txt", "x\n")

    _push_while(monkeypatch, both)
    assert "(changed while the gate ran: the working tree, HEAD)" in _no_verdict_line(capsys)


def test_a_head_that_names_no_commit_any_more_records_no_verdict(tmp_path, monkeypatch, capsys):
    root = _committed_marketplace(tmp_path, monkeypatch)
    _push_while(monkeypatch, lambda: _g(root, "symbolic-ref", "HEAD", "refs/heads/unborn"))
    assert "HEAD" in _no_verdict_line(capsys)
    assert not _verdict_file(root).exists()


def test_a_verdict_is_kept_per_worktree(tmp_path, monkeypatch):
    # A linked worktree has its own git dir, so a verdict there never answers for the main checkout.
    root = _committed_marketplace(tmp_path / "main", monkeypatch)
    linked = tmp_path / "linked"
    _g(root, "worktree", "add", "-q", str(linked), "HEAD")
    monkeypatch.chdir(linked)
    _push(monkeypatch, _verdict_parts(_Counting()))
    assert not _verdict_file(root).exists()
    assert (root / ".git" / "worktrees" / "linked" / RG.VERDICT_FILE).is_file()


def test_the_real_environment_sees_the_interpreter_the_suite_runs_in(tmp_path):
    env = dict(RG.verdict_environment(tmp_path, mirrors={}, which=lambda name: None))
    assert env["python"] == sys.version
    assert "pytest==" in env["dists"]
    assert env["claude"] == "absent"


def test_the_real_environment_sees_the_security_denylist(tmp_path):
    # The secret scan reads it, so a changed denylist is a changed question. It is read like the
    # scan reads it: the repo-local file wins over the one in ~/.config.
    def denylist():
        return dict(RG.verdict_environment(tmp_path, mirrors={}, which=lambda name: None))["denylist"]

    write(tmp_path / ".security-denylist.local", "alpha\n")
    first = denylist()
    write(tmp_path / ".security-denylist.local", "beta\n")
    assert denylist() != first


def test_the_real_environment_sees_a_new_commit_in_a_mirror_twin(tmp_path):
    # The mirror check reads each twin at its published ref plus what it committed since, so a
    # twin commit changes the answer; its uncommitted text does not (`published_files`).
    market = tmp_path / "public" / "KI" / "market"
    twin = tmp_path / "public" / "libs" / "thing"
    write(twin / "skills/python-thing/SKILL.md", "one\n")
    _init_git(twin)
    _g(twin, "add", "-A")
    _g(twin, "commit", "-qm", "base")
    market.mkdir(parents=True)

    def twins():
        return dict(RG.verdict_environment(market, mirrors=THING, which=lambda name: None))

    first = twins()
    write(twin / "skills/python-thing/SKILL.md", "two\n")
    assert twins() == first                       # uncommitted: not what a push compares
    _g(twin, "commit", "-qam", "next")
    assert twins() != first


# --- the --mirrors AUDIT reads the tool repo's linked worktrees too ------------------------------
#
# Measured 2026-11-27: one change made in fresh worktrees on both sides read DRIFT for every pair,
# because the audit read only the tool repo's main checkout; each pair had to be diffed by hand.


def test_audit_mirrors_finds_the_twin_edit_in_a_tool_worktree(tmp_path, capsys):
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-audit", branch="audit")
    _drift(twt / TW_SKILL, TWIN_BODY)                       # uncommitted in the tool worktree
    _drift(root / MP_SKILL, MIRROR_BODY)

    assert RG.audit_mirrors(root, mirrors=THING) == 0
    out = capsys.readouterr().out
    assert "in sync coding-python-thing" in out and str(twt) in out


def test_audit_mirrors_names_the_closest_tool_checkout_when_none_matches(tmp_path, capsys):
    # Control: the worktree holds a near but different edit, so the pair is still drift, and the
    # audit names the checkout its first lines were diffed against.
    public, root, tool = _published_pair(tmp_path)
    twt = _tool_worktree(tool, public / "libs" / "thing-wt-audit", branch="audit")
    _drift(twt / TW_SKILL, TWIN_BODY)
    _drift(root / MP_SKILL, MIRROR_BODY.replace("Use when doing the thing.", "Use for the thing."))

    assert RG.audit_mirrors(root, mirrors=THING) == 1
    out = capsys.readouterr().out
    assert "DRIFT   coding-python-thing" in out and "closest checkout: %s" % twt in out


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_prints_the_modes_before_reading_stdin(flag):
    # Measured: `--help` fell through to hook mode, which waited on stdin past a 120 s timeout.
    # stdin stays open and unwritten here, so a gate that read it would never print the modes.
    gate = Path(RG.__file__)
    proc = subprocess.Popen([sys.executable, str(gate), flag], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8")
    try:
        rc = proc.wait(timeout=10)                # the usage text fits the pipe buffer
    except subprocess.TimeoutExpired:
        rc = None
    finally:
        if proc.poll() is None:
            proc.kill()
        out, _err = proc.communicate()
    assert rc == 0, "the gate waited on stdin instead of printing its modes"
    for mode in ("--ci", "--pre-push", "--mirrors", "--mirror-of", "--pytest-only"):
        assert mode in out


# ---- hook mode: the deadline, and which tests a commit or a push runs ----------------------------


class _Suite:
    """A `pytest_check` stand-in that records the paths and the timeout it was given."""

    def __init__(self):
        self.calls = []

    def __call__(self, root, paths, **kw):
        self.calls.append(({Path(p).name for p in paths}, kw.get("timeout")))
        return []


def _two_module_repo(root, monkeypatch):
    """A clean, pushed marketplace whose hook tests are two files, each about one module."""
    _committed_marketplace(root, monkeypatch)
    hooks = root / "plugins/bitranox/hooks"
    for name in ("alpha", "beta"):
        write(hooks / (name + ".py"), "x = 1\n")
        write(hooks / "tests" / ("test_%s.py" % name), "import %s\n\n\ndef test_it():\n    pass\n" % name)
    _g(root, "add", "-A")
    _g(root, "commit", "-qm", "suite")
    _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
    return root


def _pre_push_hook(root):
    """Install a pre-push hook file git would run."""
    _g(root, "config", "core.hooksPath", str(root / ".git/own-hooks"))
    hook = root / ".git/own-hooks/pre-push"
    write(hook, "#!/bin/sh\n")
    hook.chmod(0o755)


def _hook(monkeypatch, root, command, parts):
    event = {"tool_name": "Bash", "cwd": str(root), "tool_input": {"command": command}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    monkeypatch.setattr(sys, "argv", ["repo-gate.py"])
    return RG.main(parts=parts)


def test_a_commit_runs_only_the_tests_its_change_reaches(tmp_path, monkeypatch, capsys):
    root = _two_module_repo(tmp_path, monkeypatch)
    write(root / "plugins/bitranox/hooks/alpha.py", "x = 2\n")
    _g(root, "add", "-A")
    write(root / "plugins/bitranox/hooks/beta.py", "x = 2\n")  # not in the commit
    suite = _Suite()
    _hook(monkeypatch, root, "git commit -F msg.txt", _verdict_parts(suite))
    (names, timeout), = suite.calls
    assert "test_alpha.py" in names and "test_beta.py" not in names and "tests" not in names
    assert 0 < timeout <= RG.HOOK_DEADLINE_SECONDS
    said = capsys.readouterr()
    assert "changed file(s) select" in said.err
    assert "select" not in said.out  # stdout holds the hook's JSON answer and nothing else


def test_a_crash_in_the_selection_runs_every_hook_test(tmp_path, monkeypatch):
    """A crash that reached `entry` would pass the commit."""
    root = _two_module_repo(tmp_path, monkeypatch)
    write(root / "plugins/bitranox/hooks/alpha.py", "x = 2\n")
    _g(root, "add", "-A")
    monkeypatch.setattr(RG.commit_suite, "select", _boom)
    suite = _Suite()
    _hook(monkeypatch, root, "git commit -F msg.txt", _verdict_parts(suite))
    assert {"test_alpha.py", "test_beta.py"} <= suite.calls[0][0]


@pytest.mark.parametrize("command", ["git push", "git commit -F msg.txt && git push"])
def test_a_push_in_hook_mode_runs_every_hook_test(tmp_path, monkeypatch, command):
    root = _two_module_repo(tmp_path, monkeypatch)
    write(root / "plugins/bitranox/hooks/alpha.py", "x = 2\n")
    _g(root, "add", "-A")
    suite = _Suite()
    _hook(monkeypatch, root, command, _verdict_parts(suite))
    (names, timeout), = suite.calls
    assert {"test_alpha.py", "test_beta.py"} <= names
    assert 0 < timeout <= RG.HOOK_DEADLINE_SECONDS


def test_a_push_in_hook_mode_accepts_the_green_pre_push_verdict(tmp_path, monkeypatch):
    """Written by another interpreter: the environment part of the key differs."""
    root = _two_module_repo(tmp_path, monkeypatch)
    _pre_push_hook(root)
    suite = _Suite()
    assert _push(monkeypatch, _verdict_parts(suite, env=(("python", "of uv"),))) == 0
    assert _verdict_file(root).is_file()
    assert _hook(monkeypatch, root, "git push", _verdict_parts(suite, now=T0 + 60)) == 0
    assert [names for names, _ in suite.calls] == [{root.name}]


@pytest.mark.parametrize("change", ["commit", "origin", "dirty", "old", "switch"])
def test_a_verdict_of_another_commit_does_not_spare_a_push_the_suite(tmp_path, monkeypatch, change):
    root = _two_module_repo(tmp_path, monkeypatch)
    _pre_push_hook(root)
    suite = _Suite()
    _push(monkeypatch, _verdict_parts(suite))
    assert _verdict_file(root).is_file()
    if change in ("commit", "origin"):
        _g(root, "commit", "-q", "--allow-empty", "-m", "next")
    if change == "origin":
        _g(root, "update-ref", "refs/remotes/origin/master", "HEAD")
        _g(root, "reset", "-q", "--hard", "HEAD~1")
    if change == "dirty":
        write(root / "stray.txt", "x\n")
    if change == "switch":
        monkeypatch.setenv(RG.VERDICT_NO_REUSE_ENV, "1")
    now = T0 + (RG.VERDICT_MAX_AGE + 1 if change == "old" else 60)
    _hook(monkeypatch, root, "git push", _verdict_parts(suite, now=now))
    assert len(suite.calls) == 2 and {"test_alpha.py", "test_beta.py"} <= suite.calls[-1][0]


def test_a_suite_past_the_deadline_is_ended_and_refuses_the_commit(tmp_path, monkeypatch, capsys):
    """The real pytest run, on a test that sleeps far past the deadline."""
    root = _two_module_repo(tmp_path, monkeypatch)
    write(root / "plugins/bitranox/hooks/tests/test_alpha.py",
          "import time\n\n\ndef test_slow():\n    time.sleep(120)\n")
    _g(root, "add", "-A")
    monkeypatch.setattr(RG, "HOOK_DEADLINE_SECONDS", 0.0)
    started = time.monotonic()
    code = _hook(monkeypatch, root, "git commit -F msg.txt",
                 _verdict_parts(RG.check_pytest))
    assert time.monotonic() - started < 60
    said = capsys.readouterr()
    assert "did not finish within" in said.err + said.out
    assert "bash githooks/pre-push < /dev/null" in said.err + said.out
    assert code != 0


def test_the_gate_refuses_before_the_server_gives_up_on_it():
    import hook_server
    assert RG.HOOK_DEADLINE_SECONDS + 30 <= hook_server.CHILD_TIMEOUT_SECONDS
    assert hook_server.CHILD_TIMEOUT_SECONDS + 2 * hook_server.LOCK_WAIT_SECONDS < 600


@pytest.mark.parametrize("command, installed", [
    ("git push", False), ("git push --no-verify", True), ("git -c core.hooksPath=/none push", True)])
def test_a_push_without_the_git_hook_runs_every_hook_test(tmp_path, monkeypatch, command, installed):
    """The green verdict spares only a push git's own hook judges again."""
    root = _two_module_repo(tmp_path, monkeypatch)
    _g(root, "config", "core.hooksPath", str(root / ".git/no-hooks"))
    if installed:
        _pre_push_hook(root)
    suite = _Suite()
    assert _push(monkeypatch, _verdict_parts(suite)) == 0
    _hook(monkeypatch, root, command, _verdict_parts(suite, now=T0 + 60))
    assert len(suite.calls) == 2


def _hook_suite(paths, seconds=60.0):
    return RG.HookSuite(paths=tuple(paths), ends_at=time.monotonic() + seconds)


def test_a_large_suite_is_split_over_several_processes(tmp_path, monkeypatch):
    monkeypatch.setattr(RG.os, "cpu_count", lambda: 16)
    for n in range(3 * RG._SHARD_FILES):
        write(tmp_path / "tests" / ("test_%02d.py" % n), "x" * n)
    barrier = threading.Barrier(RG.HOOK_SHARDS, timeout=20)
    seen = []

    def check(root, paths, **kw):
        barrier.wait()  # passes only when the shards run at the same time
        seen.extend(p.name for p in paths)
        return ["same line", "from %s" % paths[0].name]

    failures = RG.run_shards(tmp_path, _hook_suite([tmp_path / "tests", tmp_path / "gone"]), check, None)
    assert sorted(seen) == ["test_%02d.py" % n for n in range(3 * RG._SHARD_FILES)]
    assert failures.count("same line") == 1 and len(failures) == 1 + RG.HOOK_SHARDS


def test_a_could_not_run_line_of_one_shard_stays_one(tmp_path):
    write(tmp_path / "test_a.py", "")
    failures = RG.run_shards(tmp_path, _hook_suite([tmp_path / "test_a.py"]),
                             lambda *a, **k: RG.could_not_run(["stopped"]), None)
    assert RG.is_could_not_run(failures)


def test_an_output_file_still_held_open_does_not_raise(tmp_path, monkeypatch):
    """Windows refuses to delete a file another process has open; an exception here passes the commit."""
    write(tmp_path / "test_a.py", "")

    def refuse(path, *args, **kwargs):
        raise PermissionError(13, "in use", str(path))

    def run(cmd, *, output, **kw):
        output.write_text("", encoding="utf-8")
        monkeypatch.setattr(os, "unlink", refuse)
        return None

    monkeypatch.setattr(RG.process_tree, "run_bounded", run)
    failures = RG.check_pytest(tmp_path, [tmp_path / "test_a.py"], timeout=1.0)
    monkeypatch.undo()
    assert "did not finish" in failures[0]


def test_no_tests_directory_of_this_checkout_has_tests_below_it():
    """`_shards` lists a tests directory without its subdirectories, so tests there would never run."""
    plugin = Path(RG.__file__).resolve().parent.parent
    directories = [plugin / "hooks/tests", *plugin.glob("skills/*/tests"), *plugin.glob("skills/*/scripts/tests")]
    assert len(directories) > 20
    assert [str(p) for d in directories for p in d.glob("*/test_*.py")] == []
