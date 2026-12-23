"""backlogview: one row per open backlog item with the state its open:/next: fields say."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import backlogview as V
import pytest

SHIPPED_WAITING = (
    '- [ ] (2026-11-26) [82] USER: "a dark theme for the report" (two colour sets) | size: two'
    " small steps | open: shipped: on main, deployed on test and prod; left: the user's verdict on"
    " the printout | next: ask the user for the printout verdict\n"
)
PLAIN = (
    "- [ ] (2026-11-19) [15] USER: field help for the search form | size: M"
    " | open: needs a design | next: draft it\n"
)
HEAD_SAYS_SHIPPED = (
    "- [ ] (2026-11-19) [35] FOUND: template leftovers shipped in 0.1.0: the hello command"
    " | size: S | open: nobody asked yet | next: remove them\n"
)
DEFERRED = (
    "- [ ] (2026-11-27) [87] USER: lock the old export files | size: S"
    ' | open: deferred by the user ("we leave both unlocked") | next: wait\n'
)
DECIDE = (
    "- [ ] (2026-11-15) [30] DECIDE: a self-update timer on the hosts"
    " | open: first seen here | next: pick one\n"
)
WRAPPED = (
    "- [ ] (2026-11-20) [7] USER: new report types | size: large\n"
    "  | open: blocked on the settings follow-ups | next: brainstorm\n"
)


def _rows(text: str) -> dict[int | None, V.Row]:
    return {row.rank: row for row in V.parse_backlog(text, "t").rows}


def test_shipped_item_waiting_on_the_user_is_flagged_both_ways():
    row = _rows(SHIPPED_WAITING)[82]
    assert row.states == ("SHIPPED", "WAITING")
    assert row.origin == "USER"
    assert row.open.startswith("shipped: on main")


def test_plain_item_is_work():
    assert _rows(PLAIN)[15].states == ("work",)


def test_a_state_word_in_the_head_is_not_the_items_state():
    # "shipped in 0.1.0" describes the defect; the fields say nothing has happened
    assert _rows(HEAD_SAYS_SHIPPED)[35].states == ("work",)


def test_deferred_and_decide():
    assert _rows(DEFERRED)[87].states == ("DEFERRED",)
    assert _rows(DECIDE)[30].states == ("DECIDE",)


def test_a_field_on_a_wrapped_line_belongs_to_its_item():
    row = _rows(WRAPPED)[7]
    assert row.states == ("BLOCKED",)
    assert row.next == "brainstorm"


def test_rendered_row_shows_the_open_field_even_with_a_long_head():
    long_head = SHIPPED_WAITING.replace("(two colour sets)", "x" * 300)
    text = V.render([V.parse_backlog(long_head, "t")], width=40)
    assert "open: shipped: on main" in text
    assert "next: ask the user" in text


def test_open_lines_that_parse_to_nothing_are_refused():
    with pytest.raises(V.ViewError, match="none parsed"):
        V.parse_backlog("- [ ] no date or anything\n", "t")


def test_an_empty_backlog_reads_as_zero_rows_not_an_error():
    assert V.parse_backlog("# Open work\n\nnothing here\n", "t").rows == []


def test_missing_file_exits_2_with_a_json_refusal(tmp_path, capsys):
    assert V.main([str(tmp_path / "nope.md"), "--json"]) == 2
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["command"] == "backlogview"


def test_directory_path_reads_its_backlog_and_json_carries_every_row(tmp_path, capsys):
    (tmp_path / "OPEN-WORK.md").write_text(SHIPPED_WAITING + PLAIN, encoding="utf-8")
    assert V.main([str(tmp_path), "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["data"]["backlogs"][0]["rows"]
    assert [r["rank"] for r in rows] == [82, 15]


def _git(repo: Path, *args: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def test_ref_reads_the_committed_backlog_not_the_working_copy(tmp_path, capsys):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "OPEN-WORK.md").write_text(PLAIN, encoding="utf-8")
    _git(tmp_path, "add", "OPEN-WORK.md")
    _git(tmp_path, "commit", "-q", "-m", "c")
    (tmp_path / "OPEN-WORK.md").write_text(DEFERRED, encoding="utf-8")
    assert V.main([str(tmp_path), "--ref", "HEAD", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["data"]["backlogs"][0]["rows"]
    assert [r["rank"] for r in rows] == [15]


def test_ref_outside_a_repository_is_refused(tmp_path):
    (tmp_path / "OPEN-WORK.md").write_text(PLAIN, encoding="utf-8")
    assert V.main([str(tmp_path), "--ref", "HEAD"]) == 2


def _repo_with_other_file(repo: Path) -> None:
    _git(repo, "init", "-q", "-b", "main")
    (repo / "README").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "README")
    _git(repo, "commit", "-q", "-m", "c")


def test_backlog_not_in_the_ref_is_read_from_disk_with_one_note(tmp_path, capsys):
    # an untracked (or gitignored) backlog exists only on disk: read it there and say so once
    _repo_with_other_file(tmp_path)
    (tmp_path / "OPEN-WORK.md").write_text(DEFERRED, encoding="utf-8")
    assert V.main([str(tmp_path), "--ref", "HEAD", "--json"]) == 0
    captured = capsys.readouterr()
    backlog = json.loads(captured.out)["data"]["backlogs"][0]
    assert [r["rank"] for r in backlog["rows"]] == [87]
    assert backlog["source"] == f"{tmp_path / 'OPEN-WORK.md'} (on disk: not in HEAD)"
    notes = [line for line in captured.err.splitlines() if line.strip()]
    assert notes == [f"backlogview: {tmp_path / 'OPEN-WORK.md'}: not in HEAD, read from disk"]


def test_text_mode_names_the_disk_source_in_its_header(tmp_path, capsys):
    _repo_with_other_file(tmp_path)
    (tmp_path / "OPEN-WORK.md").write_text(PLAIN, encoding="utf-8")
    assert V.main([str(tmp_path), "--ref", "HEAD"]) == 0
    assert (
        captured_first_line(capsys)
        == f"== {tmp_path / 'OPEN-WORK.md'} (on disk: not in HEAD) (1 open)"
    )


def captured_first_line(capsys) -> str:
    return capsys.readouterr().out.splitlines()[0]


def test_a_ref_that_does_not_resolve_is_still_refused(tmp_path, capsys):
    _repo_with_other_file(tmp_path)
    (tmp_path / "OPEN-WORK.md").write_text(PLAIN, encoding="utf-8")
    assert V.main([str(tmp_path), "--ref", "origin/nosuch", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_a_backlog_in_neither_the_ref_nor_on_disk_is_refused(tmp_path, capsys):
    _repo_with_other_file(tmp_path)
    assert V.main([str(tmp_path), "--ref", "HEAD", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_states_are_an_enum_whose_printed_text_is_unchanged(capsys):
    row = _rows(SHIPPED_WAITING)[82]
    assert row.states == (V.State.SHIPPED, V.State.WAITING)
    assert [type(state) for state in row.states] == [V.State, V.State]
    text = V.render([V.parse_backlog(SHIPPED_WAITING + PLAIN, "t")], width=40)
    assert "SHIPPED+WAITING " in text
    assert "[15]   USER   work             field help" in text
    assert "State." not in text


def test_json_rows_carry_the_state_text_not_the_member_name(tmp_path, capsys):
    (tmp_path / "OPEN-WORK.md").write_text(SHIPPED_WAITING + PLAIN, encoding="utf-8")
    assert V.main([str(tmp_path), "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert (doc["ok"], doc["skipped"]) == (True, [])
    assert [row["states"] for row in doc["data"]["backlogs"][0]["rows"]] == [
        ["SHIPPED", "WAITING"],
        ["work"],
    ]


def test_a_usage_error_under_json_prints_the_envelope(capsys):
    with pytest.raises(SystemExit) as raised:
        V.main(["--json"])
    assert raised.value.code == 2
    doc = json.loads(capsys.readouterr().out)
    assert (doc["ok"], doc["command"]) == (False, "backlogview")
    assert "paths" in doc["error"]


def test_a_refusal_goes_to_stderr_in_text_mode(tmp_path, capsys):
    assert V.main([str(tmp_path / "nope.md")]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("backlogview: ")


def test_git_missing_from_path_is_exit_2_not_a_traceback(tmp_path, monkeypatch, capsys):
    (tmp_path / "OPEN-WORK.md").write_text(PLAIN, encoding="utf-8")
    empty = tmp_path / "no-programs"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert V.main([str(tmp_path), "--ref", "HEAD", "--json"]) == 2
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is False
    assert doc["error"].startswith("cannot run git: ")


def test_a_due_field_is_its_own_field_and_is_shown():
    text = PLAIN.rstrip("\n") + " | due: 2026-12-24T09:00Z\n"
    row = _rows(text)[15]
    assert (row.next, row.due) == ("draft it", "2026-12-24T09:00Z")
    assert "due: 2026-12-24T09:00Z" in V.render([V.parse_backlog(text, "t")], width=90)
    assert "due:" not in V.render([V.parse_backlog(PLAIN, "t")], width=90)
