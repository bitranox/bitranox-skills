"""Tests for lazy_load.py: patterns compiled and modules imported at their first use."""

import copy
import importlib
import pickle
import re
import sys
import threading

import pytest

import lazy_load as LL


@pytest.fixture
def compiled(monkeypatch):
    """The sources handed to re.compile while the test runs, in order."""
    seen: list[str] = []
    real = re.compile

    def record(source, flags=0):
        seen.append(source)
        return real(source, flags)

    monkeypatch.setattr(LL.re, "compile", record)
    return seen


@pytest.fixture
def module_on_disk(tmp_path, monkeypatch):
    """A module no other test imports, on sys.path, removed again afterwards."""
    (tmp_path / "bx_lazy_probe.py").write_text("VALUE = 7\nclass Oops(Exception):\n    pass\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    yield "bx_lazy_probe"
    sys.modules.pop("bx_lazy_probe", None)


def test_a_pattern_is_not_compiled_until_it_is_used_and_then_only_once(compiled):
    pattern = LL.lazy_re(r"b(\d+)")
    assert compiled == []
    assert pattern.search("ab12").group(1) == "12"
    assert pattern.sub("-", "b1 b2") == "- -"
    assert compiled == [r"b(\d+)"]


@pytest.mark.parametrize("name, args", [
    ("search", ("xAbc",)), ("match", ("abc",)), ("fullmatch", ("ABC",)), ("findall", ("abc ABC",)),
    ("split", ("1abc2",)), ("sub", ("-", "1abc2")), ("subn", ("-", "1abc2")), ("finditer", ("abc abc",)),
])
def test_every_method_answers_as_the_eager_pattern_does(name, args):
    def shown(value):
        if hasattr(value, "span"):
            return value.span()
        return [shown(v) for v in value] if name == "finditer" and not isinstance(value, tuple) else value

    eager, lazy = re.compile("abc", re.IGNORECASE), LL.lazy_re("abc", re.IGNORECASE)
    assert shown(getattr(lazy, name)(*args)) == shown(getattr(eager, name)(*args))


@pytest.mark.parametrize("source", ["(?P<n>a)(b)", b"(a)"])
def test_the_data_attributes_match_the_eager_pattern(source):
    eager, lazy = re.compile(source, re.MULTILINE), LL.lazy_re(source, re.MULTILINE)
    assert (lazy.pattern, lazy.flags, lazy.groups, dict(lazy.groupindex)) == (
        eager.pattern, eager.flags, eager.groups, dict(eager.groupindex))


def test_reading_the_source_compiles_nothing(compiled):
    assert LL.lazy_re("a+").pattern == "a+"
    assert "a+" in repr(LL.lazy_re("a+"))
    assert compiled == []


def test_after_the_first_use_the_pattern_answers_without_the_lazy_step(monkeypatch):
    pattern = LL.lazy_re("a")
    pattern.search("a")
    monkeypatch.setattr(LL.LazyPattern, "__getattr__", lambda *_a: pytest.fail("resolved again"))
    assert pattern.match("a") and pattern.sub("b", "a") == "b"


def test_an_unknown_attribute_is_refused_and_compiles_nothing(compiled):
    pattern = LL.lazy_re("a")
    for name in ("serach", "__wrapped__", "__fspath__"):
        with pytest.raises(AttributeError, match=name):
            getattr(pattern, name)
    assert "a" not in compiled  # `raises(match=...)` compiles the names themselves


def test_a_bad_pattern_fails_at_its_use_with_the_error_of_re():
    pattern = LL.lazy_re("(")
    with pytest.raises(re.error):
        pattern.search("x")


def test_a_pattern_survives_copy_and_pickle():
    pattern = LL.lazy_re("a(b)", re.IGNORECASE)
    pattern.search("ab")
    for twin in (copy.copy(pattern), copy.deepcopy(pattern), pickle.loads(pickle.dumps(pattern))):
        assert twin.search("xAB").group(1) == "B"


def test_threads_meeting_an_unused_pattern_all_get_an_answer():
    for _ in range(50):
        pattern, start, answers = LL.lazy_re("a+b"), threading.Barrier(8), []

        def ask(p=pattern, gate=start, out=answers):
            gate.wait()
            out.append(p.search("xaab").group())

        threads = [threading.Thread(target=ask) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert answers == ["aab"] * 8


def test_a_module_is_not_imported_until_an_attribute_is_read(module_on_disk):
    probe = LL.lazy_module(module_on_disk)
    assert module_on_disk not in sys.modules
    assert probe.VALUE == 7
    assert module_on_disk in sys.modules


def test_a_missing_attribute_of_a_module_raises_the_modules_own_error(module_on_disk):
    with pytest.raises(AttributeError, match="bx_lazy_probe.*nothing_here"):
        LL.lazy_module(module_on_disk).nothing_here


def test_dunder_probes_do_not_import_the_module(module_on_disk):
    probe = LL.lazy_module(module_on_disk)
    assert not hasattr(probe, "__wrapped__")
    assert module_on_disk in repr(probe)
    assert module_on_disk not in sys.modules


def test_setting_and_deleting_reach_the_real_module(module_on_disk):
    probe = LL.lazy_module(module_on_disk)
    probe.VALUE = 8
    assert sys.modules[module_on_disk].VALUE == 8
    del probe.VALUE
    assert not hasattr(sys.modules[module_on_disk], "VALUE")


def test_a_module_patched_after_the_first_use_is_seen(module_on_disk, monkeypatch):
    probe = LL.lazy_module(module_on_disk)
    assert probe.VALUE == 7
    monkeypatch.setattr(sys.modules[module_on_disk], "VALUE", 9)
    assert probe.VALUE == 9


def test_an_exception_class_of_a_lazy_module_can_be_caught(module_on_disk):
    probe = LL.lazy_module(module_on_disk)
    with pytest.raises(probe.Oops):
        raise sys.modules[module_on_disk].Oops


def test_named_submodules_are_imported_with_their_package():
    urllib = LL.lazy_module("urllib", "urllib.request", "urllib.error")
    assert urllib.error.HTTPError and urllib.request.Request


def test_a_submodule_nobody_named_is_not_promised(tmp_path, monkeypatch):
    package = tmp_path / "bx_lazy_pkg"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "part.py").write_text("X = 1\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    try:
        with pytest.raises(AttributeError):
            LL.lazy_module("bx_lazy_pkg").part
        assert LL.lazy_module("bx_lazy_pkg", "bx_lazy_pkg.part").part.X == 1
    finally:
        for name in ("bx_lazy_pkg", "bx_lazy_pkg.part"):
            sys.modules.pop(name, None)


def test_a_module_that_does_not_exist_fails_at_its_use():
    missing = LL.lazy_module("bx_no_such_module")
    with pytest.raises(ModuleNotFoundError):
        missing.anything
