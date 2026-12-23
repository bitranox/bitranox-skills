"""Tests for backlog-rank-display.py: a backlog number in a displayed line shows its item's title.

Every test builds real directories (repos with a `.git` entry and an OPEN-WORK.md) and runs the
hook's `main` with the event JSON Claude Code sends, reading what it would print. The per-session
state lives under CLAUDE_CONFIG_DIR, which each test points into tmp_path.
"""

import io
import json
from pathlib import Path

import pytest

import backlog_rank_display as D

HEADER = "# Open work\n\n"


def _repo(root: Path, name: str, *items: str) -> Path:
    path = root / name
    (path / ".git").mkdir(parents=True)
    (path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (path / "OPEN-WORK.md").write_text(HEADER + "".join(i + "\n" for i in items), encoding="utf-8")
    return path


def _item(rank: str, what: str, box: str = " ") -> str:
    return "- [%s] (2026-12-14) [%s] %s | size: small | open: x | next: y" % (box, rank, what)


@pytest.fixture
def tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two sibling repos: `home` (the session's cwd) and `kicad-skill`."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    root = tmp_path / "work"
    _repo(root, "home", _item("10", "USER (12:35): \"move U1 to the center of the board\""),
          _item("11g", "USER (11:08) chose \"Smallest\" for the SMD board"),
          _item("12", "FOUND: an item that was solved", box="x"))
    _repo(root, "kicad-skill", _item("104", "FOUND (pwm SMD at 71.5 x 29, 2026-12-14): place-auto "
                                     "leaves the analog parts off their pour"),
          _item("10", "USER: a kicad item that shares rank 10 with home"))
    return root


def _show(cwd: Path, delta: str, *, message: str = "m1", index: int = 0, session: str = "s1",
          final: bool = False) -> str | None:
    """What the hook displays for `delta`, or None when it leaves the line as it is."""
    event = {"session_id": session, "cwd": str(cwd), "hook_event_name": "MessageDisplay",
             "turn_id": "t1", "message_id": message, "index": index, "final": final, "delta": delta}
    out = io.StringIO()
    assert D.main(io.StringIO(json.dumps(event)), out) == 0
    if not out.getvalue():
        return None
    answer = json.loads(out.getvalue())["hookSpecificOutput"]
    assert answer["hookEventName"] == "MessageDisplay"
    return answer["displayContent"]


def test_a_rank_of_the_session_s_own_backlog_shows_its_title(tree: Path) -> None:
    shown = _show(tree / "home", "Next is [10] in the backlog.\n")
    assert shown == "Next is [10: \"move U1 to the center of the board\"] in the backlog.\n"


def test_a_rank_with_a_letter_suffix_is_looked_up_too(tree: Path) -> None:
    assert _show(tree / "home", "see [11g]") == "see [11g: chose \"Smallest\" for the SMD board]"


def test_a_closed_item_says_so(tree: Path) -> None:
    assert _show(tree / "home", "[12] is done") == "[12: closed: an item that was solved] is done"


def test_a_sibling_repo_named_on_the_line_supplies_the_item_and_its_name(tree: Path) -> None:
    shown = _show(tree / "home", "It is in kicad-skill's backlog under [104].")
    assert shown == ("It is in kicad-skill's backlog under "
                     "[104, kicad-skill: place-auto leaves the analog parts off their pour].")


def test_a_repo_named_earlier_in_the_same_message_supplies_a_bare_rank_later(tree: Path) -> None:
    assert _show(tree / "home", "Three follow-ups are in kicad-skill's backlog.\n", index=0) is None
    shown = _show(tree / "home", "Next: finish [104].\n", index=1)
    assert shown == "Next: finish [104, kicad-skill: place-auto leaves the analog parts off their pour].\n"


def test_a_new_message_forgets_the_repo_the_last_one_named(tree: Path) -> None:
    _show(tree / "home", "kicad-skill's backlog holds it.\n", message="m1")
    assert _show(tree / "home", "[10] next.\n", message="m2") == \
        "[10: \"move U1 to the center of the board\"] next.\n"


def test_a_rank_both_backlogs_hold_follows_the_repo_named_on_the_line(tree: Path) -> None:
    shown = _show(tree / "home", "kicad-skill [10]")
    assert shown == "kicad-skill [10, kicad-skill: a kicad item that shares rank 10 with home]"


def test_of_two_named_repos_holding_the_rank_the_nearest_before_it_wins(tree: Path) -> None:
    _repo(tree, "pynav", _item("104", "USER: a pynav item with the same rank"))
    assert _show(tree / "home", "pynav, then kicad-skill [104]") == \
        "pynav, then kicad-skill [104, kicad-skill: place-auto leaves the analog parts off their pour]"
    assert _show(tree / "home", "kicad-skill, then pynav [104]") == \
        "kicad-skill, then pynav [104, pynav: a pynav item with the same rank]"


def test_a_rank_no_candidate_backlog_holds_is_left_as_written(tree: Path) -> None:
    assert _show(tree / "home", "see [999] and kicad-skill's [998]\n") is None


def test_a_line_without_a_rank_is_left_as_written(tree: Path) -> None:
    assert _show(tree / "home", "plain text with a list [a] and a date.\n") is None


def test_lines_inside_a_code_fence_are_left_as_written(tree: Path) -> None:
    assert _show(tree / "home", "```python\n", index=0) is None
    assert _show(tree / "home", "x = [10]\n", index=1) is None
    assert _show(tree / "home", "```\n", index=2) is None
    assert _show(tree / "home", "then [10]\n", index=3) == \
        "then [10: \"move U1 to the center of the board\"]\n"


def test_a_fence_opened_and_closed_inside_one_delta_is_honoured(tree: Path) -> None:
    delta = "before [10]\n```\nx = [10]\n```\nafter [10]\n"
    title = "[10: \"move U1 to the center of the board\"]"
    assert _show(tree / "home", delta) == "before %s\n```\nx = [10]\n```\nafter %s\n" % (title, title)


def test_an_index_a_link_and_a_reference_definition_are_not_ranks(tree: Path) -> None:
    assert _show(tree / "home", "a[10] and [10](https://example.invalid) and f()[10]\n") is None
    assert _show(tree / "home", "[10]: https://example.invalid\n") is None


def test_a_name_inside_a_longer_name_does_not_select_that_repo(tree: Path) -> None:
    shown = _show(tree / "home", "my-kicad-skill-fork [10]")
    assert shown == "my-kicad-skill-fork [10: \"move U1 to the center of the board\"]"


def test_a_long_title_is_cut_at_a_word_with_an_ellipsis(tree: Path) -> None:
    _repo(tree, "long", _item("20", "USER: " + "word " * 40))
    shown = _show(tree / "long", "[20]")
    assert shown is not None and shown.startswith("[20: word word") and shown.endswith("...]")
    assert len(shown) <= len("[20: ]") + D.MAX_TITLE + len("...")


def test_a_linked_worktree_without_its_own_backlog_reads_the_main_checkout_s(tree: Path) -> None:
    main = tree / "home"
    linked = main / ".claude" / "worktrees" / "w1"
    linked.mkdir(parents=True)
    gitdir = main / ".git" / "worktrees" / "w1"
    gitdir.mkdir(parents=True)
    (linked / ".git").write_text("gitdir: %s\n" % gitdir, encoding="utf-8")
    assert _show(linked, "[10]") == "[10: \"move U1 to the center of the board\"]"
    assert _show(linked, "kicad-skill [104]") == \
        "kicad-skill [104, kicad-skill: place-auto leaves the analog parts off their pour]"


def test_an_empty_git_directory_is_not_taken_as_a_repository(tree: Path) -> None:
    stray = tree / "home" / "sub"
    (stray / ".git").mkdir(parents=True)
    assert _show(stray, "[10]") == "[10: \"move U1 to the center of the board\"]"


def test_a_cwd_outside_any_repo_shows_the_line_as_written(tmp_path: Path,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    assert _show(tmp_path, "[10]") is None


@pytest.mark.parametrize("stdin", ["", "not json", "[]", json.dumps({"hook_event_name": "Stop"}),
                                   json.dumps({"hook_event_name": "MessageDisplay", "delta": 5})])
def test_input_that_is_not_a_display_event_prints_nothing(stdin: str) -> None:
    out = io.StringIO()
    assert D.main(io.StringIO(stdin), out) == 0
    assert out.getvalue() == ""


def test_another_event_carrying_a_rank_and_a_cwd_prints_nothing(tree: Path) -> None:
    event = {"session_id": "s1", "cwd": str(tree / "home"), "hook_event_name": "Stop",
             "message_id": "m1", "delta": "[10]", "last_assistant_message": "[10]"}
    out = io.StringIO()
    assert D.main(io.StringIO(json.dumps(event)), out) == 0
    assert out.getvalue() == ""


def test_an_unreadable_state_file_does_not_stop_the_annotation(tree: Path) -> None:
    state = D.state_path("s1")
    assert state is not None
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("{not json", encoding="utf-8")
    assert _show(tree / "home", "[10]") == "[10: \"move U1 to the center of the board\"]"


def test_the_last_line_of_a_message_removes_the_session_s_state(tree: Path) -> None:
    state = D.state_path("s1")
    assert state is not None
    _show(tree / "home", "kicad-skill's backlog holds it.\n", index=0)
    assert state.is_file()
    _show(tree / "home", "[104] next.", index=1, final=True)
    assert not state.exists()


def test_a_session_id_that_is_not_a_plain_name_keeps_no_state() -> None:
    assert D.state_path("../../etc/x") is None
    assert D.state_path("") is None


def test_a_due_field_is_not_part_of_the_title(tree: Path) -> None:
    _repo(tree, "due", "- [ ] (2026-12-14) [77] USER: re-measure | due: 2026-12-24 | size: 1")
    assert _show(tree / "due", "see [77]") == "see [77: re-measure]"
