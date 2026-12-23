"""open_work: OPEN-WORK.md as data. ASCII only.

Driven against real files in tmp_path and the repo's own live backlog; nothing of ours is patched.
"""
import datetime
import os
import re
import subprocess
from pathlib import Path

import pytest

import open_work as ow

REPO = Path(__file__).resolve().parents[4]
LIVE = REPO / "OPEN-WORK.md"
_ANY_ITEM = re.compile(r"-\s*\[[ xX]\]\s*\([^)]*\)\s*\[\d+\]")


def _item(rank, state=" ", origin="USER", what="x"):
    return "- [%s] (2026-10-01) [%d] %s: %s | size: 1 | open: o | next: n" % (state, rank, origin, what)


def _backlog(tmp_path, *lines):
    p = tmp_path / "OPEN-WORK.md"
    # Bytes, not write_text: text mode writes CRLF on Windows, and the backlog keeps a file's line end.
    p.write_bytes((ow.HEADER + "\n".join(lines) + "\n").encode("utf-8"))
    return p


def test_every_item_line_of_the_live_backlog_parses():
    lines = LIVE.read_text(encoding="utf-8").split("\n")
    raw = [ln for ln in lines if _ANY_ITEM.match(ln.strip())]
    items = [it for _, it in ow.iter_items(lines)]
    # The live file, not an empty stand-in. Solved lines are deleted, so the count shrinks as work
    # closes; any open item at all proves the parser met real lines.
    assert LIVE.is_file() and raw
    assert len(items) == len(raw)
    assert all(it.what for it in items)
    # an extraction that shares nothing with the parser's regexes: plain string positions
    for line, it in zip(raw, items):
        s = line.strip()
        after_box = s[s.index("[") + 1:]
        state_char, rest = after_box[0], after_box[after_box.index("]") + 1:]
        raised = rest[rest.index("(") + 1:rest.index(")")]
        tail = rest[rest.index(")") + 1:]
        rank = tail[tail.index("[") + 1:tail.index("]")]
        origin = tail[tail.index("]") + 1:].split(":", 1)[0].strip()
        assert (it.state == "open") == (state_char == " ")
        assert (it.raised, it.rank, it.origin) == (raised, int(rank), origin)


def test_a_full_line_parses_into_its_fields():
    it = ow.parse_line("- [ ] (2026-10-05) [17] USER: build it | size: 3 | open: why | next: do")
    assert it == ow.Item(rank=17, raised="2026-10-05", state=ow.ItemState.OPEN,
                         origin=ow.Origin.USER, what="build it", size="3", open="why", next="do",
                         closed=None, due=None)


def test_a_parsed_item_is_a_typed_record():
    it = ow.parse_line("- [x] (2026-10-05) [17] FOUND: done | closed: in 1.0")
    assert type(it) is ow.Item
    assert type(it.state) is ow.ItemState and it.state is ow.ItemState.CLOSED
    assert type(it.origin) is ow.Origin and it.origin is ow.Origin.FOUND
    assert ow.parse_line("- [ ] (2026-10-05) [18] no origin").origin is None


def test_an_item_exports_the_backlog_list_keys_in_order():
    it = ow.parse_line("- [ ] (2026-10-05) [17] USER: build it | next: do")
    data = it.to_data()
    assert list(data) == ["rank", "raised", "state", "origin", "what", "size", "open", "next",
                          "closed", "due"]
    assert (type(data["state"]), type(data["origin"])) == (str, str)
    assert data == {"rank": 17, "raised": "2026-10-05", "state": "open", "origin": "USER",
                    "what": "build it", "size": None, "open": None, "next": "do", "closed": None,
                    "due": None}


def test_item_text_is_the_line_after_its_rank_as_written():
    # Field order and wording stay the author's: a listing quotes the line, it does not rebuild it.
    line = "  - [ ]  (2026-10-05) [17]  USER: build it | next: do | size: 3   "
    assert ow.item_text(line) == "USER: build it | next: do | size: 3"
    assert ow.item_text("prose - [ ] (2026-10-05) [17] USER: x") == ""
    assert ow.item_text("- [ ] (2026-10-05) [17]") == ""


def test_a_closed_line_carries_its_reason():
    it = ow.parse_line(_item(10, "x") + " | closed: done in 8.5.0")
    assert it.state == "closed" and it.closed == "done in 8.5.0"


def test_a_label_repeated_inside_a_field_stays_in_that_field():
    it = ow.parse_line("- [ ] (2026-10-05) [3] FOUND: a | size: 1 | open: see | next: x | next: y")
    assert it.next == "x | next: y"


def test_prose_and_the_fenced_template_are_not_items(tmp_path):
    p = _backlog(tmp_path, "```", "- [ ] (2026-01-01) [40] USER: inside a fence", "```", _item(10))
    assert [it.rank for it in ow.list_items(p, state="all")] == [10]


def test_list_filters_by_state(tmp_path):
    p = _backlog(tmp_path, _item(10), _item(20, "x"), _item(30))
    assert [it.rank for it in ow.list_items(p)] == [10, 30]
    assert [it.rank for it in ow.list_items(p, state="closed")] == [20]
    assert [it.rank for it in ow.list_items(p, state="all")] == [10, 20, 30]


def test_a_missing_backlog_lists_nothing(tmp_path):
    assert ow.list_items(tmp_path / "OPEN-WORK.md") == []


def test_an_unknown_state_is_refused(tmp_path):
    with pytest.raises(ow.MalformedField):
        ow.list_items(_backlog(tmp_path, _item(10)), state="done")


def _git_init(path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "init", "-q", str(path)], check=True, env=env)


def test_backlog_path_is_the_git_top_level(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    deep = repo / "a" / "b"
    deep.mkdir(parents=True)
    _git_init(repo)
    # a push from a linked worktree exports GIT_DIR; it must not steer the answer
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nowhere"))
    assert ow.backlog_path(deep).resolve() == (repo / "OPEN-WORK.md").resolve()


def test_backlog_path_outside_a_repo_is_refused(tmp_path):
    with pytest.raises(ow.NotARepo):
        ow.backlog_path(tmp_path)


def _lines(p):
    return p.read_text(encoding="utf-8").split("\n")


def _add(p, rank, **kw):
    args = dict(origin="USER", what="w", size="1", open_="o", next_="n",
                today=datetime.date(2026, 10, 8))
    args.update(kw)
    return ow.add_item(p, rank, **args)


def test_a_rank_held_by_a_closed_line_is_refused_with_free_tens(tmp_path):
    p = _backlog(tmp_path, _item(10, "x"))
    with pytest.raises(ow.RankTaken, match="20"):
        _add(p, 10)


def test_a_taken_rank_below_ten_suggests_only_the_free_tens_above(tmp_path):
    # Below ten there is no lower ten to offer, so the suggestion is the first free one above.
    p = _backlog(tmp_path, _item(5), _item(10))
    with pytest.raises(ow.RankTaken, match=r"free tens nearby: 20$"):
        _add(p, 5)


def _crlf_backlog(tmp_path, *lines):
    p = tmp_path / "OPEN-WORK.md"
    p.write_bytes((ow.HEADER + "\n".join(lines) + "\n").replace("\n", "\r\n").encode("utf-8"))
    return p


def test_an_add_keeps_a_crlf_backlog_crlf_on_every_line(tmp_path):
    # A Windows checkout (core.autocrlf) holds the file as CRLF; rewriting it as LF turns the
    # whole file into a diff on that machine.
    p = _crlf_backlog(tmp_path, _item(10), _item(30))
    _add(p, 20)
    raw = p.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") > 0
    assert [it.rank for _, it in ow.iter_items(_lines(p))] == [10, 20, 30]


def test_a_close_keeps_a_crlf_backlog_crlf_and_deletes_only_its_line(tmp_path):
    p = _crlf_backlog(tmp_path, _item(10), _item(20))
    before = p.read_bytes()
    ow.close_item(p, 10, "done")
    raw = p.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")
    assert raw == before.replace((_item(10) + "\r\n").encode("utf-8"), b"")


def test_an_lf_backlog_stays_lf(tmp_path):
    p = _backlog(tmp_path, _item(10))
    _add(p, 20)
    assert b"\r" not in p.read_bytes()


def test_a_rewrite_is_flushed_to_disk_before_it_replaces_the_backlog(tmp_path, monkeypatch):
    # os.fsync is the OS edge this cannot observe otherwise: without it a crash after the
    # rename can leave an empty OPEN-WORK.md on filesystems that reorder metadata and data.
    synced = []
    real = ow.os.fsync
    monkeypatch.setattr(ow.os, "fsync", lambda fd: (synced.append(fd), real(fd)))
    p = _backlog(tmp_path, _item(10))
    _add(p, 20)
    assert synced


def test_a_new_line_goes_after_the_largest_smaller_rank(tmp_path):
    p = _backlog(tmp_path, _item(10), _item(30), _item(20))      # unsorted, as the live file is
    _add(p, 25)
    ranks = [it.rank for _, it in ow.iter_items(_lines(p))]
    assert ranks == [10, 30, 20, 25]


def test_a_rank_below_every_item_goes_before_the_first(tmp_path):
    p = _backlog(tmp_path, _item(10), _item(20))
    _add(p, 5)
    assert [it.rank for _, it in ow.iter_items(_lines(p))] == [5, 10, 20]
    assert p.read_text(encoding="utf-8").startswith(ow.HEADER)


def test_an_add_grows_the_file_by_exactly_one_line(tmp_path):
    p = _backlog(tmp_path, _item(10), _item(20))
    before = len(_lines(p))
    _add(p, 15)
    assert len(_lines(p)) == before + 1


def test_a_missing_raised_is_today_with_a_question_mark(tmp_path):
    p = _backlog(tmp_path, _item(10))
    out = _add(p, 20)
    assert out.line.startswith("- [ ] (2026-10-08?) [20] USER: w | size: 1")


def test_a_written_line_parses_back_to_what_was_given(tmp_path):
    p = _backlog(tmp_path)
    _add(p, 40, origin="FOUND", what="a thing", size="2 files", open_="why", next_="do it",
         raised="2026-09-30")
    assert ow.list_items(p) == [ow.Item(rank=40, raised="2026-09-30", state=ow.ItemState.OPEN,
                                        origin=ow.Origin.FOUND, what="a thing", size="2 files",
                                        open="why", next="do it", closed=None, due=None)]


def test_a_missing_file_is_created_with_the_header(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    _add(p, 10)
    text = p.read_text(encoding="utf-8")
    assert text.startswith(ow.HEADER) and text.endswith("\n")
    assert [it.rank for it in ow.list_items(p)] == [10]


@pytest.mark.parametrize("field,value", [
    ("what", "two\nlines"),
    ("what", ""),
    ("size", "1 | next: smuggled"),
    ("next_", "   "),
])
def test_a_malformed_field_is_refused_and_nothing_is_written(tmp_path, field, value):
    p = _backlog(tmp_path, _item(10))
    before = p.read_bytes()
    with pytest.raises(ow.MalformedField):
        _add(p, 20, **{field: value})
    assert p.read_bytes() == before


@pytest.mark.parametrize("kw", [{"origin": "ME"}, {"raised": "yesterday"},
                                {"raised": "2026-02-30"}, {"raised": "2026-10-08\n"},
                                {"raised": "\u0662026-10-08"}, {"origin": ["USER"]}])
def test_a_bad_origin_or_date_is_refused(tmp_path, kw):
    with pytest.raises(ow.MalformedField):
        _add(_backlog(tmp_path), 10, **kw)


@pytest.mark.parametrize("rank", [0, -10, "10", True, 2.5])
def test_a_rank_that_is_not_a_positive_integer_is_refused(tmp_path, rank):
    with pytest.raises(ow.MalformedField):
        _add(_backlog(tmp_path), rank)


def test_close_deletes_the_line_and_returns_it_with_the_reason(tmp_path):
    p = _backlog(tmp_path, _item(10), _item(20, what="keep me"))
    before = p.read_text(encoding="utf-8")
    out = ow.close_item(p, 10, "shipped in 8.6.0")
    assert type(out) is ow.Closed
    assert out.to_data() == {"rank": 10, "line": _item(10), "reason": "shipped in 8.6.0",
                             "deleted": True}
    after = p.read_text(encoding="utf-8")
    assert after == before.replace(_item(10) + "\n", "", 1)
    assert [it.rank for it in ow.list_items(p, state="all")] == [20]
    assert "closed:" not in after


def test_close_keeps_a_rank_free_once_its_line_is_gone(tmp_path):
    p = _backlog(tmp_path, _item(10), _item(20))
    ow.close_item(p, 10, "done")
    assert _add(p, 10).rank == 10       # nothing holds 10 any more


def test_the_new_file_header_says_a_solved_line_is_deleted():
    assert "deleted" in ow.HEADER and "The line stays" not in ow.HEADER
    assert "`- [x]`" not in ow.HEADER.split("```")[-1]


def test_close_refuses_unknown_closed_and_ambiguous_ranks(tmp_path):
    p = _backlog(tmp_path, _item(10, "x"), _item(20), _item(20))
    with pytest.raises(ow.UnknownRank):
        ow.close_item(p, 30, "r")
    with pytest.raises(ow.AlreadyClosed):
        ow.close_item(p, 10, "r")
    with pytest.raises(ow.AmbiguousRank):
        ow.close_item(p, 20, "r")


@pytest.mark.parametrize("raised", ["unknown", "2026-09-30?"])
def test_a_valid_raised_is_written_as_given(tmp_path, raised):
    p = _backlog(tmp_path, _item(10))
    out = _add(p, 20, raised=raised)
    assert out.line.startswith("- [ ] (%s) [20]" % raised)


def test_a_refusal_for_raised_with_newline_leaves_file_unchanged(tmp_path):
    p = _backlog(tmp_path, _item(10))
    before = p.read_bytes()
    with pytest.raises(ow.MalformedField):
        _add(p, 20, raised="2026-10-08\n")
    assert p.read_bytes() == before


def test_close_without_a_reason_is_refused(tmp_path):
    with pytest.raises(ow.MalformedField):
        ow.close_item(_backlog(tmp_path, _item(10)), 10, " ")


# Every character str.splitlines() treats as a line break, built with chr() so no escape is typed.
_BREAKS = [chr(c) for c in (0x0A, 0x0D, 0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)]


@pytest.mark.parametrize("brk", _BREAKS, ids=lambda b: "U+%04X" % ord(b))
def test_require_line_refuses_every_line_separator(brk):
    with pytest.raises(ow.MalformedField):
        ow.require_line("a" + brk + "b", "what")


@pytest.mark.parametrize("brk", _BREAKS, ids=lambda b: "U+%04X" % ord(b))
def test_add_item_refuses_a_separator_and_writes_nothing(tmp_path, brk):
    p = _backlog(tmp_path, _item(10))
    before = p.read_text(encoding="utf-8")
    inj = "real" + brk + "- [ ] (2026-01-01) [1] USER: injected item, top of the list"
    with pytest.raises(ow.MalformedField):
        ow.add_item(p, 50, "FOUND", inj, "1", "o", "n")
    assert p.read_text(encoding="utf-8") == before


def test_a_lone_surrogate_is_a_refusal_and_leaves_no_temp_file(tmp_path):
    _backlog(tmp_path, _item(10))
    with pytest.raises(ow.MalformedField):
        ow.add_item(tmp_path / "OPEN-WORK.md", 50, "FOUND", "bad" + chr(0xD800), "1", "o", "n")
    assert sorted(f.name for f in tmp_path.iterdir()) == ["OPEN-WORK.md"]


def test_a_failed_write_leaves_no_temp_file(tmp_path):
    # a directory squatting on the target makes os.replace fail after the temp file was written
    target = tmp_path / "sub"
    target.mkdir()
    (target / "keep").write_text("x", encoding="utf-8")
    with pytest.raises(OSError):
        ow._write(target, ["a", "b"])
    assert sorted(f.name for f in tmp_path.iterdir()) == ["sub"]


def test_a_rank_above_the_ceiling_is_refused(tmp_path):
    p = _backlog(tmp_path, _item(10))
    with pytest.raises(ow.MalformedField):
        ow.add_item(p, 1000000, "FOUND", "w", "1", "o", "n")
    assert ow.add_item(p, 999999, "FOUND", "w", "1", "o", "n").rank == 999999


def test_an_existing_empty_file_gets_the_header(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    p.write_text("", encoding="utf-8")
    ow.add_item(p, 10, "USER", "w", "1", "o", "n")
    assert p.read_text(encoding="utf-8").startswith(ow.HEADER)


def test_add_refuses_a_rank_another_lines_text_cites(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    _add(p, 20, what="same blocker as [170]")
    with pytest.raises(ow.RankTaken, match="held or cited"):
        _add(p, 170)
    assert [it.rank for it in ow.list_items(p)] == [20]


def _commit_in(repo, message):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", message],
                   check=True, env=env)


def test_add_refuses_a_rank_a_commit_message_cites(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    _commit_in(repo, "close [910]: the parser fix shipped")
    p = repo / "OPEN-WORK.md"
    _add(p, 20)
    with pytest.raises(ow.RankTaken, match="commit message.*free tens nearby: 900, 920"):
        _add(p, 910)
    assert [it.rank for it in ow.list_items(p)] == [20]
    _add(p, 920)                                  # a rank no message cites still goes in
    assert ow.history_cited_ranks(repo) == {910}


def test_history_outside_a_repo_takes_no_rank(tmp_path):
    assert ow.history_cited_ranks(tmp_path) == set()
    p = tmp_path / "OPEN-WORK.md"
    _add(p, 910)
    assert [it.rank for it in ow.list_items(p)] == [910]


def test_an_origin_with_a_parenthetical_is_still_that_origin(tmp_path):
    line = ('- [ ] (2026-12-02) [470] USER (04:59, answering [460]): "fix it" | size: 1 '
            '| open: o | next: n')
    item = ow.parse_line(line)
    assert item is not None and item.origin == ow.Origin.USER
    assert item.what == '(04:59, answering [460]) "fix it"'
    p = _backlog(tmp_path, line)
    with pytest.raises(ow.RankOrder, match="open USER item 470"):
        _add(p, 300, origin="FOUND")


def test_free_ten_suggestion_skips_a_cited_rank(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    _add(p, 20, what="see [30]")
    with pytest.raises(ow.RankTaken, match="10, 40"):
        _add(p, 20)


def test_add_refuses_a_found_item_above_an_open_user_item(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    _add(p, 40)
    _add(p, 60)
    with pytest.raises(ow.RankOrder, match="FOUND item above open USER item 60.*70"):
        _add(p, 35, origin="FOUND")
    assert [it.rank for it in ow.list_items(p)] == [40, 60]


def test_add_takes_a_found_item_below_every_open_user_item(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    _add(p, 40)
    assert _add(p, 70, origin="FOUND").rank == 70


def test_a_closed_user_line_does_not_hold_a_found_item_down(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    p.write_text("- [x] (2026-10-01) [90] USER: done\n", encoding="utf-8")
    assert _add(p, 50, origin="FOUND").rank == 50


def test_unranked_lines_reports_the_old_format_and_skips_items_fences_and_the_template(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    p.write_text("- [ ] (YYYY-MM-DD) [rank] ORIGIN: template\n"
                 "- [ ] (2026-10-01) USER: no rank here\n"
                 "- [ ] (2026-10-02) [10] USER: ranked\n"
                 "```\n- [ ] (2026-10-03) USER: fenced\n```\n"
                 "- [x] (2026-10-04) FOUND: closed, no rank\n", encoding="utf-8")
    assert ow.unranked_lines(p) == ["- [ ] (2026-10-01) USER: no rank here"]
    assert ow.unranked_lines(p, state="closed") == ["- [x] (2026-10-04) FOUND: closed, no rank"]
    assert len(ow.unranked_lines(p, state="all")) == 2
    assert ow.unranked_lines(tmp_path / "missing.md") == []


def test_enclosing_backlog_finds_the_nearest_above_and_never_the_own_directory(tmp_path):
    (tmp_path / "OPEN-WORK.md").write_text("x", encoding="utf-8")
    inner = tmp_path / "a" / "b"
    inner.mkdir(parents=True)
    (inner / "OPEN-WORK.md").write_text("own", encoding="utf-8")
    assert ow.enclosing_backlog(inner) == tmp_path / "OPEN-WORK.md"


def test_add_reports_a_typed_record_whose_data_is_the_backlog_add_wire(tmp_path):
    p = _backlog(tmp_path, _item(10))
    out = _add(p, 20, raised="2026-09-30")
    assert type(out) is ow.Added
    assert out.rank == 20
    assert out.to_data() == {"rank": 20, "line": "- [ ] (2026-09-30) [20] USER: w | size: 1 | "
                                                 "open: o | next: n"}
    assert list(out.to_data()) == ["rank", "line"]


def test_close_reports_its_keys_in_the_order_backlog_close_relays(tmp_path):
    p = _backlog(tmp_path, _item(10))
    assert list(ow.close_item(p, 10, "done").to_data()) == ["rank", "line", "reason", "deleted"]


# A ranked line written without its (date) prefix, by hand or by an older tool, is still an item:
# read as no item, its rank was "not found" for close and free for add, while the line stood there.
_DATELESS = "- [ ] [84] USER: a hand-written line | size: 1 | open: o | next: n"


def test_a_ranked_line_without_a_date_is_an_item_with_no_raised_date(tmp_path):
    p = _backlog(tmp_path, _item(10), _DATELESS)
    items = {it.rank: it for it in ow.list_items(p)}
    assert set(items) == {10, 84}
    assert items[84].raised == "" and items[84].origin == ow.Origin.USER
    assert items[84].what == "a hand-written line"
    assert ow.unranked_lines(p) == []


def test_close_deletes_a_ranked_line_without_a_date(tmp_path):
    p = _backlog(tmp_path, _item(10), _DATELESS)
    result = ow.close_item(p, 84, "solved")
    assert result.line == _DATELESS
    assert [it.rank for it in ow.list_items(p)] == [10]


def test_add_refuses_the_rank_a_line_without_a_date_holds(tmp_path):
    p = _backlog(tmp_path, _DATELESS)
    with pytest.raises(ow.BacklogError):
        _add(p, 84)


# --- an item is the item line plus its continuation lines --------------------------------------
# Measured 2026-11-21 over the tree's 102 OPEN-WORK.md files: 2576 indented continuation lines, 9
# sub-bullets and 21 unindented ("lazy") continuations follow item lines, some carrying the fields
# themselves. Read as one physical line, such an item listed empty size/open/next, a close left its
# continuation lines behind as orphans, and an add after it split it in two.

_WRAPPED_10 = ["- [ ] (2026-10-01) [10] USER: first item that wraps",
               "  onto a second line | size: 2 | open: waits on",
               "  the third line | next: do it"]
_WRAPPED_20 = ["- [ ] (2026-10-02) [20] FOUND: second item",
               "  - a sub-bullet that belongs to it",
               "| size: 1 | open: o | next: n"]


def test_fields_on_continuation_lines_belong_to_the_item(tmp_path):
    p = _backlog(tmp_path, *_WRAPPED_10, *_WRAPPED_20)
    first, second = ow.list_items(p)
    assert (first.what, first.size, first.open, first.next) == (
        "first item that wraps onto a second line", "2", "waits on the third line", "do it")
    assert second.what == "second item - a sub-bullet that belongs to it"
    assert (second.size, second.open, second.next) == ("1", "o", "n")


@pytest.mark.parametrize("ender", ["", "## A heading", "- [ ] (2026-10-03) [30] USER: next item",
                                   "- a plain list item", "```"])
def test_a_blank_line_heading_list_item_or_fence_ends_an_item(tmp_path, ender):
    p = _backlog(tmp_path, "- [ ] (2026-10-01) [10] USER: w | size: 1 | open: o | next: n",
                 ender, "  not part of item 10 | size: 9", "```" if ender == "```" else "")
    (item, *_rest) = ow.list_items(p)
    assert item.rank == 10 and item.size == "1" and "not part" not in (item.next or "")


def test_close_deletes_the_whole_item_and_nothing_else(tmp_path):
    p = _backlog(tmp_path, *_WRAPPED_10, *_WRAPPED_20)
    before = p.read_text(encoding="utf-8")
    out = ow.close_item(p, 10, "done")
    assert out.line == "\n".join(_WRAPPED_10)
    assert p.read_text(encoding="utf-8") == before.replace("\n".join(_WRAPPED_10) + "\n", "", 1)
    assert [it.rank for it in ow.list_items(p, state="all")] == [20]


def test_add_between_two_wrapped_items_goes_after_the_whole_first_one(tmp_path):
    p = _backlog(tmp_path, *_WRAPPED_10, *_WRAPPED_20)
    added = _add(p, 15)
    lines = _lines(p)
    at = lines.index(added.line)
    assert lines[at - len(_WRAPPED_10):at] == _WRAPPED_10
    assert lines[at + 1:at + 1 + len(_WRAPPED_20)] == _WRAPPED_20
    assert [it.rank for it in ow.list_items(p)] == [10, 15, 20]


def test_unranked_lines_report_the_whole_item(tmp_path):
    p = tmp_path / "OPEN-WORK.md"
    p.write_text("- [ ] (2026-10-01) USER: no rank here\n  wrapped | size: 1\n", encoding="utf-8")
    assert ow.unranked_lines(p) == ["- [ ] (2026-10-01) USER: no rank here wrapped | size: 1"]


def test_an_indented_ranked_checkbox_stays_an_item_of_its_own(tmp_path):
    # Before items spanned lines, a nested `  - [ ] ... [20] ...` line was an item; a sub-bullet
    # rule that swallowed it would make rank 20 vanish from every listing and from close.
    p = _backlog(tmp_path, "- [ ] (2026-10-01) [10] USER: parent | size: 1 | open: o | next: n",
                 "  - [ ] (2026-10-02) [20] FOUND: nested | size: 2 | open: o | next: n")
    assert [(it.rank, it.size) for it in ow.list_items(p)] == [(10, "1"), (20, "2")]


# The `due:` field: the instant before which a time-gated check cannot be done.

NOON = datetime.datetime(2026, 12, 23, 12, 0, tzinfo=datetime.timezone.utc)


def _due(rank, value, state=" "):
    return _item(rank, state) + " | due: " + value


def _notice(tmp_path, *lines, now=NOON):
    return ow.due_notice(ow.list_items(_backlog(tmp_path, *lines), state="all"), now)


@pytest.mark.parametrize("value", ["2026-12-24", "2026-12-24T09:30Z", "2026-12-24T09:30:15Z"])
def test_a_due_field_is_written_last_and_parses_back(tmp_path, value):
    p = _backlog(tmp_path)
    assert _add(p, 40, due=value).line.endswith(" | next: n | due: " + value)
    (item,) = ow.list_items(p)
    assert (item.due, item.next) == (value, "n")
    assert list(item.to_data())[-1] == "due" and item.to_data()["due"] == value


def test_an_item_without_a_due_field_says_none(tmp_path):
    p = _backlog(tmp_path)
    assert "due:" not in _add(p, 40).line
    assert ow.list_items(p)[0].to_data()["due"] is None


@pytest.mark.parametrize("value", [
    "tomorrow", "", "2026-02-30", "2026-12-24T25:00Z", "2026-12-24T09:30", "2026-12-24T09:30+01:00",
    "2026-12-24 09:30Z", "2026-12-24\n", "\u0662026-12-24", 20261224, True, ["2026-12-24"]])
def test_a_due_value_that_is_no_date_or_utc_instant_is_refused(tmp_path, value):
    p = _backlog(tmp_path, _item(10))
    before = p.read_bytes()
    with pytest.raises(ow.MalformedField, match="due"):
        _add(p, 20, due=value)
    assert p.read_bytes() == before


def test_the_notice_starts_at_the_instant_itself(tmp_path):
    line = _due(10, "2026-12-23T12:00Z")
    second = datetime.timedelta(seconds=1)
    assert _notice(tmp_path, line, now=NOON - second) == ""
    assert "[10] check due since 2026-12-23T12:00Z" in _notice(tmp_path, line, now=NOON)


def test_a_bare_date_is_due_from_the_start_of_that_day_where_the_reader_is(tmp_path):
    east = datetime.timezone(datetime.timedelta(hours=2))
    midnight = datetime.datetime(2026, 12, 24, 0, 0, tzinfo=east)      # still the 23rd in UTC
    line = _due(10, "2026-12-24")
    assert _notice(tmp_path, line, now=midnight - datetime.timedelta(seconds=1)) == ""
    assert "[10] check due since 2026-12-24" in _notice(tmp_path, line, now=midnight)


def test_the_notice_names_open_items_only_and_the_longest_overdue_first(tmp_path):
    text = _notice(tmp_path, _due(10, "2026-12-22T08:00Z"), _due(20, "2026-12-01"),
                   _due(30, "2026-12-02", state="x"), _due(40, "2027-01-01"), _item(50))
    assert text.index("[20]") < text.index("[10]")
    assert not any(rank in text for rank in ("[30]", "[40]", "[50]"))
    assert "\n" not in text


def test_the_notice_is_one_bounded_line_that_counts_the_rest(tmp_path):
    lines = [_due(rank, "2026-12-%02dT08:00Z" % rank) for rank in range(1, 21)]
    text = _notice(tmp_path, *lines)
    assert "[5] check due" in text and "[6]" not in text
    assert "15 more" in text and len(text.encode("utf-8")) < 400


def test_a_hand_written_due_value_nobody_can_read_is_named(tmp_path):
    # Read as "not due yet" it would never come up: the silent failure the field exists to stop.
    text = _notice(tmp_path, _due(10, "after the cooldown " + "x" * 500), _due(20, "2027-01-01"))
    assert "[10]" in text and "cannot be read" in text and "[20]" not in text
    assert len(text.encode("utf-8")) < 400


def test_the_header_explains_the_due_field():
    assert "due:" in ow.HEADER
