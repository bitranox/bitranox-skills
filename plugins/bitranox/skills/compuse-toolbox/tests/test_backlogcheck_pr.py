"""backlogcheck: unranked and wrapped items, and PR activity newer than an item's last edit."""

from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import backlogcheck
from backlogcheck import FetchError, GhRunner, PrEvent, PrLookup, PrRef, PrState, Scope

REPO = "acme/widget"


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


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


# --- parsing: the format the backlog uses ------------------------------------------------------


def test_an_unranked_item_is_read_with_rank_none() -> None:
    items = backlogcheck.parse_items("- [ ] (2026-09-22) USER: check the PR | size: 1\n")
    assert [(i.rank, i.since) for i in items] == [(None, "2026-09-22")]


def test_a_wrapped_item_carries_its_continuation_lines_and_its_line_span() -> None:
    text = (
        "# Open work\n"
        "\n"
        "- [ ] (2026-09-22) USER: first line\n"
        "  second line names PR #3901 | next: wait\n"
        "- [x] (2026-09-01) FOUND: closed\n"
        "  closed continuation\n"
        "- [ ] (2026-10-01) FOUND: other\n"
    )
    first, second = backlogcheck.parse_items(text)
    assert "PR #3901" in first.body
    assert (first.first_line, first.last_line) == (3, 4)
    assert "closed continuation" not in second.body
    assert (second.first_line, second.last_line) == (7, 7)


def test_the_cli_refuses_a_backlog_whose_open_items_it_cannot_parse(tmp_path: Path) -> None:
    backlog = tmp_path / "OPEN-WORK.md"
    backlog.write_text("- [ ] no date here at all\n- [ ] neither here\n", encoding="utf-8")
    out = subprocess.run(
        [sys.executable, str(Path(backlogcheck.__file__)), "--file", str(backlog)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode == 2
    assert "2 open-item lines" in out.stderr and "parsed 0" in out.stderr


# --- PR references -----------------------------------------------------------------------------


def test_pr_refs_are_read_from_urls_owner_repo_refs_and_pr_worded_bare_numbers() -> None:
    body = (
        "check https://github.com/example-org/tool/pull/3901#issuecomment-1 and acme/widget#7; "
        "the #3812 PR head branch; PRs #10 and #11; issue #190 is an internal task id"
    )
    refs = backlogcheck.pr_refs(body, default_repo=REPO)
    assert refs == [
        PrRef("acme/widget", 7),
        PrRef("acme/widget", 10),
        PrRef("acme/widget", 11),
        PrRef("acme/widget", 3812),
        PrRef("example-org/tool", 3901),
    ]


def test_a_bare_pr_number_needs_a_default_repo() -> None:
    assert backlogcheck.pr_refs("the #3812 PR head branch", default_repo=None) == []


# --- the window: the item's last COMMITTED edit ------------------------------------------------


def test_the_window_is_the_latest_committed_edit_to_any_line_of_the_item(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    backlog = repo / "OPEN-WORK.md"
    backlog.write_text("- [ ] (2026-09-22) USER: a\n  b\n", encoding="utf-8")
    _git(repo, "add", "OPEN-WORK.md")
    _git(repo, "commit", "-q", "-m", "raise", date="2026-09-22T10:00:00+00:00")
    backlog.write_text("- [ ] (2026-09-22) USER: a\n  b updated\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "update", date="2026-09-24T14:00:00+00:00")
    item = backlogcheck.parse_items(backlog.read_text(encoding="utf-8"))[0]
    window = backlogcheck.last_edit(backlog, item)
    assert window.at == _utc("2026-09-24T14:00:00")
    assert window.uncommitted is False
    assert window.source is backlogcheck.WindowSource.LAST_EDIT


def test_an_uncommitted_edit_keeps_the_committed_window_and_says_so(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    backlog = repo / "OPEN-WORK.md"
    backlog.write_text("- [ ] (2026-09-22) USER: a\n  b\n", encoding="utf-8")
    _git(repo, "add", "OPEN-WORK.md")
    _git(repo, "commit", "-q", "-m", "raise", date="2026-09-22T10:00:00+00:00")
    backlog.write_text("- [ ] (2026-09-22) USER: a\n  b edited, not committed\n", encoding="utf-8")
    item = backlogcheck.parse_items(backlog.read_text(encoding="utf-8"))[0]
    window = backlogcheck.last_edit(backlog, item)
    assert window.at == _utc("2026-09-22T10:00:00")
    assert window.uncommitted is True


def test_an_untracked_backlog_falls_back_to_the_first_raised_date(tmp_path: Path) -> None:
    backlog = tmp_path / "OPEN-WORK.md"
    backlog.write_text("- [ ] (2026-09-22) USER: a\n", encoding="utf-8")
    item = backlogcheck.parse_items(backlog.read_text(encoding="utf-8"))[0]
    window = backlogcheck.last_edit(backlog, item)
    assert window.at == _utc("2026-09-22T00:00:00")
    assert window.source is backlogcheck.WindowSource.FIRST_RAISED


# --- PR evidence -------------------------------------------------------------------------------


def _state(*events: PrEvent, unresolved: int = 0) -> PrState:
    return PrState(
        state="OPEN",
        review_decision="REVIEW_REQUIRED",
        events=list(events),
        unresolved_threads=unresolved,
    )


def test_only_activity_newer_than_the_window_is_listed_and_the_users_own_reply_is_marked() -> None:
    state = _state(
        PrEvent("review", "copilot", _utc("2026-09-24T11:41:00"), "Approval recommended"),
        PrEvent("comment", "maintainer", _utc("2026-10-06T16:18:00"), "Could you fold that in"),
        PrEvent("comment", "me", _utc("2026-10-06T16:48:00"), "on it, by the weekend"),
    )
    lines = backlogcheck.pr_evidence(
        PrRef(REPO, 3901), state, since=_utc("2026-09-24T14:00:00"), viewer="me"
    )
    joined = "\n".join(lines)
    assert "Approval recommended" not in joined
    assert "2 events since 2026-09-24 14:00Z" in joined
    assert "maintainer" in joined and "fold that in" in joined
    assert "me (you)" in joined and "by the weekend" in joined


def test_a_quiet_pr_says_no_activity_and_still_reports_open_threads() -> None:
    state = _state(PrEvent("comment", "x", _utc("2026-09-01T00:00:00"), "old"), unresolved=2)
    lines = backlogcheck.pr_evidence(
        PrRef(REPO, 1), state, since=_utc("2026-09-24T00:00:00"), viewer="me"
    )
    joined = "\n".join(lines)
    assert "no activity since 2026-09-24" in joined
    assert "2 unresolved review threads" in joined


def test_a_failed_lookup_is_reported_as_a_failure_never_as_no_activity() -> None:
    lines = backlogcheck.pr_evidence(
        PrRef(REPO, 1), FetchError("HTTP 401"), since=_utc("2026-09-24T00:00:00"), viewer="me"
    )
    joined = "\n".join(lines)
    assert "could not ask GitHub" in joined and "HTTP 401" in joined
    assert "no activity" not in joined


def test_check_item_asks_the_injected_fetcher_for_every_referenced_pr(tmp_path: Path) -> None:
    asked: list[PrRef] = []

    def fetch(ref: PrRef) -> PrState | FetchError:
        asked.append(ref)
        return _state(
            PrEvent("comment", "maintainer", _utc("2026-10-06T16:18:00"), "please fold it in")
        )

    item = backlogcheck.parse_items("- [ ] (2026-09-22) USER: the #3901 PR waits\n")[0]
    scope = Scope.build(tmp_path, [tmp_path], PrLookup(REPO, fetch, "me"))
    report = backlogcheck.check_item(item, scope, since=_utc("2026-09-24T14:00:00"))
    assert asked == [PrRef(REPO, 3901)]
    assert any("please fold it in" in line for line in report.evidence)
    assert not report.nothing_to_check


def _one_comment_excerpt(body: str) -> str:
    node = {"author": {"login": "me"}, "createdAt": "2026-10-06T16:48:47Z", "body": body}
    state = backlogcheck.parse_pr_reply(json.dumps(_reply(comments=[node])))
    assert isinstance(state, PrState)
    return state.events[0].excerpt


def test_an_excerpt_skips_quoted_lines_so_a_reply_shows_what_was_said() -> None:
    body = "> Could you fold that in\r\n> thanks\r\n\r\non it, by the weekend..."
    assert _one_comment_excerpt(body).startswith("on it, by the weekend")


def test_an_all_quote_body_still_has_an_excerpt() -> None:
    assert _one_comment_excerpt("> only a quote") == "> only a quote"


# --- the GitHub reply is validated on entry: a shape it did not expect is a FetchError ----------
# gh is the true external edge. The fake is a Python script started through sys.executable at
# run_gh's `command` seam, so the real query, parse and error paths run on every OS: Windows
# CreateProcess cannot start a shebang file.

_FAKE_GH = """import sys
from pathlib import Path
sys.stdout.write(Path({reply!r}).read_text(encoding="utf-8"))
"""


def _fake_gh(tmp_path: Path, reply: object) -> GhRunner:
    path = tmp_path / "reply.json"
    path.write_text(reply if isinstance(reply, str) else json.dumps(reply), encoding="utf-8")
    fake = tmp_path / "fake_gh.py"
    fake.write_text(_FAKE_GH.format(reply=str(path)), encoding="utf-8")
    return functools.partial(backlogcheck.run_gh, command=(sys.executable, str(fake)))


def _reply(comments=(), reviews=(), threads=()) -> dict[str, Any]:
    pr = {
        "state": "OPEN",
        "reviewDecision": None,
        "comments": {"nodes": list(comments)},
        "reviews": {"nodes": list(reviews)},
        "reviewThreads": {"nodes": list(threads)},
    }
    return {"data": {"repository": {"pullRequest": pr}}}


def test_a_pending_draft_review_with_no_submit_time_is_skipped_not_a_crash(tmp_path: Path) -> None:
    pending = {"author": {"login": "me"}, "submittedAt": None, "state": "PENDING", "body": ""}
    seen = {"author": {"login": "bot"}, "createdAt": "2026-10-06T16:48:47Z", "body": "a comment"}
    gh = _fake_gh(tmp_path, _reply(comments=[seen], reviews=[pending]))
    state = backlogcheck.gh_fetch(PrRef(REPO, 7), gh=gh)
    assert isinstance(state, PrState)
    assert [(e.kind, e.author) for e in state.events] == [("comment", "bot")]


def test_a_reply_missing_a_nested_key_is_a_fetch_error(tmp_path: Path) -> None:
    reply = _reply()
    del reply["data"]["repository"]["pullRequest"]["reviewThreads"]
    state = backlogcheck.gh_fetch(PrRef(REPO, 7), gh=_fake_gh(tmp_path, reply))
    assert isinstance(state, FetchError)
    assert "reviewThreads" in state.reason


def test_a_timestamp_that_is_not_iso_is_a_fetch_error(tmp_path: Path) -> None:
    bad = {"author": {"login": "bot"}, "createdAt": "yesterday", "body": "x"}
    state = backlogcheck.gh_fetch(PrRef(REPO, 7), gh=_fake_gh(tmp_path, _reply(comments=[bad])))
    assert isinstance(state, FetchError)
    assert "createdAt" in state.reason


def test_a_node_of_the_wrong_type_is_a_fetch_error(tmp_path: Path) -> None:
    gh = _fake_gh(tmp_path, _reply(comments=["not an object"]))
    assert isinstance(backlogcheck.gh_fetch(PrRef(REPO, 7), gh=gh), FetchError)


def test_a_null_repository_is_a_fetch_error_naming_it(tmp_path: Path) -> None:
    gh = _fake_gh(tmp_path, {"data": {"repository": None}})
    state = backlogcheck.gh_fetch(PrRef(REPO, 7), gh=gh)
    assert isinstance(state, FetchError)
    assert "repository" in state.reason


def test_a_gh_that_cannot_be_started_is_a_fetch_error_naming_it(tmp_path: Path) -> None:
    gh = functools.partial(backlogcheck.run_gh, command=(str(tmp_path / "no-such-gh"),))
    state = backlogcheck.gh_fetch(PrRef(REPO, 7), gh=gh)
    assert isinstance(state, FetchError)
    assert state.reason.startswith("gh not runnable: ")


def test_run_gh_reports_exit_127_when_gh_cannot_start(tmp_path: Path) -> None:
    reply = backlogcheck.run_gh("api", "user", command=(str(tmp_path / "no-such-gh"),))
    assert reply.returncode == 127
    assert reply.stdout == ""


def test_parse_verdict_reads_the_first_heading_only() -> None:
    body = "<!-- marker -->\n### Changes recommended\n\n### Approval recommended\n"
    assert backlogcheck.parse_verdict(body) is backlogcheck.Verdict.CHANGES
    assert backlogcheck.parse_verdict("no heading") is None
