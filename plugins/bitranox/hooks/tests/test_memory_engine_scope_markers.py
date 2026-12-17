"""set-scope refuses descriptor text that carries the pointer block's own marker lines:
written back, they nest a second block inside the first while the verb reports success.
All content ASCII.
"""

import memory_engine as E
import pytest
import uuid_store as us


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    return h


def _level(tmp_path):
    anchor = tmp_path / "tree"
    anchor.mkdir()
    (anchor / "CLAUDE.md").write_text("x\n", encoding="utf-8")
    (anchor / us.STORE_DIRNAME).mkdir()
    assert E.main(["set-scope", "--proj", str(anchor), "--scope", "WHAT: the top"]) == 0
    return anchor


def _block_count(path):
    text = path.read_text(encoding="utf-8")
    return text.count(us.INDEX_BEGIN), text.count(E.SCOPE_BEGIN)


@pytest.mark.parametrize("marker", [us.INDEX_BEGIN, E.SCOPE_BEGIN, E.SCOPE_END, us.INDEX_END])
def test_a_scope_holding_a_marker_line_is_refused_and_named(tmp_path, capsys, marker):
    anchor = _level(tmp_path)
    local = anchor / "CLAUDE.local.md"
    before = local.read_text(encoding="utf-8")
    scope = "%s\nWHAT: the top, rewritten\n" % marker
    assert E.main(["set-scope", "--proj", str(anchor), "--scope", scope]) == 2
    out = capsys.readouterr().out
    assert "! refused:" in out and marker in out
    assert local.read_text(encoding="utf-8") == before


def test_a_scope_copied_from_the_file_head_leaves_one_block(tmp_path, capsys):
    # The measured shape: the descriptor built from the file's text up to "# Memory index".
    anchor = _level(tmp_path)
    local = anchor / "CLAUDE.local.md"
    head = local.read_text(encoding="utf-8").split("# Memory index")[0].replace("top", "summit")
    assert E.main(["set-scope", "--proj", str(anchor), "--scope", head]) == 2
    assert _block_count(local) == (1, 1)
    assert "WHAT: the top" in local.read_text(encoding="utf-8")


def test_a_plain_descriptor_still_updates(tmp_path):
    anchor = _level(tmp_path)
    assert E.main(["set-scope", "--proj", str(anchor), "--scope", "WHAT: the summit"]) == 0
    local = anchor / "CLAUDE.local.md"
    assert "WHAT: the summit" in local.read_text(encoding="utf-8")
    assert _block_count(local) == (1, 1)
