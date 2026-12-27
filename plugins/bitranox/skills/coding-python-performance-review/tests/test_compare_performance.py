"""compare_performance end to end: a real git repository, a real pytest suite, the real script.

Each fixture repo has a branch ``main`` with two commits. ``version.txt`` holds the commit's
name, and every test in the fixture suite appends "<kind>:<version>" to a log OUTSIDE the
repo (PERF_LOG), so a test can see which code each run executed, and in which order, without
leaving untracked files behind in the repository under test.
"""
import json
import os
import signal
import subprocess
import sys
import time

import pytest

import compare_performance as cp
import profile_with_cache_template as pwct

SCRIPT = "compare_performance.py"

LOGGING_TEST = (
    "import os, pathlib\n\n\n"
    "def test_{kind}():\n"
    "    version = pathlib.Path('version.txt').read_text().strip()\n"
    "    with open(os.environ['PERF_LOG'], 'a') as log:\n"
    "        log.write('{kind}:' + version + '\\n')\n"
)

# Sleeps only where version.txt names SLOW_VERSION, so one arm is clearly slower. The gap is far
# above pytest's start-up noise, which reached 0.3 s per run on a CPU-starved host.
SLOW_ARM_TEST = (
    "import os, pathlib, time\n\n\n"
    "def test_slow_arm():\n"
    "    if pathlib.Path('version.txt').read_text().strip() == os.environ['SLOW_VERSION']:\n"
    "        time.sleep(0.8)\n"
)


@pytest.fixture
def git_env(tmp_path, clean_env):
    home = tmp_path / "home"
    home.mkdir()
    return clean_env(HOME=str(home), PERF_LOG=str(tmp_path / "seen.log"),
                     GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                     GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                     GIT_CONFIG_NOSYSTEM="1")


def _git_in(root, env):
    def git(*args, check=True):
        r = subprocess.run(["git", *args], cwd=str(root), env=env, capture_output=True,
                           text=True, check=False)
        if check and r.returncode != 0:
            raise AssertionError(f"git {args}: {r.stderr}")
        return r
    return git


@pytest.fixture
def make_repo(tmp_path, git_env):
    """Build a two-commit repo on branch main (plus *extra* files in both commits).

    Returns (path, env, git)."""
    def build(extra=None, name="repo", versions=("c1", "c2")):
        root = tmp_path / name
        (root / "tests").mkdir(parents=True)
        git = _git_in(root, git_env)
        git("init", "-q", "-b", "main")
        files = {"tests/test_tracked.py": LOGGING_TEST.format(kind="tracked"), "mod.py": "x = 1\n"}
        files.update(extra or {})
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for version in versions:
            (root / "version.txt").write_text(version + "\n", encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", version)
        return root, git_env, git
    return build


@pytest.fixture
def repo(make_repo):
    return make_repo()


def _seen(root):
    log = root.parent / "seen.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def _state(git):
    """Everything a run must leave as it found it: branch, index, tree, stash, worktrees."""
    return (git("symbolic-ref", "HEAD").stdout,
            git("status", "--porcelain=v1", "--untracked-files=all").stdout,
            git("diff", "HEAD", "--binary").stdout,
            git("diff", "--cached", "--binary").stdout,
            git("stash", "list", "--format=%H %gs").stdout,
            git("worktree", "list", "--porcelain").stdout)


def _worktrees(git):
    return [line for line in git("worktree", "list", "--porcelain").stdout.splitlines()
            if line.startswith("worktree ")]


# --- the verdict rule -------------------------------------------------------------------------

@pytest.mark.parametrize("after,before,expected", [
    ([0.1] * 5, [0.5] * 5, "faster"),
    ([0.5] * 5, [0.1] * 5, "slower"),
    ([0.1, 0.5, 0.1, 0.5, 0.1], [0.5, 0.1, 0.5, 0.1, 0.5], "noise"),
    # one AFTER run held up by a busy host: from five runs it is left out
    ([0.10, 0.11, 0.10, 0.12, 0.90], [0.50, 0.52, 0.51, 0.50, 0.53], "faster"),
    # two held up: one is left out, the other still overlaps
    ([0.10, 0.11, 0.10, 0.90, 0.90], [0.50, 0.52, 0.51, 0.50, 0.53], "noise"),
    # three runs: nothing is left out, one overlap is enough for noise
    ([0.10, 0.11, 0.90], [0.50, 0.52, 0.51], "noise"),
    ([0.10, 0.11, 0.12], [0.50, 0.52, 0.51], "faster"),
    # a stall on the SLOW arm does not make AFTER look slower
    ([0.50, 0.52, 0.51, 0.50, 0.90], [0.10, 0.11, 0.10, 0.12, 0.13], "slower"),
])
def test_verdict(after, before, expected):
    assert cp.verdict(before, after) == expected


def test_the_separation_rule_matches_the_cache_template():
    """The template is copied into user projects, so the script carries its own copy of the
    rule; this keeps the two from drifting apart."""
    cases = [([0.027, 0.027, 0.028, 0.027, 0.40], [0.32] * 5),
             ([0.027, 0.027, 0.40, 0.027, 0.40], [0.32] * 5),
             ([0.1, 0.2, 0.3], [0.25, 0.4, 0.5]),
             ([0.1, 0.2, 0.3, 0.6], [0.5, 0.7, 0.8, 0.9]),
             ([0.1] * 7, [0.1] * 7)]
    for fast, slow in cases:
        assert cp.separated(fast, slow) == pwct.assess(slow, fast)[1], (fast, slow)


def test_rounds_alternate_and_rotate_which_arm_goes_first():
    assert cp.run_order(3) == ["before", "after", "after", "before", "before", "after"]
    assert cp.run_order(4).count("before") == cp.run_order(4).count("after") == 4


# --- end to end -------------------------------------------------------------------------------

def test_leaves_branch_index_tree_stash_and_worktrees_as_found(repo, run_script):
    root, env, git = repo
    (root / "mod.py").write_text("x = 2\n", encoding="utf-8")                      # unstaged
    (root / "staged.txt").write_text("s\n", encoding="utf-8")
    git("add", "staged.txt")                                                        # staged
    (root / "tests" / "test_untracked.py").write_text(LOGGING_TEST.format(kind="untracked"),
                                                      encoding="utf-8")             # untracked
    (root / "stashed.txt").write_text("u\n", encoding="utf-8")
    git("stash", "push", "-u", "-q", "-m", "the user's own", "--", "stashed.txt")   # a user stash
    before = _state(git)
    r = run_script(SCRIPT, "--runs", "3", cwd=str(root), env=env)
    assert r.returncode in (0, 1), r.stdout + r.stderr
    assert _state(git) == before
    # the untracked test exists only in the user's tree, so it runs in the AFTER arm only
    assert sorted(set(_seen(root))) == ["tracked:c1", "tracked:c2", "untracked:c2"]


def test_runs_interleave_and_rotate_and_before_runs_the_parent_commit(repo, run_script):
    root, env, _ = repo
    r = run_script(SCRIPT, "--runs", "3", cwd=str(root), env=env)
    assert r.returncode in (0, 1), r.stdout + r.stderr
    assert _seen(root) == ["tracked:c1", "tracked:c2", "tracked:c2",
                           "tracked:c1", "tracked:c1", "tracked:c2"]


# Five runs where a verdict is expected: from five on, one run a busy machine held up does not count.
def test_a_clearly_faster_after_exits_0(make_repo, run_script):
    root, env, _ = make_repo({"tests/test_slow_arm.py": SLOW_ARM_TEST})
    r = run_script(SCRIPT, "--runs", "5", cwd=str(root), env=dict(env, SLOW_VERSION="c1"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert b"Verdict: faster" in r.stdout


def test_a_clearly_slower_after_exits_1_and_says_slower(make_repo, run_script):
    root, env, _ = make_repo({"tests/test_slow_arm.py": SLOW_ARM_TEST})
    r = run_script(SCRIPT, "--runs", "5", cwd=str(root), env=dict(env, SLOW_VERSION="c2"))
    assert r.returncode == 1, r.stdout + r.stderr
    assert b"Verdict: slower" in r.stdout


def test_json_reports_runs_medians_and_verdict(make_repo, run_script):
    root, env, _ = make_repo({"tests/test_slow_arm.py": SLOW_ARM_TEST})
    r = run_script(SCRIPT, "--runs", "5", "--json", cwd=str(root),
                   env=dict(env, SLOW_VERSION="c1"))
    assert r.returncode == 0, r.stdout + r.stderr
    doc = json.loads(r.stdout)
    assert doc["ok"] is True and doc["command"] == "compare_performance"
    data = doc["data"]
    assert data["verdict"] == "faster"
    assert len(data["before_ms"]) == len(data["after_ms"]) == 5
    assert data["median_before_ms"] > data["median_after_ms"]
    assert isinstance(data["change_percent"], (int, float))
    assert doc["skipped"] == []


def test_json_failure_still_prints_an_envelope(tmp_path, git_env, run_script):
    env = dict(git_env, GIT_CEILING_DIRECTORIES=str(tmp_path.parent))
    r = run_script(SCRIPT, "--json", cwd=str(tmp_path), env=env)
    assert r.returncode == 2
    doc = json.loads(r.stdout)
    assert doc["ok"] is False and "git repository" in doc["error"].lower()


@pytest.mark.parametrize("args", [("--runs", "2"), ("--runs", "x"), ("-k", "x")])
def test_bad_arguments_exit_2(repo, run_script, args):
    root, env, _ = repo
    r = run_script(SCRIPT, *args, cwd=str(root), env=env)
    assert r.returncode == 2, r.stdout + r.stderr


def _add_marked_failing_test(root, git):
    (root / "tests" / "test_marked.py").write_text(
        "import pytest\n\n\n@pytest.mark.real_hosts\ndef test_reaches_a_real_host():\n"
        "    raise AssertionError('must be excluded')\n", encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\nmarkers =\n    real_hosts: reaches a real host\n",
                                     encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "marked test")


def test_pytest_arguments_after_a_double_dash_reach_both_arms(make_repo, run_script):
    root, env, git = make_repo(versions=("c1", "c2"))
    _add_marked_failing_test(root, git)
    r = run_script(SCRIPT, "--runs", "3", "--", "-m", "not real_hosts", cwd=str(root), env=env)
    assert r.returncode in (0, 1), r.stdout + r.stderr


def test_without_arguments_the_marked_test_runs_and_fails_the_comparison(make_repo, run_script):
    root, env, git = make_repo(versions=("c1", "c2"))
    _add_marked_failing_test(root, git)
    r = run_script(SCRIPT, "--runs", "3", cwd=str(root), env=env)
    assert r.returncode == 2, r.stdout + r.stderr


@pytest.mark.parametrize("broken", ["c1", "c2"])
def test_a_failing_suite_in_either_arm_exits_2_and_leaves_no_worktree(make_repo, run_script,
                                                                      broken):
    failing = ("import pathlib\n\n\ndef test_fails_in_one_arm():\n"
               f"    assert pathlib.Path('version.txt').read_text().strip() != {broken!r}\n")
    root, env, git = make_repo({"tests/test_one_arm.py": failing})
    r = run_script(SCRIPT, "--runs", "3", cwd=str(root), env=env)
    assert r.returncode == 2, r.stdout + r.stderr
    assert b"test suite failed" in r.stderr
    assert len(_worktrees(git)) == 1


def test_no_commits_exits_2(tmp_path, git_env, run_script):
    empty = tmp_path / "empty"
    empty.mkdir()
    _git_in(empty, git_env)("init", "-q")
    r = run_script(SCRIPT, cwd=str(empty), env=git_env)
    assert r.returncode == 2
    assert b"no commits" in r.stderr


def test_a_missing_git_exits_2_not_a_traceback(monkeypatch, capsys):
    """Spawning the program is the external edge, so it is the one replaced; everything above
    it is the real main()."""
    def no_git(argv, **kwargs):
        if argv[0] == "git":
            raise FileNotFoundError(2, "No such file or directory", "git")
        raise AssertionError(f"unexpected spawn {argv!r}")

    monkeypatch.setattr(cp.subprocess, "run", no_git)
    rc = cp.main()
    err = capsys.readouterr().err
    assert rc == 2
    assert "git" in err and "Traceback" not in err


def test_not_a_repository_exits_2(tmp_path, git_env, run_script):
    env = dict(git_env, GIT_CEILING_DIRECTORIES=str(tmp_path.parent))
    r = run_script(SCRIPT, cwd=str(tmp_path), env=env)
    assert r.returncode == 2 and b"git repository" in r.stderr.lower()


def test_single_commit_exits_2_and_creates_no_worktree(make_repo, run_script):
    root, env, git = make_repo(versions=("only",))
    r = run_script(SCRIPT, cwd=str(root), env=env)
    assert r.returncode == 2
    assert b"no parent commit" in r.stderr
    assert len(_worktrees(git)) == 1


# --- each arm imports its own code ------------------------------------------------------------

PKG_TEST = (
    "import os\n\nimport pkg\n\n\n"
    "def test_pkg():\n"
    "    with open(os.environ['PERF_LOG'], 'a') as log:\n"
    "        log.write('pkg:' + pkg.VERSION + '\\n')\n"
)


def _src_layout_repo(make_repo):
    root, env, git = make_repo({"tests/test_pkg.py": PKG_TEST,
                                "src/pkg/__init__.py": "VERSION = 'c1'\n"}, versions=("c1",))
    (root / "src" / "pkg" / "__init__.py").write_text("VERSION = 'c2'\n", encoding="utf-8")
    (root / "version.txt").write_text("c2\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "c2")
    return root, env, git


def test_each_arm_imports_the_package_from_its_own_tree(make_repo, run_script):
    """A src layout imported through PYTHONPATH, the way an editable install pointing at the
    user's tree is shadowed: the BEFORE arm must see the parent commit's package."""
    root, env, _ = _src_layout_repo(make_repo)
    r = run_script(SCRIPT, "--runs", "3", cwd=str(root),
                   env=dict(env, PYTHONPATH=str(root / "src")))
    assert r.returncode in (0, 1), r.stdout + r.stderr
    assert sorted(set(x for x in _seen(root) if x.startswith("pkg:"))) == ["pkg:c1", "pkg:c2"]


def test_a_finder_that_points_the_before_arm_at_the_after_code_exits_2(make_repo, run_script,
                                                                     tmp_path):
    """A setuptools editable install puts a finder on sys.meta_path, which beats PYTHONPATH, so
    the BEFORE arm would time the AFTER code. The script must refuse, not report a comparison."""
    root, env, _ = _src_layout_repo(make_repo)
    site_dir = tmp_path / "fake_editable"
    site_dir.mkdir()
    (site_dir / "sitecustomize.py").write_text(
        "import importlib.util, sys\n\n\n"
        "class _Editable:\n"
        "    @staticmethod\n"
        "    def find_spec(name, path=None, target=None):\n"
        "        if name != 'pkg':\n"
        "            return None\n"
        "        return importlib.util.spec_from_file_location(\n"
        f"            'pkg', {str(root / 'src' / 'pkg' / '__init__.py')!r},\n"
        f"            submodule_search_locations=[{str(root / 'src' / 'pkg')!r}])\n\n\n"
        "sys.meta_path.insert(0, _Editable)\n", encoding="utf-8")
    r = run_script(SCRIPT, "--runs", "3", cwd=str(root),
                   env=dict(env, PYTHONPATH=str(site_dir)))
    assert r.returncode == 2, r.stdout + r.stderr
    assert b"pkg" in r.stderr and b"BEFORE" in r.stderr
    assert not any(x.startswith("pkg:") for x in _seen(root))


# --- interrupted ------------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform == "win32",
                    reason="POSIX signal delivery; Ctrl-C on Windows is a console event")
def test_ctrl_c_during_a_before_run_removes_the_temporary_worktree(tmp_path, make_repo):
    started = tmp_path / "before_started"
    # c1's suite signals that it is running, then blocks until interrupted
    slow_test = ("import pathlib, time\n\n\ndef test_slow():\n"
                 "    if pathlib.Path('version.txt').read_text().strip() == 'c1':\n"
                 f"        pathlib.Path({str(started)!r}).write_text('x')\n"
                 "        time.sleep(60)\n")
    root, env, git = make_repo({"tests/test_slow.py": slow_test})
    (root / "mod.py").write_text("x = 2\n", encoding="utf-8")
    before = _state(git)

    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), SCRIPT)
    proc = subprocess.Popen([sys.executable, script, "--runs", "3"], cwd=str(root), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while not started.exists():
            assert proc.poll() is None, proc.communicate()
            assert time.monotonic() < deadline, "the BEFORE run never started"
            time.sleep(0.1)
        proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode != 0
    assert _state(git) == before
