"""What the walk over a tree's levels costs, and which calls may make it.

On a network share each extra call per directory is a round trip: the walk asked isjunction, islink
and resolve() for every directory, about 7 directories a second, and an `add` of one fact walked the
whole tree twice - 14 minutes on a large share. The second walk ran after the fact was written, so a
caller with a timeout reported a failure for a write that had landed.
"""

import os
import sys
from pathlib import Path

import pytest

import memory_engine as E
import self_improve_signals as S
import session_start as SS
import uuid_store as us

META = Path(__file__).resolve().parents[2] / "skills" / "meta-self-improve"
if str(META) not in sys.path:
    sys.path.insert(0, str(META))
import reconcile_memory_index as R  # noqa: E402 - found through the path added above


@pytest.fixture
def tree(tmp_path):
    top = tmp_path / "top"
    (top / ".claude-memory" / "facts").mkdir(parents=True)
    (top / "CLAUDE.md").write_text("# top\n", encoding="utf-8")
    for name in ("a", "b"):
        (top / name).mkdir()
        (top / name / "CLAUDE.md").write_text("# level\n", encoding="utf-8")
    return top


@pytest.fixture
def walks(monkeypatch):
    """The start dir of every walk over the tree's levels."""
    seen, real = [], us.walk_levels
    monkeypatch.setattr(us, "walk_levels", lambda top, *a, **k: (seen.append(str(top)), real(top, *a, **k))[1])
    return seen


def _add(level, slug, body="Prose."):
    return E.upsert_entry(str(level), "Title " + slug, "When x, do y", body, "project", slug=slug)


# ---- which writes walk --------------------------------------------------------------------------

def test_an_update_at_the_owning_level_walks_nothing(tree, walks):
    _add(tree / "a", "project-one")
    walks.clear()
    _add(tree / "a", "project-one", "New prose.")
    assert walks == []


def test_a_new_fact_walks_once_for_another_owner(tree, walks):
    _add(tree / "a", "project-one")
    assert len(walks) == 1


def test_a_ref_to_a_stored_fact_needs_no_walk_and_no_warning(tree, walks, capsys):
    _add(tree / "b", "project-target")
    _add(tree / "a", "project-one")
    walks.clear()
    _add(tree / "a", "project-one", "See [[project-target]] and [[project_target]].")
    assert walks == []
    assert "wikilink" not in capsys.readouterr().err


def test_a_ref_to_no_fact_is_still_reported_with_the_closest_slug(tree, capsys):
    _add(tree / "b", "project-target")
    _add(tree / "a", "project-one", "See [[project-targett]].")
    assert "wikilink [[project-targett]] resolves to no slug in the tree (did you mean [[project-target]]?)" \
        in capsys.readouterr().err


def test_a_ref_to_a_line_without_a_body_file_is_found_by_the_walk(tree, capsys):
    """A pointer whose body is gone (or an old-format one) is still a slug of the tree."""
    _add(tree / "b", "project-target")
    us.body_path(tree, "project-target").unlink()
    _add(tree / "a", "project-one", "See [[project-target]].")
    assert "wikilink" not in capsys.readouterr().err


# ---- the limit on a best-effort search ----------------------------------------------------------

def test_a_new_fact_is_written_when_the_owner_search_runs_out_of_time(tree, monkeypatch, capsys):
    monkeypatch.setattr(E, "SEARCH_BUDGET_S", 0.0)
    _slug, created = _add(tree / "a", "project-one")
    assert created and us.body_path(tree, "project-one").is_file()
    err = capsys.readouterr().err
    assert "project-one" in err and "stopped after" in err


def test_a_search_that_finishes_says_nothing(tree, capsys):
    _add(tree / "a", "project-one")
    assert capsys.readouterr().err == ""


def test_the_owner_search_for_a_stored_body_has_no_limit(tree, monkeypatch):
    """Cut short it would answer "nobody owns it", and the add would take over another level's fact."""
    _add(tree / "b", "project-one")
    monkeypatch.setattr(E, "SEARCH_BUDGET_S", 0.0)
    with pytest.raises(E.SlugOwnedElsewhere):
        _add(tree / "a", "project-one")


# ---- the walk itself ----------------------------------------------------------------------------

def _count(monkeypatch, calls):
    for name in ("islink", "isjunction", "realpath", "lstat", "isdir"):
        if hasattr(os.path, name):
            real = getattr(os.path, name)
            monkeypatch.setattr(os.path, name, lambda p, *a, _r=real, _n=name, **k: (calls.append(_n), _r(p, *a, **k))[1])
    real_resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: (calls.append("resolve"), real_resolve(self, strict))[1])


@pytest.mark.parametrize("walk", [lambda top: E.curated_levels_under(str(top)),
                                  lambda top: R.find_decoy_anchors(str(top))], ids=["levels", "decoys"])
def test_a_walk_makes_no_extra_call_per_directory(tree, monkeypatch, walk):
    for i in range(40):
        (tree / "a" / ("d%d" % i)).mkdir()
    calls = []
    _count(monkeypatch, calls)
    walk(tree)
    assert len(calls) < 15, calls


def _link_dir(link, target):
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_the_walk_lists_a_linked_dir_and_never_enters_it(tree):
    _link_dir(tree / "a" / "loop", tree)
    roots = [root for root, _dirs, _files in us.walk_levels(tree)]
    assert sorted(roots) == sorted(str(p) for p in (tree, tree / "a", tree / "b"))


def test_the_walk_reports_a_dir_it_cannot_list(tmp_path):
    errors = []
    assert list(us.walk_levels(tmp_path / "absent", onerror=errors.append)) == []
    assert [e.filename for e in errors] == [str(tmp_path / "absent")]


# ---- the daily check at session start -----------------------------------------------------------

def _decoy(level):
    (level / ".claude-memory").mkdir()
    return level / ".claude-memory"


def test_the_session_start_check_names_a_decoy_on_the_way_up_without_a_walk(tree, monkeypatch):
    """The store between the project and the top is the one that hides bodies from this session."""
    deep = tree / "a" / "deep"
    deep.mkdir()
    decoy = _decoy(tree / "a")
    monkeypatch.setattr(SS, "_DECOY_WALK_BUDGET_S", 0.0)
    assert str(decoy) in SS.decoy_context(str(deep))


def test_a_check_cut_short_is_not_repeated_at_the_next_start(tree, monkeypatch):
    monkeypatch.setattr(SS, "_DECOY_WALK_BUDGET_S", 0.0)
    SS.decoy_context(str(tree / "a"))
    assert (S.audit_dir() / (S.proj_key(str(tree / "a")) + ".decoy-check.stamp")).exists()


def test_a_decoy_is_listed_once(tree):
    decoy = _decoy(tree / "a")
    assert SS.decoy_context(str(tree / "a")).count(str(decoy) + "\n") == 1
