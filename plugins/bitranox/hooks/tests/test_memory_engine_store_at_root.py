"""A store at the root of a Windows drive or share is the tree's anchor, and `add` never makes a
second store below one.

The resolver skipped every filesystem root, so a store at `X:\\` or `\\\\server\\share\\` was never
found: an `add` below it made a new store at the next CLAUDE.md down, exit 0, and that store then hid
the real one. `/`, HOME and the temp dir stay barred.

A `subst` drive is a real drive root, but `Path.resolve()` turns it into the folder behind it, so the
resolved share root (what a mapped network drive resolves to) is tested over a faked file system.
"""

import os
import string
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

import memory_engine as E
import self_improve_signals as S
import uuid_store as us

WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="Path is a WindowsPath only on Windows")
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="Path is a PosixPath only on POSIX")


def _fake_fs(monkeypatch, files=(), dirs=()):
    """Answer every is-file and is-dir question from these two sets, touching no disk or network."""
    files, dirs = {str(f) for f in files}, {str(d) for d in dirs}
    monkeypatch.setattr(os.path, "isfile", lambda p: os.fspath(p) in files)
    monkeypatch.setattr(os.path, "isdir", lambda p: os.fspath(p) in dirs)
    monkeypatch.setattr(os.path, "realpath", lambda p, **_kw: os.fspath(p))
    monkeypatch.setattr(Path, "is_file", lambda self, **_kw: str(self) in files)
    monkeypatch.setattr(Path, "is_dir", lambda self, **_kw: str(self) in dirs)
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: Path(os.path.abspath(self)))


def _root_with(root, *, md=True, store=True):
    return ([root / "CLAUDE.md"] if md else [], [root / ".claude-memory"] if store else [])


# ---- the rule itself, on every OS ---------------------------------------------------------------

@pytest.mark.parametrize("root", ["X:\\", "\\\\server\\share\\"])
def test_a_windows_root_with_claude_md_and_store_is_not_barred(monkeypatch, root):
    root = PureWindowsPath(root)
    files, dirs = _root_with(root)
    _fake_fs(monkeypatch, files, dirs)
    assert S.is_barred_root(root) is False


@pytest.mark.parametrize("root", ["X:\\", "\\\\server\\share\\"])
@pytest.mark.parametrize("have", [{"md": True, "store": False}, {"md": False, "store": True},
                                  {"md": False, "store": False}])
def test_a_windows_root_missing_either_half_stays_barred(monkeypatch, root, have):
    root = PureWindowsPath(root)
    files, dirs = _root_with(root, **have)
    _fake_fs(monkeypatch, files, dirs)
    assert S.is_barred_root(root) is True


def test_the_posix_root_is_barred_whatever_it_holds(monkeypatch):
    files, dirs = _root_with(PurePosixPath("/"))
    _fake_fs(monkeypatch, files, dirs)
    assert S.is_barred_root(PurePosixPath("/")) is True


def test_a_dir_that_is_no_root_is_not_barred_by_this_rule(monkeypatch):
    _fake_fs(monkeypatch)
    assert S.is_barred_root(PureWindowsPath("X:\\work")) is False
    assert S.is_barred_root(PurePosixPath("/work")) is False


def test_a_root_that_is_home_stays_barred_under_its_resolved_name(monkeypatch):
    """A home on a mapped drive: HOME says `H:\\`, `resolve()` says `\\\\server\\home\\`."""
    share = PureWindowsPath("\\\\server\\home\\")
    files, dirs = _root_with(share)
    _fake_fs(monkeypatch, files, dirs)
    monkeypatch.setattr(S, "excluded_anchor_dirs", lambda: {PureWindowsPath("H:\\")})
    monkeypatch.setattr(os.path, "realpath",
                        lambda p, **_kw: os.fspath(p).replace("H:\\", "\\\\server\\home\\"))
    assert S.is_barred_root(share) is True


# ---- every reader of the rule -------------------------------------------------------------------

@WINDOWS_ONLY
@pytest.mark.parametrize("root", ["X:\\", "\\\\server\\share\\"])
def test_every_reader_takes_the_windows_root_as_the_tree_top(monkeypatch, root):
    root = Path(root)
    proj = root / "area" / "proj"
    files, dirs = _root_with(root)
    _fake_fs(monkeypatch, [*files, proj / "CLAUDE.md"], [*dirs, proj, root])
    assert S.resolve_anchor(str(proj)) == root
    assert S.resolve_anchor(str(root)) == root
    assert S.altitude_chain(str(proj)) == [proj, root / "area", root]
    assert S.altitude_chain(str(root)) == [root]
    assert S.nearest_level(str(root)) == str(root)
    assert E._is_excluded_level(str(root)) is False


@WINDOWS_ONLY
def test_a_stray_claude_md_at_a_windows_root_is_no_bootstrap_anchor(monkeypatch):
    root = Path("X:\\")
    proj = root / "proj"
    _fake_fs(monkeypatch, [root / "CLAUDE.md", proj / "CLAUDE.md"], [proj, root])
    assert S.resolve_anchor(str(proj)) == proj
    assert S.altitude_chain(str(root)) == []
    assert S.nearest_level(str(root)) is None
    assert E._is_excluded_level(str(root)) is True


@POSIX_ONLY
def test_every_reader_still_refuses_the_posix_root(monkeypatch):
    root = Path("/")
    proj = root / "area" / "proj"
    files, dirs = _root_with(root)
    _fake_fs(monkeypatch, [*files, proj / "CLAUDE.md"], [*dirs, proj, root])
    assert S.resolve_anchor(str(proj)) == proj
    assert S.resolve_anchor("/") is None
    assert S.altitude_chain("/") == []
    assert S.nearest_level("/") is None
    assert E._is_excluded_level("/") is True


@pytest.fixture
def subst_root(tmp_path):
    """A real drive root over a temp folder, always unmapped again."""
    free = [c for c in reversed(string.ascii_uppercase[3:]) if not os.path.exists(c + ":\\")]
    for letter in free:
        drive = letter + ":"
        if subprocess.run(["subst", drive, str(tmp_path)], capture_output=True).returncode == 0:
            break
    else:
        pytest.skip("no drive letter could be mapped")
    try:
        yield Path(drive + "\\")
    finally:
        subprocess.run(["subst", drive, "/D"], capture_output=True, check=True)


@WINDOWS_ONLY
def test_add_below_a_store_at_a_drive_root_writes_into_that_store(subst_root):
    (subst_root / "CLAUDE.md").write_text("# top\n", encoding="utf-8")
    (subst_root / ".claude-memory" / "facts").mkdir(parents=True)
    work = subst_root / "work"
    work.mkdir()
    (work / "CLAUDE.md").write_text("# work\n", encoding="utf-8")
    slug, created = E.upsert_entry(str(work), "A fact", "When x, do y", "Prose.", "project")
    assert created
    assert (subst_root / ".claude-memory" / "facts" / (slug + ".md")).is_file()
    assert not (work / ".claude-memory").exists()


# ---- no second store below an existing one ------------------------------------------------------

@pytest.fixture
def headless(tmp_path):
    """A store whose dir has no CLAUDE.md beside it, and a project below that has one."""
    (tmp_path / "top" / ".claude-memory" / "facts").mkdir(parents=True)
    proj = tmp_path / "top" / "proj"
    proj.mkdir()
    (proj / "CLAUDE.md").write_text("# proj\n", encoding="utf-8")
    return tmp_path / "top", proj


def _tree_files(top):
    return sorted(str(p.relative_to(top)) for p in top.glob("*/*")) + sorted(p.name for p in top.iterdir())


def _assert_names_both(text, top, proj):
    assert str(top / ".claude-memory") in text
    assert str(proj) in text
    assert "CLAUDE.md" in text


def test_add_refuses_a_second_store_below_an_existing_one(headless):
    top, proj = headless
    before = _tree_files(top)
    with pytest.raises(E.StoreAbove) as info:
        E.upsert_entry(str(proj), "A fact", "When x, do y", "Prose.", "project")
    _assert_names_both(str(info.value), top, proj)
    assert _tree_files(top) == before


def test_the_cli_reports_that_refusal_with_exit_2(headless, capsys):
    top, proj = headless
    rc = E.main(["add", "--proj", str(proj), "--title", "A fact", "--hook", "When x, do y",
                 "--body", "Prose.", "--type", "project"])
    assert rc == 2
    out = capsys.readouterr().out
    assert out.startswith("! refused: ")
    _assert_names_both(out, top, proj)


def test_scaffold_and_the_topic_list_refuse_it_too(headless):
    top, proj = headless
    before = _tree_files(top)
    with pytest.raises(E.StoreAbove):
        E.scaffold(str(proj))
    with pytest.raises(E.StoreAbove):
        E.set_topic_list(str(proj), {"python": "Python code"}, "test")
    assert _tree_files(top) == before


def test_relocate_refuses_a_target_below_a_store_it_cannot_reach(headless, tmp_path):
    top, proj = headless
    src = tmp_path / "src"
    (src / ".claude-memory" / "facts").mkdir(parents=True)
    (src / "CLAUDE.md").write_text("# src\n", encoding="utf-8")
    slug, _created = E.upsert_entry(str(src), "A fact", "When x, do y", "Prose.", "project")
    before = _tree_files(top)
    rep = E.relocate_entry(str(src), str(proj), slug)
    assert rep.refused and not rep.relocated
    _assert_names_both(rep.refused, top, proj)
    assert _tree_files(top) == before
    assert us.body_path(src, slug).is_file()


def test_ensure_all_trees_reports_that_tree_and_still_does_the_others(headless, tmp_path):
    top, proj = headless
    other = tmp_path / "other"
    other.mkdir()
    (other / "CLAUDE.md").write_text("# other\n", encoding="utf-8")
    report = E.ensure_all_trees([str(top), str(other)], apply=True)
    by_top = {Path(t.top): t for t in report.trees}
    assert by_top[proj].status != E.TreeStatus.OK
    _assert_names_both(by_top[proj].why, top, proj)
    assert not (proj / ".claude-memory").exists()
    assert (other / ".claude-memory").is_dir()


def test_a_store_in_home_does_not_stop_a_project_below_it(tmp_path, monkeypatch):
    """HOME is never an anchor, so a store lying there is nobody's, and refusing would stop every
    project under it."""
    home = tmp_path / "home"
    (home / ".claude-memory").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    proj = home / "proj"
    proj.mkdir()
    (proj / "CLAUDE.md").write_text("# proj\n", encoding="utf-8")
    E.upsert_entry(str(proj), "A fact", "When x, do y", "Prose.", "project")
    assert (proj / ".claude-memory" / "facts").is_dir()


# ---- LF on every OS -----------------------------------------------------------------------------

def test_every_file_an_add_and_a_rename_write_has_lf_line_ends(tmp_path):
    (tmp_path / "CLAUDE.md").write_bytes(b"# top\n")
    (tmp_path / ".claude-memory" / "facts").mkdir(parents=True)
    proj = tmp_path / "proj"
    proj.mkdir()
    E.scaffold(str(proj))
    (proj / "CLAUDE.md").write_bytes(b"# proj\n")
    slug, _created = E.upsert_entry(str(proj), "A fact", "When x, do y", "One.\r\n\r\nTwo.\r\n", "project")
    assert not E.rename_entry(str(proj), slug, "project-renamed").refused
    written = [p for p in tmp_path.rglob("*.md") if p.is_file()]
    assert {p.name for p in written} >= {"CLAUDE.local.md", "project-renamed.md"}
    assert [str(p) for p in written if b"\r" in p.read_bytes()] == []


def test_the_claude_md_marker_has_lf_line_ends(tmp_path):
    (tmp_path / "CLAUDE.md").write_bytes(b"# top\n")
    gap = tmp_path / "gap"
    gap.mkdir()
    assert E._ensure_claude_md(str(gap))
    data = (gap / "CLAUDE.md").read_bytes()
    assert b"\n" in data and b"\r" not in data


def test_a_file_with_crlf_and_the_same_text_is_left_alone(tmp_path):
    f = tmp_path / "x.md"
    f.write_bytes(b"a\r\nb\r\n")
    assert us.write_if_changed(f, "a\nb\n") is False
    assert f.read_bytes() == b"a\r\nb\r\n"
