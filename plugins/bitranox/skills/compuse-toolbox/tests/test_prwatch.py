"""Tests for prwatch.py - wait for new activity on a PR, excluding your own account.

GitHub is reached through a fake `gh`, a Python script started through sys.executable at main's
`gh` seam (Windows CreateProcess cannot start a shebang file), so the real query, parsing and
exit-code paths run. The loop's timing goes through the injected `clock` and `sleep`.
"""

from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

import backlogcheck as B
import prwatch as W
import pytest

FAKE_GH = """import json, sys
from pathlib import Path
script = json.loads(Path({script!r}).read_text())
args = sys.argv[1:]
if args[:2] == ["api", "user"]:
    if script.get("viewer") is None:
        sys.stderr.write("gh: not logged in\\n")
        sys.exit(4)
    print(script["viewer"])
    sys.exit(0)
if args[:2] == ["pr", "view"]:
    print(script.get("head_date", "2026-11-01T10:00:00Z"))
    sys.exit(0)
counter = Path({counter!r})
calls = int(counter.read_text()) if counter.exists() else 0
counter.write_text(str(calls + 1))
replies = script["replies"]
reply = replies[min(calls, len(replies) - 1)]
if reply is None:
    sys.stderr.write("HTTP 502: Bad Gateway\\n")
    sys.exit(1)
print(json.dumps({{"data": {{"repository": {{"pullRequest": reply}}}}}}))
"""

OLD = "2026-11-01T09:00:00Z"
NEW = "2026-11-01T11:00:00Z"


def pr(comments=(), reviews=(), threads=(), state="OPEN"):
    return {
        "state": state,
        "reviewDecision": None,
        "comments": {"nodes": list(comments)},
        "reviews": {"nodes": list(reviews)},
        "reviewThreads": {"nodes": list(threads)},
    }


def comment(author, at, body="hello"):
    return {"author": {"login": author}, "createdAt": at, "body": body}


def review(author, at, body="reviewed", state="COMMENTED", kind="User"):
    who = {"__typename": kind, "login": author}
    return {"author": who, "submittedAt": at, "state": state, "body": body}


def copilot(at, body):
    return review("copilot-pull-request-reviewer", at, body=body, kind="Bot")


def thread(author, at, resolved=False, body="fix this"):
    return {"isResolved": resolved, "comments": {"nodes": [comment(author, at, body)]}}


class FakeGh:
    """Writes the fake gh's script; `runner` is the GhRunner main is given."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.runner: B.GhRunner = functools.partial(
            B.run_gh, command=(str(tmp_path / "no-gh-installed-yet"),)
        )

    def __call__(self, replies, viewer="me", **extra) -> None:
        script = self.tmp_path / "script.json"
        script.write_text(
            json.dumps({"replies": replies, "viewer": viewer, **extra}), encoding="utf-8"
        )
        fake = self.tmp_path / "fake_gh.py"
        fake.write_text(
            FAKE_GH.format(script=str(script), counter=str(self.tmp_path / "calls")),
            encoding="utf-8",
        )
        self.runner = functools.partial(B.run_gh, command=(sys.executable, str(fake)))


@pytest.fixture
def gh(tmp_path):
    return FakeGh(tmp_path)


class Clock:
    """Advances only when the tool sleeps, so a deadline is reached without waiting."""

    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def run(gh: FakeGh, *args, clock=None):
    clock = clock or Clock()
    return W.main(
        ["--repo", "o/r", "--pr", "7", *args], clock=clock.time, sleep=clock.sleep, gh=gh.runner
    )


def test_new_activity_from_someone_else_is_reported_with_exit_0(gh, capsys):
    gh([pr(comments=[comment("copilot", NEW, "looks wrong")])])
    assert run(gh, "--once") == 0
    out = capsys.readouterr().out
    assert "copilot" in out
    assert "looks wrong" in out


@pytest.mark.parametrize(
    "shape",
    [
        pr(comments=[comment("me", NEW)]),
        pr(reviews=[review("me", NEW)]),
        pr(threads=[thread("me", NEW)]),
    ],
    ids=["comment", "review", "thread"],
)
def test_your_own_activity_is_excluded_in_every_category(gh, capsys, shape):
    gh([shape])
    assert run(gh, "--once") == 1
    assert "no new activity" in capsys.readouterr().out


@pytest.mark.parametrize(
    "shape",
    [
        pr(comments=[comment("bot", OLD)]),
        pr(reviews=[review("bot", OLD)]),
        pr(threads=[thread("bot", OLD)]),
    ],
    ids=["comment", "review", "thread"],
)
def test_activity_before_the_head_commit_is_not_new(gh, shape):
    gh([shape])
    assert run(gh, "--once") == 1


def test_an_explicit_since_replaces_the_head_commit(gh):
    gh([pr(comments=[comment("bot", OLD)])])
    assert run(gh, "--once", "--since", "2026-11-01T08:00:00Z") == 0


def test_a_review_with_no_threads_is_still_activity_so_its_headline_gets_read(gh, capsys):
    gh([pr(reviews=[copilot(NEW, body="Generated no new comments, but the lock is wrong")])])
    assert run(gh, "--once") == 0
    assert "the lock is wrong" in capsys.readouterr().out


def test_a_bots_hidden_marker_does_not_eat_the_excerpt(gh, capsys):
    gh([pr(reviews=[copilot(NEW, body="<!-- ccr-overview-v2 --> ### Changes recommended")])])
    assert run(gh, "--once") == 3
    out = capsys.readouterr().out
    assert "ccr-overview" not in out
    assert "Changes recommended" in out


# Copilot states its verdict in the first `###` heading of the review body, after a hidden marker
# and a colour emoji. A "Needs a closer look" can come with no thread at all, so the verdict, not
# the thread count, says whether the review asks for work.
def copilot_body(heading, emoji=0x1F535):
    return (
        f"<!-- ccr-overview-v2 -->\n\n### {chr(emoji)} {heading}\n\n"
        "Summary.\n\n**No open issues**\n"
    )


@pytest.mark.parametrize(
    ("heading", "emoji"),
    [("Needs a closer look", 0x1F535), ("Changes recommended", 0x1F7E1)],
    ids=["closer-look", "changes"],
)
def test_a_review_asking_for_work_is_exit_3_and_names_its_verdict(gh, capsys, heading, emoji):
    gh([pr(reviews=[copilot(NEW, body=copilot_body(heading, emoji))])])
    assert run(gh, "--once") == 3
    assert f"verdict: {heading}" in capsys.readouterr().out


def test_an_approval_is_exit_0_and_names_its_verdict(gh, capsys):
    gh([pr(reviews=[copilot(NEW, body=copilot_body("Approval recommended", 0x1F7E2))])])
    assert run(gh, "--once") == 0
    assert "verdict: Approval recommended" in capsys.readouterr().out


def test_a_review_with_no_verdict_heading_is_plain_activity(gh, capsys):
    gh([pr(reviews=[review("human", NEW, body="LGTM, thanks")])])
    assert run(gh, "--once") == 0
    assert "verdict" not in capsys.readouterr().out


def test_the_newest_verdict_decides(gh):
    gh(
        [
            pr(
                reviews=[
                    copilot(
                        "2026-11-01T12:00:00Z",
                        body=copilot_body("Approval recommended", 0x1F7E2),
                    ),
                    copilot(NEW, body=copilot_body("Needs a closer look")),
                ]
            )
        ]
    )
    assert run(gh, "--once", "--since", "2026-11-01T10:00:00Z") == 0


@pytest.mark.parametrize(
    ("login", "kind"),
    [("stranger", "User"), ("copilot-pull-request-reviewer", "User"), ("other-app", "Bot")],
)
def test_a_verdict_heading_from_anyone_else_never_decides(gh, capsys, login, kind):
    later = "2026-11-01T12:00:00Z"
    spoof = review(login, later, body=copilot_body("Approval recommended", 0x1F7E2), kind=kind)
    gh([pr(reviews=[copilot(NEW, body=copilot_body("Changes recommended")), spoof])])
    assert run(gh, "--once", "--since", "2026-11-01T10:00:00Z") == 3
    assert "verdict: Changes recommended" in capsys.readouterr().out


def test_the_verdict_is_in_the_json_and_exit_3_is_still_ok(gh, capsys):
    gh([pr(reviews=[copilot(NEW, body=copilot_body("Needs a closer look"))])])
    assert run(gh, "--once", "--json") == 3
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True
    assert doc["data"]["verdict"] == "closer-look"
    assert doc["data"]["new"][0]["verdict"] == "closer-look"


def test_it_polls_until_activity_appears(gh):
    clock = Clock()
    gh([pr(), pr(), pr(comments=[comment("bot", NEW)])])
    assert run(gh, "--interval", "120", "--timeout", "1800", clock=clock) == 0
    assert clock.sleeps == [120, 120]


def test_quiet_until_the_deadline_is_exit_1_and_says_how_often_it_asked(gh, capsys):
    clock = Clock()
    gh([pr()])
    assert run(gh, "--interval", "120", "--timeout", "360", clock=clock) == 1
    assert "no new activity" in capsys.readouterr().out
    assert clock.now == 360
    assert clock.sleeps == [120, 120, 120]


def test_a_transient_failure_does_not_end_the_watch(gh, capsys):
    clock = Clock()
    gh([None, pr(comments=[comment("bot", NEW)])])
    assert run(gh, "--interval", "60", "--timeout", "600", clock=clock) == 0
    assert "502" in capsys.readouterr().err


def test_github_never_answering_is_exit_2_and_never_reads_as_quiet(gh, capsys):
    clock = Clock()
    gh([None])
    assert run(gh, "--interval", "120", "--timeout", "240", clock=clock) == 2
    captured = capsys.readouterr()
    assert "no new activity" not in captured.out
    assert "502" in captured.err


def test_an_unknown_viewer_refuses_because_it_cannot_exclude_you(gh, capsys):
    gh([pr(comments=[comment("someone", NEW)])], viewer=None)
    assert run(gh, "--once") == 2
    assert "--me" in capsys.readouterr().err


def test_me_overrides_the_viewer(gh):
    gh([pr(comments=[comment("alias", NEW)])], viewer=None)
    assert run(gh, "--once", "--me", "alias") == 1


def test_a_closed_pr_ends_the_wait_at_once(gh, capsys):
    clock = Clock()
    gh([pr(state="MERGED")])
    assert run(gh, "--timeout", "1800", clock=clock) == 1
    assert clock.sleeps == []
    assert "MERGED" in capsys.readouterr().out


def test_open_thread_count_is_reported_even_when_nothing_is_new(gh, capsys):
    gh([pr(threads=[thread("bot", OLD), thread("bot", OLD, resolved=True)])])
    assert run(gh, "--once") == 1
    assert "1 unresolved" in capsys.readouterr().out


def test_json_envelope(gh, capsys):
    gh([pr(comments=[comment("bot", NEW, "note")])])
    assert run(gh, "--once", "--json") == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True
    assert doc["command"] == "prwatch"
    assert doc["skipped"] == []
    assert doc["data"]["new"][0]["author"] == "bot"
    assert doc["data"]["new"][0]["kind"] == "comment"
    assert doc["data"]["unresolved_threads"] == 0


def test_quiet_is_ok_true_in_the_json_envelope_because_the_watch_ran(gh, capsys):
    gh([pr()])
    assert run(gh, "--once", "--json") == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True
    assert doc["data"]["new"] == []


@pytest.mark.parametrize("mode", ["--json", "--json-bare"])
def test_a_failure_still_emits_json_with_the_diagnostic_on_stderr(gh, capsys, mode):
    gh([None])
    assert run(gh, "--once", mode) == 2
    captured = capsys.readouterr()
    doc = json.loads(captured.out)
    assert "502" in doc["error"]
    assert ("ok" in doc) is (mode == "--json")
    if mode == "--json":
        assert (doc["ok"], doc["command"]) == (False, "prwatch")
    assert "502" in captured.err


def test_json_bare_prints_the_data_without_the_envelope(gh, capsys):
    gh([pr(comments=[comment("bot", NEW)])])
    assert run(gh, "--once", "--json-bare") == 0
    doc = json.loads(capsys.readouterr().out)
    assert "ok" not in doc
    assert doc["new"][0]["author"] == "bot"


def test_bad_arguments_are_exit_2(gh, capsys):
    gh([pr()])
    with pytest.raises(SystemExit) as raised:
        run(gh, "--once", "--since", "yesterday")
    assert raised.value.code == 2
    assert "--since" in capsys.readouterr().err


def test_a_usage_error_under_json_prints_the_envelope(gh, capsys):
    with pytest.raises(SystemExit) as raised:
        W.main(["--json", "--pr", "7"], gh=gh.runner)
    assert raised.value.code == 2
    doc = json.loads(capsys.readouterr().out)
    assert (doc["ok"], doc["command"]) == (False, "prwatch")
    assert "--repo" in doc["error"]


def test_a_usage_error_under_json_bare_prints_only_the_error(gh, capsys):
    with pytest.raises(SystemExit) as raised:
        W.main(["--json-bare", "--pr", "x"], gh=gh.runner)
    assert raised.value.code == 2
    out = capsys.readouterr().out
    assert out.startswith("{"), "a usage error under --json-bare printed no JSON"
    assert list(json.loads(out)) == ["error"]
    assert out.count("{") == 1


def test_a_gh_that_cannot_be_started_is_exit_2(gh, capsys):
    assert run(gh, "--once", "--me", "me", "--json") == 2
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is False
    assert "gh not runnable" in doc["error"]


def test_the_tool_is_listed_with_a_docstring():
    source = Path(W.__file__).read_text(encoding="utf-8")
    assert '"""Wait for new activity on a pull request' in source
    assert "OWNER/REPO --pr 123" in source


# The viewer's own PENDING (draft) review comes back with submittedAt null - exactly the state
# right after you act on a PR. It must not crash the read into exit 1 (which means "quiet").
def pending(author="me"):
    return {"author": {"login": author}, "submittedAt": None, "state": "PENDING", "body": ""}


def test_a_pending_draft_review_does_not_crash_and_activity_beside_it_is_still_reported(gh, capsys):
    gh([pr(comments=[comment("copilot", NEW, "looks wrong")], reviews=[pending()])])
    assert run(gh, "--once") == 0
    assert "looks wrong" in capsys.readouterr().out


def test_a_reply_of_an_unexpected_shape_is_exit_2_never_quiet(gh, capsys):
    broken = pr()
    del broken["reviewThreads"]
    gh([broken])
    assert run(gh, "--once", "--json") == 2
    captured = capsys.readouterr()
    assert "no new activity" not in captured.out
    assert "reviewThreads" in json.loads(captured.out)["error"]


@pytest.mark.parametrize("head_date", ["", "null", "not-a-date"])
def test_an_unreadable_head_commit_date_is_exit_2_never_quiet(gh, capsys, head_date):
    gh([pr()], head_date=head_date)
    assert run(gh, "--once", "--json") == 2
    captured = capsys.readouterr()
    assert "head commit" in json.loads(captured.out)["error"]
