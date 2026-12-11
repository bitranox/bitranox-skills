"""Tests for bodyshrink.py: a real git store in tmp_path, committed with controlled dates."""
import json
import os
import subprocess
from pathlib import Path

import pytest

import bodyshrink as BS

_GIT_SCOPE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")


def _git(store: Path, *args: str, date: str | None = None) -> None:
    env = {k: v for k, v in os.environ.items() if k not in _GIT_SCOPE}
    env.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
    subprocess.run(["git", "-C", str(store), *args], check=True, env=env,
                   capture_output=True)


@pytest.fixture
def store(tmp_path):
    anchor = tmp_path / "tree"
    s = anchor / BS.STORE_DIRNAME
    (s / "facts").mkdir(parents=True)
    _git(s, "init", "-q", "-b", "main")
    return anchor, s


def _commit(s: Path, files: dict[str, str], date: str | None = None) -> None:
    for name, text in files.items():
        (s / "facts" / name).write_text(text, encoding="utf-8")
    _git(s, "add", "-A")
    _git(s, "commit", "-qm", "c", date=date)


def test_a_truncated_body_is_reported_with_the_commit_that_held_it(store, capsys):
    anchor, s = store
    _commit(s, {"fact-a.md": "x" * 2000, "fact-b.md": "y" * 1000})
    _commit(s, {"fact-a.md": "x" * 200, "fact-b.md": "y" * 900})
    assert BS.main(["--store", str(anchor), "--json"]) == 1
    env = json.loads(capsys.readouterr().out)
    assert env["ok"] is True and env["data"]["examined"] == 2
    [row] = env["data"]["shrunk"]
    assert row["slug"] == "fact-a" and row["now_bytes"] == 200 and row["largest_bytes"] == 2000
    head = subprocess.run(["git", "-C", str(s), "rev-list", "--max-parents=0", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    assert row["largest_commit"] == head


def test_a_largest_version_from_before_the_window_names_the_parent_commit(store, capsys):
    anchor, s = store
    _commit(s, {"fact-a.md": "x" * 2000}, date="2020-01-01T00:00:00")
    _commit(s, {"fact-a.md": "x" * 100})
    assert BS.main(["--store", str(anchor), "--json"]) == 1
    [row] = json.loads(capsys.readouterr().out)["data"]["shrunk"]
    assert row["largest_commit"].endswith("^") and row["largest_date"].startswith("before ")
    shown = subprocess.run(["git", "-C", str(s), "show", "%s:facts/fact-a.md"
                            % row["largest_commit"]], capture_output=True, text=True, check=True)
    assert len(shown.stdout) == 2000


def test_a_moderate_trim_and_a_growing_body_are_not_reported(store, capsys):
    anchor, s = store
    _commit(s, {"fact-a.md": "x" * 1000})
    _commit(s, {"fact-a.md": "x" * 600})
    assert BS.main(["--store", str(anchor)]) == 0
    assert "0 of 1 bodies" in capsys.readouterr().out


def test_an_archived_fact_is_not_a_truncation(store):
    anchor, s = store
    _commit(s, {"fact-a.md": "x" * 2000})
    (s / ".archive").mkdir()
    _git(s, "mv", "facts/fact-a.md", ".archive/fact-a.md")
    _git(s, "commit", "-qm", "archive")
    assert BS.main(["--store", str(anchor)]) == 0


def test_a_small_body_under_the_floor_is_ignored(store):
    anchor, s = store
    _commit(s, {"fact-a.md": "x" * 300})
    _commit(s, {"fact-a.md": "x" * 10})
    assert BS.main(["--store", str(anchor)]) == 0
    assert BS.main(["--store", str(anchor), "--min-bytes", "100"]) == 1


def test_a_shrink_older_than_the_window_is_not_reported(store):
    anchor, s = store
    _commit(s, {"fact-a.md": "x" * 2000}, date="2020-01-01T00:00:00")
    _commit(s, {"fact-a.md": "x" * 100}, date="2020-01-02T00:00:00")
    _commit(s, {"fact-b.md": "y" * 500})
    assert BS.main(["--store", str(anchor)]) == 0
    assert BS.main(["--store", str(anchor), "--since", "2019-12-01"]) == 1


def test_no_store_or_an_empty_window_is_an_error(tmp_path, store, capsys):
    assert BS.main(["--store", str(tmp_path / "nowhere"), "--json"]) == 2
    assert "error" in json.loads(capsys.readouterr().out)["data"]
    anchor, s = store
    _commit(s, {"fact-a.md": "x"}, date="2020-01-01T00:00:00")
    assert BS.main(["--store", str(anchor)]) == 2
    assert "no version" in capsys.readouterr().err


def test_a_store_that_is_not_a_repository_is_an_error(tmp_path, capsys):
    s = tmp_path / "plain" / BS.STORE_DIRNAME
    (s / "facts").mkdir(parents=True)
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp_path))
    old = os.environ.copy()
    os.environ.update(env)
    try:
        assert BS.main(["--store", str(s)]) == 2
    finally:
        os.environ.clear()
        os.environ.update(old)
    assert "git log failed" in capsys.readouterr().err


def test_the_raw_line_parser_keeps_both_blobs_and_drops_the_zero_side():
    a, b = "a" * 40, "b" * 40
    assert BS._parse_raw(":100644 100644 %s %s M\tfacts/x.md" % (a, b)) == [
        (a, "facts/x.md", True), (b, "facts/x.md", False)]
    assert BS._parse_raw(":000000 100644 %s %s A\tfacts/x.md" % ("0" * 40, b)) == [
        (b, "facts/x.md", False)]
    assert BS._parse_raw("garbage") == []


def test_a_bad_ratio_is_refused(store):
    anchor, _s = store
    assert BS.main(["--store", str(anchor), "--ratio", "1.5"]) == 2
