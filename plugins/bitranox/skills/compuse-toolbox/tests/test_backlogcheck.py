"""backlogcheck: evidence that an open backlog item may already be done, from real git repos."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import backlogcheck
import pytest

OLD = "2019-06-01T12:00:00"
SCRIPT = Path(backlogcheck.__file__)


def _git(repo: Path, *args: str, date: str | None = None) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        {
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
    )
    if date:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def _commit(repo: Path, rel: str, content: str, msg: str, date: str | None = None) -> str:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    _git(repo, "add", rel)
    _git(repo, "commit", "-q", "-m", msg, date=date)
    return _git(repo, "rev-parse", "HEAD")


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    return path


def _check(line: str, own: Path, root: Path) -> backlogcheck.Report:
    item = backlogcheck.parse_items(line + "\n")[0]
    return backlogcheck.check_item(item, backlogcheck.Scope.build(own, [root]))


def _cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False, env=env
    )


@pytest.fixture
def tree(tmp_path: Path) -> dict[str, Path | str]:
    """A backlog repo and a sibling library repo that fixed the item after it was raised."""
    root = tmp_path / "libs"
    app = _repo(root / "app_repo")
    lib = _repo(root / "lib_x")
    _commit(lib, "src/env.py", "old\n", "initial", date=OLD)
    _git(lib, "tag", "v1.0.0")
    fix = _commit(lib, "src/env.py", "fixed\n", "keep leading zeros")
    _git(lib, "tag", "-a", "v1.1.0", "-m", "release")
    _commit(lib, "README.md", "x\n", "docs only")
    return {"root": root, "app": app, "lib": lib, "fix": fix}


def _paths(tree: dict[str, Path | str]) -> tuple[Path, Path]:
    return Path(tree["app"]), Path(tree["root"])


def test_only_open_items_are_read_with_their_rank_and_first_raised_date() -> None:
    text = (
        "# Open work\n\n"
        "- [ ] (2020-01-01) [30] FOUND: one | size: s | open: o | next: n\n"
        "- [x] (2020-01-01) [40] FOUND: closed | closed: done\n"
        "- [ ] (2020-02-03?) [50] USER: two\n"
        "- [ ] (unknown) [60] FOUND: three\n"
    )
    items = backlogcheck.parse_items(text)
    assert [(i.rank, i.since) for i in items] == [
        (30, "2020-01-01"),
        (50, "2020-02-03"),
        (60, None),
    ]


def test_a_named_sibling_repo_reports_commits_and_releases_since_the_item(tree) -> None:
    report = _check("- [ ] (2020-01-01) [30] FOUND: lib_x env layer loses zeros", *_paths(tree))
    joined = "\n".join(report.evidence)
    assert "lib_x" in joined
    assert "2 commits since 2020-01-01" in joined
    assert "v1.1.0" in joined and "v1.0.0" not in joined
    assert report.skipped == []


def test_a_hyphenated_spelling_still_finds_the_underscored_repo(tree) -> None:
    report = _check("- [ ] (2020-01-01) [30] FOUND: lib-x env layer", *_paths(tree))
    assert any("lib_x" in line for line in report.evidence)


def test_a_named_repo_git_cannot_count_is_listed_as_skipped(tree) -> None:
    # A repo with no commit yet: `rev-list --count HEAD` fails, so there is no count to show.
    _repo(Path(tree["root"]) / "lib_empty")
    report = _check("- [ ] (2020-01-01) [30] FOUND: lib_empty has the fix", *_paths(tree))
    assert report.evidence == []
    assert report.skipped == ["lib_empty: git could not count its commits since 2020-01-01"]


def test_a_cited_commit_is_located_in_the_first_release_that_contains_it(tree) -> None:
    short = str(tree["fix"])[:7]
    report = _check(
        f"- [ ] (2020-01-01) [40] FOUND: console fix on master ({short}) but unreleased",
        *_paths(tree),
    )
    assert any(short in line and "v1.1.0" in line for line in report.evidence), report.evidence


def _published(tmp_path: Path) -> tuple[Path, Path]:
    """A library with a bare origin holding its main branch; returns (root, clone)."""
    root = tmp_path / "libs"
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    lib = _repo(root / "lib_y")
    _commit(lib, "src/a.py", "a\n", "initial", date=OLD)
    _git(lib, "remote", "add", "origin", str(origin))
    _git(lib, "push", "-q", "-u", "origin", "main")
    return root, lib


def _cited(root: Path, sha: str) -> list[str]:
    app = root / "app_repo"
    if not app.exists():
        _repo(app)
    return _check(
        f"- [ ] (2020-01-01) [40] FOUND: lib_y fix ({sha[:7]}) NOT pushed", app, root
    ).evidence


def test_a_cited_commit_on_origins_default_branch_reads_as_pushed(tmp_path: Path) -> None:
    root, lib = _published(tmp_path)
    sha = _commit(lib, "src/a.py", "b\n", "fix")
    _git(lib, "push", "-q", "origin", "main")
    evidence = _cited(root, sha)
    assert any(sha[:7] in line and "pushed to origin/main" in line for line in evidence), evidence


def test_a_cited_commit_on_no_remote_branch_reads_as_not_pushed(tmp_path: Path) -> None:
    root, lib = _published(tmp_path)
    sha = _commit(lib, "src/a.py", "b\n", "local fix")
    evidence = _cited(root, sha)
    assert any(
        sha[:7] in line and "NOT pushed" in line and "last fetch" in line for line in evidence
    ), evidence


def test_a_cited_commit_on_no_branch_at_all_reads_as_rewritten_not_as_unpushed(
    tmp_path: Path,
) -> None:
    # A rebase or amend leaves the old commit reachable by sha but on no branch: "NOT pushed" would
    # send the reader to push something that was already replaced.
    root, lib = _published(tmp_path)
    sha = _commit(lib, "src/a.py", "b\n", "fix before rebase")
    _git(lib, "reset", "-q", "--hard", "HEAD~1")
    evidence = _cited(root, sha)
    assert any(sha[:7] in line and "on no branch" in line for line in evidence), evidence
    assert not any("NOT pushed" in line for line in evidence), evidence
    assert not any("unreleased" in line for line in evidence), evidence


def test_a_cited_commit_whose_abbreviation_is_all_digits_is_still_located(tmp_path: Path) -> None:
    # About 1 in 27 seven-character abbreviations is digits only. The other cited-commit tests
    # commit at the wall clock, so they meet one only by chance; this one searches fixed contents.
    root, lib = _published(tmp_path)
    sha = ""
    for attempt in range(2000):
        sha = _commit(lib, "src/a.py", f"{attempt}\n", "fix", date="2020-02-01T12:00:00")
        if sha[:7].isdigit():
            break
        _git(lib, "reset", "-q", "--hard", "HEAD~1")
    assert sha[:7].isdigit(), sha
    evidence = _cited(root, sha)
    assert any(
        sha[:7] in line and "NOT pushed" in line and "local main" in line for line in evidence
    ), evidence


def test_a_cited_commit_on_a_local_branch_only_names_it(tmp_path: Path) -> None:
    root, lib = _published(tmp_path)
    sha = _commit(lib, "src/a.py", "b\n", "local fix")
    evidence = _cited(root, sha)
    assert any(
        sha[:7] in line and "NOT pushed" in line and "local main" in line for line in evidence
    ), evidence


def test_a_cited_commit_only_on_another_remote_branch_names_that_branch(tmp_path: Path) -> None:
    root, lib = _published(tmp_path)
    _git(lib, "checkout", "-q", "-b", "topic")
    sha = _commit(lib, "src/a.py", "b\n", "topic fix")
    _git(lib, "push", "-q", "origin", "topic")
    evidence = _cited(root, sha)
    assert any(
        sha[:7] in line and "only on origin/topic" in line and "not on origin/main" in line
        for line in evidence
    ), evidence


def test_a_cited_commit_in_a_repo_without_a_remote_says_so(tree) -> None:
    short = str(tree["fix"])[:7]
    report = _check(f"- [ ] (2020-01-01) [40] FOUND: console fix ({short})", *_paths(tree))
    assert any(short in line and "no remote" in line for line in report.evidence), report.evidence


def test_a_named_path_reports_the_commits_that_touched_it(tree) -> None:
    report = _check("- [ ] (2020-01-01) [30] FOUND: lib_x src/env.py coerces digits", *_paths(tree))
    assert any("src/env.py" in line and "1 commit" in line for line in report.evidence), (
        report.evidence
    )


def test_a_path_cited_without_its_source_prefix_is_found_and_its_last_change_shown(
    tmp_path: Path,
) -> None:
    # The fix landed BEFORE the item was raised in another repo, so no since-window can show it;
    # only the last touch of the cited file does.
    root = tmp_path / "libs"
    app = _repo(root / "app_repo")
    lib = _repo(root / "lib_y")
    rel = "src/lib_y/adapters/display/rich.py"
    _commit(lib, rel, "old\n", "initial", date=OLD)
    _commit(lib, rel, "new\n", "build the console per call", date="2020-03-01T12:00:00")
    report = _check(
        "- [ ] (2020-06-01) [40] FOUND: lib_y builds its console at import "
        "(adapters/display/rich.py)",
        app,
        root,
    )
    hit = [line for line in report.evidence if rel in line]
    assert hit, report.evidence
    assert "last changed 2020-03-01" in hit[0] and "build the console per call" in hit[0]


def test_an_item_naming_nothing_checkable_says_so_instead_of_staying_silent(tree) -> None:
    report = _check("- [ ] (2020-01-01) [85] FOUND: decide whether to warn once", *_paths(tree))
    assert report.evidence == []
    assert report.nothing_to_check


def test_an_item_with_no_date_still_reports_releases_but_marks_the_window_unknown(tree) -> None:
    report = _check("- [ ] (unknown) [30] FOUND: lib_x thing", *_paths(tree))
    joined = "\n".join(report.evidence)
    assert "no first-raised date" in joined
    assert "v1.1.0" in joined


def _backlog(tree: dict[str, Path | str], text: str) -> Path:
    backlog = Path(tree["app"]) / "OPEN-WORK.md"
    backlog.write_text(text, encoding="utf-8")
    return backlog


def test_the_cli_prints_one_block_per_open_item_and_exits_zero(tree) -> None:
    backlog = _backlog(
        tree, "- [ ] (2020-01-01) [30] FOUND: lib_x env\n- [ ] (2020-01-01) [85] FOUND: decide\n"
    )
    out = _cli("--file", str(backlog), "--root", str(tree["root"]))
    assert out.returncode == 0, out.stderr
    assert "[30]" in out.stdout and "[85]" in out.stdout
    assert "v1.1.0" in out.stdout


SHIPPED_TAIL = (
    "- [ ] (2026-10-08) FOUND: an upstream poll blocks the executor | size: 1 read | open: fix"
    " built, DEPLOYED to the test host and PR OPENED upstream, then PUSHED a follow-up"
    " | next: wait for review\n"
)


def test_a_done_marker_past_the_items_head_is_flagged_for_a_read_to_the_end(tree) -> None:
    # The head ("what" plus "size: 1 read") reads open; only the tail says it shipped.
    report = _check(SHIPPED_TAIL.rstrip("\n"), *_paths(tree))
    assert report.done_markers == ["DEPLOYED", "PR OPENED", "PUSHED"]


def test_a_marker_inside_the_head_is_not_flagged_because_the_reader_already_sees_it(tree) -> None:
    report = _check(
        "- [ ] (2026-10-08) FOUND: FIXED-size ring overflows | size: 1 | next: n", *_paths(tree)
    )
    assert report.done_markers == []


def test_a_negated_or_lowercase_marker_is_not_flagged(tree) -> None:
    report = _check(
        "- [ ] (2026-10-08) FOUND: x | size: 1 | open: built but NOT PUSHED, never"
        " DEPLOYED; it was pushed aside",
        *_paths(tree),
    )
    assert report.done_markers == []


def test_done_markers_are_evidence_and_still_exit_0(tree) -> None:
    backlog = _backlog(tree, SHIPPED_TAIL)
    out = _cli("--file", str(backlog), "--root", str(tree["root"]), "--no-prs")
    assert out.returncode == 0, out.stderr
    assert "possibly done - read the line to its end: DEPLOYED, PR OPENED, PUSHED" in out.stdout
    assert "nothing named to check" in out.stdout


def test_the_json_envelope_carries_skipped_and_ok_true(tree) -> None:
    _repo(Path(tree["root"]) / "lib_empty")
    backlog = _backlog(
        tree,
        "- [ ] (2020-01-01) [30] FOUND: lib_empty and lib_x\n"
        "- [ ] (2020-01-01) [40] FOUND: see acme/widget#7\n",
    )
    out = _cli("--file", str(backlog), "--root", str(tree["root"]), "--no-prs", "--json")
    doc = json.loads(out.stdout)
    assert (out.returncode, doc["ok"], doc["command"]) == (0, True, "backlogcheck")
    assert doc["skipped"] == [
        "--no-prs: 1 PR reference(s) not looked up",
        "lib_empty: git could not count its commits since 2020-01-01",
    ]
    assert [row["rank"] for row in doc["data"]] == [30, 40]


def test_skipped_lookups_go_to_stderr_in_text_mode(tree) -> None:
    backlog = _backlog(tree, "- [ ] (2020-01-01) [40] FOUND: see acme/widget#7\n")
    out = _cli("--file", str(backlog), "--root", str(tree["root"]), "--no-prs")
    assert out.returncode == 0, out.stderr
    assert "backlogcheck: skipped: --no-prs: 1 PR reference(s) not looked up" in out.stderr
    assert "skipped" not in out.stdout


def test_open_lines_that_do_not_parse_are_exit_2_in_the_envelope(tree) -> None:
    backlog = _backlog(tree, "- [ ] no date or rank here\n")
    out = _cli("--file", str(backlog), "--json")
    doc = json.loads(out.stdout)
    assert (out.returncode, doc["ok"]) == (2, False)
    assert "1 open-item lines but parsed 0" in doc["error"]


def test_a_backlog_that_cannot_be_read_is_exit_2(tmp_path: Path) -> None:
    out = _cli("--file", str(tmp_path / "missing.md"))
    assert out.returncode == 2
    assert out.stderr.startswith("backlogcheck: cannot read ")


def test_a_usage_error_under_json_prints_the_envelope() -> None:
    out = _cli("--json", "--no-such-option")
    doc = json.loads(out.stdout)
    assert (out.returncode, doc["ok"], doc["command"]) == (2, False, "backlogcheck")
    assert "--no-such-option" in doc["error"]


def test_git_missing_from_path_is_exit_2_not_a_traceback(tree, tmp_path: Path) -> None:
    backlog = _backlog(tree, "- [ ] (2020-01-01) [30] FOUND: lib_x env\n")
    empty = tmp_path / "no-programs"
    empty.mkdir()
    env = {**os.environ, "PATH": str(empty)}
    out = _cli("--file", str(backlog), "--root", str(tree["root"]), "--no-prs", "--json", env=env)
    doc = json.loads(out.stdout)
    assert (out.returncode, doc["ok"]) == (2, False)
    assert doc["error"].startswith("cannot run git: ")
    assert "Traceback" not in out.stderr


def test_git_env_drops_every_git_variable_and_pins_the_message_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("GIT_DIR", "GIT_OBJECT_DIRECTORY", "GIT_CONFIG_PARAMETERS", "GIT_NAMESPACE"):
        monkeypatch.setenv(name, "/opt/elsewhere")
    monkeypatch.setenv("NOT_GIT_DIR", "kept")
    env = backlogcheck.git_env()
    assert [key for key in env if key.startswith("GIT_")] == []
    assert env["NOT_GIT_DIR"] == "kept"
    assert env["LC_ALL"] == "C"


def test_an_inherited_object_directory_does_not_hide_a_cited_commit(tree, tmp_path: Path) -> None:
    # A hook or linked worktree can export GIT_OBJECT_DIRECTORY; every `git -C <repo>` would then
    # read objects from there, and a commit that is in the named repo reads as unknown.
    short = str(tree["fix"])[:7]
    backlog = _backlog(tree, f"- [ ] (2020-01-01) [40] FOUND: console fix ({short})\n")
    elsewhere = tmp_path / "objects"
    elsewhere.mkdir()
    env = {**os.environ, "GIT_OBJECT_DIRECTORY": str(elsewhere)}
    out = _cli("--file", str(backlog), "--root", str(tree["root"]), "--no-prs", env=env)
    assert out.returncode == 0, out.stderr
    assert f"{short} (lib_x): first in tag v1.1.0" in out.stdout


# --- the four backlog/PR/remote jigs: where they run from, and their pinned decisions ----------

SCRIPTS = SCRIPT.parent
JIGS = ("backlogcheck", "backlogview", "prwatch", "remote_wait")
_PINNED = re.compile(r"(tests/test_\w+\.py)::(\w+)")


@pytest.mark.parametrize("name", JIGS)
def test_each_jig_runs_from_scripts(name: str) -> None:
    text = (SCRIPTS / f"{name}.py").read_text(encoding="utf-8")
    assert f"uv run scripts/{name}.py" in text
    assert "tools/" not in text


@pytest.mark.parametrize("name", JIGS)
def test_every_decision_names_a_test_that_exists(name: str) -> None:
    doc = ast.get_docstring(ast.parse((SCRIPTS / f"{name}.py").read_text(encoding="utf-8"))) or ""
    pins = _PINNED.findall(doc[doc.index("Decisions:") :])
    assert pins, f"{name} has no pinned decision"
    for rel, test in pins:
        source = (SCRIPTS.parent / rel).read_text(encoding="utf-8")
        assert re.search(rf"^def {test}\(", source, re.MULTILINE), f"{rel}::{test}"


def _dir_repo(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "libs"
    lib = _repo(root / "lib_dir")
    _commit(lib, "pkg/sub/deep/a.py", "1", "add a")
    _commit(lib, "pkg/sub/deep/b.py", "1", "add b")
    _commit(lib, "pkg/other.py", "1", "add other")
    _commit(lib, f"docs/api/gr{chr(0xFC)}n.md", "1", "add doc")
    return lib, root


@pytest.mark.parametrize("cited", ["pkg/sub", "./pkg/sub/"])
def test_a_cited_directory_is_one_line_with_its_own_history(tmp_path: Path, cited: str) -> None:
    report = _check(f"- [ ] (2020-01-01) [30] FOUND: `{cited}` leaks", *_dir_repo(tmp_path))
    assert len(report.evidence) == 1, report.evidence
    assert report.evidence[0].startswith("pkg/sub in lib_dir: 2 commits since 2020-01-01")
    assert report.evidence[0].endswith('"add b"')


def test_a_cited_file_below_a_cited_directory_keeps_its_own_line(tmp_path: Path) -> None:
    line = "- [ ] (2020-01-01) [30] FOUND: `pkg/sub` leaks in deep/a.py"
    report = _check(line, *_dir_repo(tmp_path))
    assert [entry.split(" in ")[0] for entry in report.evidence] == ["pkg/sub/deep/a.py", "pkg/sub"]


def test_a_cited_directory_holding_only_a_non_ascii_name_is_found(tmp_path: Path) -> None:
    """git quotes such a path in its listing, which would hide the directory it sits in."""
    report = _check("- [ ] (2020-01-01) [30] FOUND: docs/api is stale", *_dir_repo(tmp_path))
    assert [entry.split(":")[0] for entry in report.evidence] == ["docs/api in lib_dir"]
