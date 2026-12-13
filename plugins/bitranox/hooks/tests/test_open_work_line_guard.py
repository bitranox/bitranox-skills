"""Tests for open-work-line-guard.py: an edit to an OPEN-WORK.md item another branch changed is named.

Every test builds a real git repository: the hook's verdict comes from git's view of the branches,
and a faked git would test the fake.
"""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

import open_work_line_guard as G

HEADER = "# Open work\n\n"
ITEM_1 = "- [ ] (2026-12-01) [1] USER: first item | size: small | open: x | next: y"
ITEM_2 = "- [ ] (2026-12-01) [2] FOUND: second item | size: small | open: x | next: y"


def _git(repo: Path, *args: str, when: int | None = None) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_AUTHOR_NAME": "Peer", "GIT_AUTHOR_EMAIL": "p@example.invalid",
                "GIT_COMMITTER_NAME": "Peer", "GIT_COMMITTER_EMAIL": "p@example.invalid"})
    if when is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = "@%d +0000" % when
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=env,
                         check=True)
    return out.stdout.decode()


def _commit(repo: Path, text: str, msg: str, when: int | None = None) -> None:
    (repo / "OPEN-WORK.md").write_text(text)
    _git(repo, "add", "OPEN-WORK.md")
    _git(repo, "commit", "-q", "-m", msg, when=when)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repo on `main` holding items [1] and [2]."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _commit(r, HEADER + ITEM_1 + "\n" + ITEM_2 + "\n", "base")
    return r


def _peer_branch(repo: Path, text: str, when: int | None = None) -> None:
    """A branch `peer` off main that commits `text`, then back on main."""
    _git(repo, "checkout", "-q", "-b", "peer")
    _commit(repo, text, "peer closes or edits an item", when=when)
    _git(repo, "checkout", "-q", "main")


def _edit(repo: Path, old: str, new: str) -> dict:
    return {"tool_name": "Edit",
            "tool_input": {"file_path": str(repo / "OPEN-WORK.md"), "old_string": old,
                           "new_string": new}}


def test_a_peer_change_to_the_edited_item_on_another_branch_fires(repo):
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: peer did it") + "\n" + ITEM_2 + "\n")
    text = G.assess(_edit(repo, ITEM_1, ITEM_1.replace("next: y", "next: mine")))
    assert text is not None
    assert "item [1]" in text and "peer" in text and "next: peer did it" in text


def test_a_peer_closing_the_edited_item_fires_with_no_such_item(repo):
    _peer_branch(repo, HEADER + ITEM_2 + "\n")
    text = G.assess(_edit(repo, ITEM_1, ITEM_1.replace("next: y", "next: mine")))
    assert text is not None and "(no such item)" in text


def test_a_peer_change_to_a_different_item_is_silent(repo):
    _peer_branch(repo, HEADER + ITEM_1 + "\n" + ITEM_2.replace("next: y", "next: z") + "\n")
    assert G.assess(_edit(repo, ITEM_1, ITEM_1.replace("next: y", "next: mine"))) is None


def test_a_peer_adding_the_same_rank_fires(repo):
    item_3 = "- [ ] (2026-12-02) [3] FOUND: peer's third | size: s | open: o | next: n"
    _peer_branch(repo, HEADER + ITEM_1 + "\n" + ITEM_2 + "\n" + item_3 + "\n")
    mine = "- [ ] (2026-12-02) [3] FOUND: my third | size: s | open: o | next: n"
    assert G.assess(_edit(repo, ITEM_2, ITEM_2 + "\n" + mine)) is not None


def test_a_branch_head_already_contains_is_silent(repo):
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: merged") + "\n" + ITEM_2 + "\n")
    _git(repo, "merge", "-q", "--ff-only", "peer")
    edited = ITEM_1.replace("next: y", "next: merged")
    assert G.assess(_edit(repo, edited, edited + " more")) is None


def test_an_own_unpushed_change_does_not_fire(repo):
    # `peer` stands for a stale remote branch at the base: main changed [1] itself afterwards,
    # and peer changed only [2]. Item [1] differs between peer and main, but peer did not change it.
    _peer_branch(repo, HEADER + ITEM_1 + "\n" + ITEM_2.replace("next: y", "next: z") + "\n")
    mine = ITEM_1.replace("next: y", "next: committed here")
    _commit(repo, HEADER + mine + "\n" + ITEM_2 + "\n", "own change")
    assert G.assess(_edit(repo, mine, mine + " again")) is None


def test_the_same_change_already_on_disk_is_silent(repo):
    same = ITEM_1.replace("next: y", "next: both")
    _peer_branch(repo, HEADER + same + "\n" + ITEM_2 + "\n")
    _commit(repo, HEADER + same + "\n" + ITEM_2 + "\n", "same text here")
    assert G.assess(_edit(repo, same, same + " later")) is None


def test_merged_branches_do_not_use_up_the_branch_cap(repo):
    # More merged branches than MAX_REFS, all newer than the peer: they must not crowd it out.
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: peer") + "\n" + ITEM_2 + "\n",
                 when=int(time.time()) - 3600)
    for i in range(G.MAX_REFS + 2):
        _git(repo, "commit", "-q", "--allow-empty", "-m", "c%d" % i)
        _git(repo, "branch", "merged-%d" % i)
    _git(repo, "commit", "-q", "--allow-empty", "-m", "tip")
    assert G.assess(_edit(repo, ITEM_1, ITEM_1 + " m")) is not None


def test_a_branch_not_moved_for_weeks_is_ignored(repo):
    old = int(time.time()) - (G.RECENT_DAYS + 3) * 86400
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: stale") + "\n" + ITEM_2 + "\n",
                 when=old)
    assert G.assess(_edit(repo, ITEM_1, ITEM_1 + " x")) is None


def test_a_write_that_replaces_the_peer_item_fires(repo):
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: peer") + "\n" + ITEM_2 + "\n")
    event = {"tool_name": "Write",
             "tool_input": {"file_path": str(repo / "OPEN-WORK.md"),
                            "content": HEADER + ITEM_1.replace("next: y", "next: mine") + "\n"
                            + ITEM_2 + "\n"}}
    assert G.assess(event) is not None


def test_a_multiedit_touching_the_item_fires(repo):
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: peer") + "\n" + ITEM_2 + "\n")
    event = {"tool_name": "MultiEdit",
             "tool_input": {"file_path": str(repo / "OPEN-WORK.md"),
                            "edits": [{"old_string": ITEM_1, "new_string": ITEM_1 + " m"}]}}
    assert G.assess(event) is not None


def test_another_file_or_tool_is_silent(repo):
    # NOTES.md holds the same item and the peer changes it there too, so only the filename
    # check keeps this quiet.
    body = HEADER + ITEM_1 + "\n" + ITEM_2 + "\n"
    (repo / "NOTES.md").write_text(body)
    _git(repo, "add", "NOTES.md")
    _git(repo, "commit", "-q", "-m", "notes")
    _git(repo, "checkout", "-q", "-b", "peer")
    (repo / "NOTES.md").write_text(body.replace("next: y", "next: peer", 1))
    _git(repo, "add", "NOTES.md")
    _commit(repo, body.replace("next: y", "next: peer", 1), "peer edits both")
    _git(repo, "checkout", "-q", "main")
    event = _edit(repo, ITEM_1, ITEM_1 + " m")
    event["tool_input"]["file_path"] = str(repo / "NOTES.md")
    assert G.assess(event) is None
    assert G.assess({"tool_name": "Bash", "tool_input": {"command": "true"}}) is None


def test_an_edit_outside_any_item_line_is_silent(repo):
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: peer") + "\n" + ITEM_2 + "\n")
    assert G.assess(_edit(repo, "# Open work", "# Open work (backlog)")) is None


def test_outside_a_git_repository_it_is_silent(tmp_path):
    f = tmp_path / "OPEN-WORK.md"
    f.write_text(HEADER + ITEM_1 + "\n")
    assert G.assess(_edit(tmp_path, ITEM_1, ITEM_1 + " m")) is None


def test_main_prints_additional_context_and_exits_0(repo, capsys):
    _peer_branch(repo, HEADER + ITEM_1.replace("next: y", "next: peer") + "\n" + ITEM_2 + "\n")
    assert G.main(json.dumps(_edit(repo, ITEM_1, ITEM_1 + " m"))) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
    assert "OPEN-WORK CHECK" in out["hookSpecificOutput"]["additionalContext"]


def test_main_on_garbage_input_exits_0_silently(capsys):
    assert G.main("not json") == 0
    assert capsys.readouterr().out == ""


def test_touched_ranks_reads_items_from_both_sides_of_an_edit():
    ranks = G.touched_ranks({"old_string": ITEM_1, "new_string": ITEM_2}, "")
    assert ranks == {1, 2}
