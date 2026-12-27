"""Tests for conflict_resolve's `auto` rules, its diff3 re-render and its parse check. ASCII only.

The conflicts come from a real `git merge` in a throwaway repo, so the hunks are the ones git
writes. Every refusal also asserts that the file's bytes are unchanged.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import _conflict_auto as A
import _conflict_io as IO

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "conflict_resolve.py"
HEAD = "def head():\n    return 0\n\n\n"
TAIL = "def tail():\n    return 9\n"
needs_rustfmt = pytest.mark.skipif(shutil.which("rustfmt") is None, reason="needs rustfmt")


def _git(repo, *args, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, LC_ALL="C")
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false"]
    return subprocess.run(["git", *ident, "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, check=check)


def _conflict(tmp_path, base, ours, theirs, name="m.py", style="merge", attributes=""):
    """A repo whose merge of `theirs` into `ours` left `name` conflicted; no `base`: both add it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "core.autocrlf", "false")
    f = repo / name
    f.parent.mkdir(parents=True, exist_ok=True)
    if attributes:
        (repo / ".gitattributes").write_text(attributes)
    if base is not None:
        f.write_bytes(base.encode())
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base", "--allow-empty")
    _git(repo, "checkout", "-qb", "other")
    f.write_bytes(theirs.encode())
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "theirs")
    _git(repo, "checkout", "-q", "main")
    f.write_bytes(ours.encode())
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "ours")
    _git(repo, "-c", "merge.conflictStyle=" + style, "merge", "-q", "other", check=False)
    assert b"<<<<<<<" in f.read_bytes(), "the fixture must produce a real conflict"
    return f


def _run(*args, env=None):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env)


def _auto(f, *extra, rule="auto", env=None):
    proc = _run(f, "--all", rule, "--json", *extra, env=env)
    return proc.returncode, json.loads(proc.stdout), proc.stderr


def _refused(f, *extra, rule="auto", env=None):
    before = f.read_bytes()
    code, out, err = _auto(f, *extra, rule=rule, env=env)
    assert code == 2 and out["data"]["refused"] is True, out
    assert f.read_bytes() == before
    return err


def _fn(name, value):
    return "def %s():\n    return %s\n\n\n" % (name, value)


# --- shapes ------------------------------------------------------------------------------------

@pytest.mark.parametrize("rule,expected", [
    ("auto", HEAD + _fn("mine", "(1, 2)") + _fn("yours", "[3]") + TAIL),
    ("auto-theirs-first", HEAD + _fn("yours", "[3]") + _fn("mine", "(1, 2)") + TAIL),
])
def test_two_independent_additions_are_both_kept_in_the_order_the_rule_names(tmp_path, rule, expected):
    f = _conflict(tmp_path, HEAD + TAIL, HEAD + _fn("mine", "(1, 2)") + TAIL,
                  HEAD + _fn("yours", "[3]") + TAIL, style="diff3")
    code, out, _err = _auto(f, rule=rule)
    assert code == 0, out
    # git may end a hunk inside the blank lines, so compare the code, not the spacing.
    assert [x for x in f.read_text().splitlines() if x] == [x for x in expected.splitlines() if x]
    assert out["data"]["hunks"][0]["shape"] == "add-add" and out["data"]["parse"] == "ok"


def test_the_side_that_holds_the_other_in_order_wins(tmp_path):
    want = "import a\nimport b\nimport c\nimport d\nimport z\n"
    f = _conflict(tmp_path, "import a\nimport z\n", "import a\nimport c\nimport z\n", want, style="diff3")
    code, out, _err = _auto(f)
    assert code == 0 and f.read_text() == want
    assert out["data"]["hunks"][0]["shape"] == "subset"


def test_edits_of_different_base_lines_are_refused(tmp_path):
    f = _conflict(tmp_path, "a = 1\nb = 1\n", "a = 2\nb = 1\n", "a = 1\nb = 3\n", style="diff3")
    assert "both sides changed the base lines" in _refused(f)


@pytest.mark.parametrize("ours_key,theirs_key,refused", [("q", "q", True), ("q", "r", False)])
def test_one_name_added_in_two_hunks_is_refused(tmp_path, ours_key, theirs_key, refused):
    middle = "".join("%s: 1\n" % c for c in "bdefghij")
    f = _conflict(tmp_path, "a: 1\n" + middle + "y: 1\n",
                  "a: 1\n%s: 1\n" % ours_key + middle + "y: 1\nu: 1\n",
                  "a: 1\ns: 1\n" + middle + "y: 1\n%s: 2\n" % theirs_key, name="a.yml", style="diff3")
    if refused:
        err = _refused(f)
        assert "hunk 1" in err and "hunk 2" in err and "each side adds 'q'" in err
    else:
        assert _auto(f)[0] == 0


@pytest.mark.parametrize("name,indent,entry", [("a.yml", "  ", "q: %s"), ("a.md", "", "- **q**: %s")])
def test_one_name_in_two_places_that_hold_their_own_names_is_kept(tmp_path, name, indent, entry):
    def text(first, second):
        middle = "".join("%s: 1\n\n" % c for c in "bdefghij")
        return "a:\n%s%s\n" % (first, middle) + "y:\n%s\nz: 1\n" % second
    own, other = indent + entry + "\n", indent + entry.replace("q", "r") + "\n"
    f = _conflict(tmp_path, text("", ""), text(own % 1, other % 1), text(other % 2, own % 2), name=name, style="diff3")
    code, out, err = _auto(f)
    assert code == 0 and len(out["data"]["hunks"]) == 2, err
    assert f.read_text() == text(own % 1 + other % 2, other % 1 + own % 2)


def test_a_lock_file_is_read_as_data(tmp_path):
    f = _conflict(tmp_path, "[x]\nz = 1\n", "[x]\na = 1\nz = 1\n", "[x]\nb = 1\nz = 1\n", name="uv.lock", style="diff3")
    assert _auto(f)[0] == 0 and f.read_text() == "[x]\na = 1\nb = 1\nz = 1\n"


@pytest.mark.parametrize("name", ["a.cjs", "a.mts", "a.cts"])
def test_a_module_suffix_is_read_as_javascript(tmp_path, name):
    f = _conflict(tmp_path, "x = {\n};\n", "x = {\n  a: 1\n};\n", "x = {\n  b: 2\n};\n", name=name, style="diff3")
    assert "with no comma after it" in _refused(f)


@pytest.mark.parametrize("name", ["a.css", "a.sql", "a.vue"])
def test_a_file_type_without_rules_is_refused(tmp_path, name):
    f = _conflict(tmp_path, "x\ny\n", "x\na: 1;\ny\n", "x\nb: 2;\ny\n", name=name, style="diff3")
    assert "in this file type is not known" in _refused(f)


def test_both_sides_rewriting_one_line_is_refused(tmp_path):
    f = _conflict(tmp_path, "v = 1\n", "v = 2\n", "v = 3\n", style="diff3")
    assert "hunk 1" in _refused(f)


def test_every_hunk_auto_cannot_place_is_named_and_none_is_written(tmp_path):
    def text(a, extra, b):
        return "v = %s\n" % a + HEAD + extra + TAIL + "\n\nw = %s\n" % b
    f = _conflict(tmp_path, text(1, "", 1), text(2, _fn("mine", 1), 2), text(3, _fn("yours", 2), 3),
                  style="diff3")
    err = _refused(f)
    assert "hunk 1" in err and "hunk 3" in err and "hunk 2" not in err


def test_an_explicit_rule_covers_the_hunk_auto_refuses(tmp_path):
    f = _conflict(tmp_path, "v = 1\n" + HEAD + TAIL, "v = 2\n" + HEAD + _fn("mine", 1) + TAIL,
                  "v = 3\n" + HEAD + _fn("yours", 2) + TAIL, style="diff3")
    code, _out, err = _auto(f, "--hunk", "1=theirs")
    assert code == 0, err
    text = f.read_text()
    assert text.startswith("v = 3\n") and "def mine" in text and "def yours" in text


J = A.judge


@pytest.mark.parametrize("ours,base,theirs,lang", [
    pytest.param(["def f():\n", "    a()\n"], [], ["def f(x):\n", "    b()\n"], "py", id="same-function"),
    pytest.param(["import a\n", "import b\n"], [], ["import a\n", "import c\n"], "py", id="shared-import"),
    pytest.param(["LIMIT = 1\n"], [], ["LIMIT = 2\n"], "py", id="same-constant"),
    pytest.param(['key = "a"\n'], [], ['key = "b"\n'], "", id="same-key"),
    pytest.param(["### Fixed\n", "- a\n"], [], ["### Fixed\n", "- b\n"], "md", id="same-heading"),
    pytest.param(["pub fn f() {}\n"], [], ["fn f(x: u8) {}\n"], "rs", id="same-rust-fn"),
    pytest.param(["#define A  (1u << 4)\n"], [], ["#define B (1u << 4)\n"], "", id="same-flag-value"),
    pytest.param(["    Red = 3,\n"], [], ["    Blue = 3,\n"], "rs", id="same-enum-number"),
    pytest.param(["#define A 1\n"], [], ["#define A 2\n"], "", id="same-macro"),
    pytest.param(["    a()\n", "def f():\n"], [], ["    b()\n", "def g():\n"], "py", id="cut-mid-function"),
    pytest.param(["    def m(self):\n", "        pass\n"], [], ["def g():\n", "    pass\n"], "py",
                 id="different-depth"),
    pytest.param(["foo(\n", "1,\n"], [], ["bar()\n"], "", id="unbalanced"),
    pytest.param(["a()\n", "a()\n"], [], ["a()\n", "b()\n"], "py", id="repeated-line-is-not-a-subset"),
    pytest.param(["b\n", "a\n"], [], ["a\n", "x\n", "b\n"], "", id="other-order-is-not-a-subset"),
    pytest.param(["n1\n", "x\n"], ["x\n"], ["n2\n", "x\n"], "", id="two-insertions-at-one-point"),
    pytest.param(['if q:\n', '    x()\n'], [], ['else:\n', '    y()\n'], 'py', id='else-after-if'),
    pytest.param(['except F:\n', '    y()\n'], [], ['finally:\n', '    z()\n'], 'py', id='finally-after-except'),
    pytest.param(['@cache\n'], [], ['def g():\n', '    return 2\n'], 'py', id='trailing-decorator'),
    pytest.param(['#[cfg(windows)]\n'], [], ['fn g() {}\n'], 'rs', id='trailing-attribute'),
    pytest.param(['# about the next one\n'], [], ['x = 1\n'], 'py', id='trailing-comment'),
    pytest.param(['[q]\n', 'x = 1\n'], [], ['version = 2\n'], '', id='section-against-key'),
    pytest.param(['## New\n', '\n', 'text\n'], [], ['- b\n'], 'md', id='heading-against-bullet'),
    pytest.param(['### A\n', '- a\n', '## B\n', '- b\n'], [], ['### C\n', '- c\n'], 'md', id='section-closed-early'),
    pytest.param(['## A\n', '- a\n'], [], ['### C\n', '- c\n'], 'md', id='different-heading-levels'),
    pytest.param(['    return 1\n'], [], ['    return 2\n'], 'py', id='second-return'),
    pytest.param(["c['t'] = 5\n"], [], ["c['t'] = 9\n"], 'py', id='subscript'),
    pytest.param(['int foo(int x) {\n', '  return 1;\n', '}\n'], [], ['int foo(long x) {\n', '  return 2;\n', '}\n'], 'c', id='c-overload'),
    pytest.param(['func Foo(x int) {\n', '}\n'], [], ['func Foo(x int64) {\n', '}\n'], 'c', id='go-overload'),
    pytest.param(['go();\n'], [], ['#ifdef DEBUG\n', 'go();\n', '#endif\n'], 'c', id='call-under-ifdef'),
    pytest.param(['go();\n'], [], ["/*\n", "go();\n", "*/\n"], 'c', id='call-in-comment'),
    pytest.param(['x = 1\n'], [], ['return y\n', 'x = 1\n'], 'py', id='return-before-shared'),
    pytest.param(['a = 5\n'], [], ['b = a * 2\n'], 'py', id='unused-beside-used'),
    pytest.param(['def f():\n', '    pass\n'], [], ['def g():\n', '    f()\n'], 'py', id='helper-used-by-other'),
    pytest.param(['"a"\n'], [], ['"b"\n'], 'py', id='string-concatenation'),
    pytest.param(['#define A (1u << 4)\n'], [], ['#define B (1u<<4)\n'], 'c', id='spaced-flag'),
    pytest.param(['const A: u32 = 4;\n'], [], ['const B: u32 = 4;\n'], 'rs', id='rust-const-number'),
    pytest.param(['    A = 2\n'], [], ['    B = 2\n'], 'py', id='intflag-number'),
    pytest.param(['steps:\n'], [], ['jobs: 1\n'], '', id='open-key'),
    pytest.param(['\ufeffint a(void);\n'], [], ['\ufeffint b(void);\n'], 'c', id='byte-order-mark'),
    pytest.param(['load()\n'], [], ['wipe()\n'], 'py', id='bare-calls'),
    pytest.param(['x = """a\n'], [], ['y = 2\n'], 'py', id='cut-inside-a-string'),
    pytest.param(["x = '''a\n"], [], ['y = 2\n'], 'py', id='cut-inside-a-single-quoted-block'),
    pytest.param(['x = 1 /* a\n'], [], ['y = 2;\n'], 'c', id='cut-inside-a-comment'),
    pytest.param(['x = [1, 2\n'], [], ['y = 3\n'], 'py', id='open-bracket'),
    pytest.param(['int a(void) {\n', '} while (x) {\n', '}\n'], [], ['int b(void) {\n', '}\n'], 'c', id='closer-that-loops'),
    pytest.param(['out:\n', 'b = 1;\n'], [], ['c = 2;\n'], 'c', id='goto-label'),
    pytest.param(["x = '" + "a" * 1000 + "'\n"], [], ["y = 'b'\n"], 'py', id='overlong-line'),
    pytest.param(['    a = 1\n', 'b = 2\n'], [], ['    c = 3\n'], 'py', id='tail-of-a-block'),
    pytest.param(['    int foo(a);\n'], [], ['    int bar(b);\n'], 'c', id='indented-calls'),
    pytest.param(['a.b = 1\n'], [], ['c = a.b\n'], 'py', id='dotted-name-used'),
    pytest.param(['- x\n', '# H\n'], [], ['# K\n'], 'md', id='section-after-a-bullet'),
    pytest.param(['fn a()\n'], [], ['fn b() {}\n'], 'rs', id='signature-without-its-body'),
    pytest.param(['else: x = 1\n'], [], ['b = 2\n'], 'py', id='else-with-a-body'),
    pytest.param(['struct foo *get(int a)\n', '{\n', '    return 0;\n', '}\n'], [],
                 ['struct bar *get(int b)\n', '{\n', '    return 0;\n', '}\n'], 'c', id='c-functions-returning-structs'),
    pytest.param(['struct foo *get(int a) {\n', '}\n'], [],
                 ['struct bar *get(int b) {\n', '}\n'], 'c', id='c-prototypes-returning-structs'),
    pytest.param(['int use(void) {\n', '    return mk()->a;\n', '}\n'], [],
                 ['struct foo *mk(void) {\n', '}\n'], 'c', id='c-use-of-a-struct-function'),
    pytest.param(['func (a A) Close() {\n', '}\n'], [],
                 ['func (a *A) Close() {\n', '}\n'], 'c', id='go-value-and-pointer-receiver'),
    pytest.param(['impl fmt::Display for Foo {\n', '}\n'], [],
                 ['impl std::fmt::Display for Foo {\n', '}\n'], 'rs', id='rust-impl-under-two-paths'),
    pytest.param(['Name = a\n'], [],
                 ['name = b\n'], '', id='ini-key-in-another-case'),
    pytest.param(['import java.util.*;\n'], [],
                 ['import java.awt.*;\n'], 'c', id='java-wildcard-imports'),
    pytest.param(['use a::*;\n'], [],
                 ['use b::*;\n'], 'rs', id='rust-wildcard-imports'),
    pytest.param(['using namespace a;\n'], [],
                 ['using namespace b;\n'], 'c', id='cpp-namespaces'),
    pytest.param(['  color: red;\n'], [],
                 ['  margin: 0;\n'], 'other', id='unknown-file-type'),
    pytest.param(['  a: 1\n'], [],
                 ['  b: 2\n'], 'c', id='cjs-members-without-a-comma'),
    pytest.param(['from a import (\n', '    x,\n', ')\n'], [],
                 ['from b import (\n', '    x,\n', ')\n'], 'py', id='one-name-in-two-long-imports'),
    pytest.param(['from m import *\n', 'y = 1\n'], [],
                 ['import os\n'], 'py', id='wildcard-import-first'),
    pytest.param(['#define AA 16\n'], [],
                 ['#define BB 0x10\n'], 'c', id='same-number-in-two-notations'),
    pytest.param(['    foo() {\n', '        return 1;\n', '    }\n'], [],
                 ['    bar() {\n', '        return 2;\n', '    }\n'], 'c', id='methods-of-an-object-literal'),
    pytest.param(['x:\n', 'y = 1\n'], [],
                 ['b = 2\n'], 'py', id='bare-label'),
    pytest.param(['from json import loads\n'], [], ['from orjson import loads\n'], 'py', id='one-name-from-two-modules'),
    pytest.param(['use std::fmt::Result;\n'], [], ['use std::io::Result;\n'], 'rs', id='rust-one-name-from-two-paths'),
    pytest.param(['import numpy as np\n'], [], ['import cupy as np\n'], 'py', id='one-alias-for-two-modules'),
    pytest.param(["import { z } from 'a';\n"], [], ["import { z } from 'b';\n"], 'c', id='js-one-name-from-two-modules'),
    pytest.param(['DIR=/opt\n'], [], ['LOG="$DIR/log"\n'], '', id='added-name-used-in-a-shell-string'),
    pytest.param(['const n = 1;\n'], [], ['const m = `a${n}`;\n'], 'c', id='js-template-use'),
    pytest.param(['#define FA (1u << 4) /* a */\n'], [], ['#define FB (1u << 4) /* b */\n'], 'c', id='macro-number-beside-a-comment'),
    pytest.param(['AA = 4  # a\n'], [], ['BB = 4  # b\n'], 'py', id='constant-number-beside-a-comment'),
    pytest.param(['    FlagA = 4, // a\n'], [], ['    FlagB = 4, // b\n'], 'c', id='enum-number-beside-a-comment'),
    pytest.param(['pub const A: u32 = 4;\n'], [], ['const B: u32 = 4;\n'], 'rs', id='number-behind-another-visibility'),
    pytest.param(['    A,\n'], [], ['    B = 4,\n'], 'c', id='implicit-beside-explicit-enum-number'),
    pytest.param(['A=$(check) &&\n'], [], ['B=2\n'], '', id='shell-and-list-cut'),
    pytest.param(['  - DEBUG=1\n'], [], ['  - DEBUG=0\n'], '', id='one-variable-with-two-values'),
    pytest.param(['  - httpx>=2\n'], [], ['  - httpx>=3\n'], '', id='one-package-with-two-floors'),
    pytest.param(['| --x | does a |\n'], [], ['| --x | does b |\n'], 'md', id='one-table-row-twice'),
    pytest.param(['- **foo**: a\n'], [], ['- **foo**: b\n'], 'md', id='one-bold-bullet-twice'),
    pytest.param(['## [1.2.0] - 2026-01-01\n', 'a\n'], [], ['## [1.2.0] - 2026-01-02\n', 'b\n'], 'md', id='one-release-heading-twice'),
    pytest.param(['    a: int = 0\n'], [], ['    b: str\n'], 'py', id='field-without-default-after-one-with'),
    pytest.param(['other: 1\n'], [], ['- b\n'], '', id='key-beside-a-list-entry'),
    pytest.param(['\n', '- new\n'], [], ['| c | d |\n'], 'md', id='bullet-beside-a-table-row'),
    pytest.param(['  b: 1\n'], [], ['  c: 2\n'], 'c', id='last-member-without-a-comma'),
    pytest.param(['let a = 1,\n'], [], ['let b = 2;\n'], 'c', id='declaration-cut-at-a-comma'),
    pytest.param(['export default function a() {}\n'], [], ['export default function b() {}\n'], 'c', id='two-default-exports'),
    pytest.param(['a = """\n'], [], ['b = 1\n'], '', id='toml-cut-in-a-triple-quote'),
    pytest.param(['    "typing_extensions>=4.1",\n'], [], ['    "typing-extensions>=4.5",\n'], '', id='one-package-spelled-two-ways'),
    pytest.param(['[a] # x\n', 'b = 1\n'], [], ['[a]\n', 'c = 1\n'], '', id='one-ini-section-twice'),
])
def test_a_shape_that_would_be_a_guess_is_refused_with_a_reason(ours, base, theirs, lang):
    verdict = J(ours, base, theirs, lang)
    assert verdict.shape is None and verdict.parts == [] and verdict.reason
    swapped = J(theirs, base, ours, lang)
    assert swapped.shape is None, "a refusal must not depend on which side is ours"


@pytest.mark.parametrize("ours,base,theirs,lang,shape,merged", [
    pytest.param(["x\n"], ["a\n"], ["x\n"], "", "identical", ["x\n"], id="identical"),
    pytest.param(["#[test]\n", "fn a() {}\n"], [], ["#[test]\n", "fn b() {}\n"], "rs", "add-add",
                 ["#[test]\n", "fn a() {}\n", "#[test]\n", "fn b() {}\n"], id="shared-attribute"),
    pytest.param(["@fix\n", "def a(): pass\n"], [], ["@fix\n", "def b(): pass\n"], "py", "add-add",
                 ["@fix\n", "def a(): pass\n", "@fix\n", "def b(): pass\n"], id="shared-decorator"),
    pytest.param(['    "a": 1,\n'], [], ['    "b": 2,\n'], "py", "add-add",
                 ['    "a": 1,\n', '    "b": 2,\n'], id="dict-entries"),
    pytest.param(["retries = 1\n"], [], ["workers = 1\n"], "py", "add-add",
                 ["retries = 1\n", "workers = 1\n"], id="equal-plain-values"),
    pytest.param(["#define A 1\n"], [], ["#define B 2\n"], "", "add-add",
                 ["#define A 1\n", "#define B 2\n"], id="own-flag-values"),
    pytest.param(['- one (a\n'], [], ["- don't\n"], 'md', 'add-add',
                 ['- one (a\n', "- don't\n"], id='bullets'),
    pytest.param(['| a | 1 |\n'], [], ['| b | 1 |\n'], 'md', 'add-add',
                 ['| a | 1 |\n', '| b | 1 |\n'], id='table-rows'),
    pytest.param(['### Added\n', '- a\n'], [], ['### Fixed\n', '- b\n'], 'md', 'add-add',
                 ['### Added\n', '- a\n', '### Fixed\n', '- b\n'], id='headed-sections'),
    pytest.param(['[a]\n', 'n = 1\n'], [], ['[b]\n', 'n = 1\n'], '', 'add-add',
                 ['[a]\n', 'n = 1\n', '[b]\n', 'n = 1\n'], id='toml-tables'),
    pytest.param(['static int f(void)\n', '{\n', '  return 1;\n', '}\n'], [], ['static int g(void)\n', '{\n', '  return 1;\n', '}\n'], 'c', 'add-add',
                 ['static int f(void)\n', '{\n', '  return 1;\n', '}\n', 'static int g(void)\n', '{\n', '  return 1;\n', '}\n'], id='c-functions'),
    pytest.param(['# why\n', 'def f():\n', '    pass\n'], [], ['def g():\n', '    pass\n'], 'py', 'add-add',
                 ['# why\n', 'def f():\n', '    pass\n', 'def g():\n', '    pass\n'], id='commented-function'),
    pytest.param(['import a\n'], [], ['import a\n', 'import b\n'], 'py', 'subset',
                 ['import a\n', 'import b\n'], id='one-more-import'),
    pytest.param(['#define AA (1 << 1000000000000000000000000000000)\n'], [],
                 ['#define BB 2\n'], 'c', 'add-add',
                 ['#define AA (1 << 1000000000000000000000000000000)\n', '#define BB 2\n'],
                 id='macro-with-an-unusable-shift'),
    pytest.param(['class Item:\n', '    a = 1\n'], [],
                 ['def item():\n', '    return 2\n'], 'py', 'add-add',
                 ['class Item:\n', '    a = 1\n', 'def item():\n', '    return 2\n'], id='names-that-differ-in-case'),
    pytest.param(['    pub a: u8,\n'], [],
                 ['    pub(crate) b: u8,\n'], 'rs', 'add-add',
                 ['    pub a: u8,\n', '    pub(crate) b: u8,\n'], id='rust-fields'),
    pytest.param(['type A struct {\n', '}\n'], [],
                 ['type B struct {\n', '}\n'], 'c', 'add-add',
                 ['type A struct {\n', '}\n', 'type B struct {\n', '}\n'], id='go-types'),
    pytest.param(['impl fmt::Display for A {\n', '}\n'], [],
                 ['impl fmt::Display for B {\n', '}\n'], 'rs', 'add-add',
                 ['impl fmt::Display for A {\n', '}\n', 'impl fmt::Display for B {\n', '}\n'], id='rust-impls-of-two-types'),
    pytest.param(['struct foo *a(void) {\n', '}\n'], [],
                 ['struct foo *b(void) {\n', '}\n'], 'c', 'add-add',
                 ['struct foo *a(void) {\n', '}\n', 'struct foo *b(void) {\n', '}\n'], id='c-functions-of-two-names'),
    pytest.param(["import * as a from 'a';\n"], [],
                 ["import * as b from 'b';\n"], 'c', 'add-add',
                 ["import * as a from 'a';\n", "import * as b from 'b';\n"], id='js-namespace-imports'),
    pytest.param(['public class A extends C {\n', '}\n'], [],
                 ['public class B extends C {\n', '}\n'], 'c', 'add-add',
                 ['public class A extends C {\n', '}\n', 'public class B extends C {\n', '}\n'], id='java-subclasses'),
    pytest.param(['import numpy as np\n'], [], ['import numpy as xp\n'], 'py', 'add-add',
                 ['import numpy as np\n', 'import numpy as xp\n'], id='one-module-under-two-aliases'),
    pytest.param(['from a import x\n'], [], ['from b import y\n'], 'py', 'add-add',
                 ['from a import x\n', 'from b import y\n'], id='imports-of-different-names'),
    pytest.param(['import numpy as np\n'], [], ['import pandas as pd\n'], 'py', 'add-add',
                 ['import numpy as np\n', 'import pandas as pd\n'], id='aliased-imports'),
    pytest.param(['use std::fmt::Debug;\n'], [], ['use std::io::Read;\n'], 'rs', 'add-add',
                 ['use std::fmt::Debug;\n', 'use std::io::Read;\n'], id='rust-imports'),
    pytest.param(["import { a } from 'x';\n"], [], ["import { b } from 'y';\n"], 'c', 'add-add',
                 ["import { a } from 'x';\n", "import { b } from 'y';\n"], id='js-imports'),
    pytest.param(['#include <a.h>\n'], [], ['#include <b.h>\n'], 'c', 'add-add',
                 ['#include <a.h>\n', '#include <b.h>\n'], id='c-includes'),
    pytest.param(['AA = 4  # a\n'], [], ['BB = 8  # b\n'], 'py', 'add-add',
                 ['AA = 4  # a\n', 'BB = 8  # b\n'], id='numbers-that-differ-beside-comments'),
    pytest.param(['  - DEBUG=1\n'], [], ['  - TRACE=1\n'], '', 'add-add',
                 ['  - DEBUG=1\n', '  - TRACE=1\n'], id='two-variables'),
    pytest.param(['  - httpx>=2\n'], [], ['  - rich>=3\n'], '', 'add-add',
                 ['  - httpx>=2\n', '  - rich>=3\n'], id='two-packages'),
    pytest.param(['- **foo**: a\n'], [], ['- **bar**: b\n'], 'md', 'add-add',
                 ['- **foo**: a\n', '- **bar**: b\n'], id='two-bold-bullets'),
    pytest.param(['## [1.2.0] - 2026-01-01\n', 'a\n'], [], ['## [1.3.0] - 2026-01-02\n', 'b\n'], 'md', 'add-add',
                 ['## [1.2.0] - 2026-01-01\n', 'a\n', '## [1.3.0] - 2026-01-02\n', 'b\n'], id='two-releases'),
    pytest.param(['    a: int = 0\n'], [], ["    b: str = ''\n"], 'py', 'add-add',
                 ['    a: int = 0\n', "    b: str = ''\n"], id='two-fields-with-defaults'),
    pytest.param(['    a: int\n'], [], ['    b: str\n'], 'py', 'add-add',
                 ['    a: int\n', '    b: str\n'], id='two-fields-without-defaults'),
    pytest.param(["title: don't panic\n"], [], ['name: x\n'], '', 'add-add',
                 ["title: don't panic\n", 'name: x\n'], id='apostrophe-in-a-plain-value'),
    pytest.param(["a: 1  # don't\n"], [], ['b: 2\n'], '', 'add-add',
                 ["a: 1  # don't\n", 'b: 2\n'], id='apostrophe-in-a-comment'),
    pytest.param(['A="$HOME/a"\n'], [], ['B="$HOME/b"\n'], '', 'add-add',
                 ['A="$HOME/a"\n', 'B="$HOME/b"\n'], id='shell-variables'),
    pytest.param(['a:\n', '  x: 1\n'], [], ['b:\n', '  x: 1\n'], '', 'add-add',
                 ['a:\n', '  x: 1\n', 'b:\n', '  x: 1\n'], id='yaml-blocks'),
    pytest.param(['    A = 1,\n'], [], ['    B = 2,\n'], 'c', 'add-add',
                 ['    A = 1,\n', '    B = 2,\n'], id='enum-members'),
    pytest.param(['[a] # x\n', 'b = 1\n'], [], ['[c]\n', 'd = 1\n'], '', 'add-add',
                 ['[a] # x\n', 'b = 1\n', '[c]\n', 'd = 1\n'], id='commented-toml-sections'),
    pytest.param(['fn a() -> u8 {\n', '    1\n', '}\n'], [], ['fn b() -> u8 {\n', '    2\n', '}\n'], 'rs', 'add-add',
                 ['fn a() -> u8 {\n', '    1\n', '}\n', 'fn b() -> u8 {\n', '    2\n', '}\n'], id='rust-functions-with-where'),
    pytest.param(['export function a() {\n', '}\n'], [], ['export function b() {\n', '}\n'], 'c', 'add-add',
                 ['export function a() {\n', '}\n', 'export function b() {\n', '}\n'], id='js-functions'),
])
def test_a_provable_shape_is_resolved(ours, base, theirs, lang, shape, merged):
    verdict = J(ours, base, theirs, lang)
    assert verdict.shape is not None and verdict.shape.value == shape, verdict.reason
    assert [line for part in verdict.parts for line in part] == merged


# --- the diff3 re-render ------------------------------------------------------------------------

def _additions(tmp_path, name="m.py"):
    return _conflict(tmp_path, HEAD + TAIL, HEAD + _fn("mine", 1) + TAIL, HEAD + _fn("yours", 2) + TAIL,
                     name=name)


@pytest.mark.parametrize("name", ["m.py", "sub/we[i]rd *.py" if os.name != "nt" else "sub/we[i]rd.py"])
def test_a_merge_style_file_is_judged_from_its_diff3_form(tmp_path, name):
    f = _additions(tmp_path, name)
    index = f.parents[len(Path(name).parts) - 1] / ".git" / "index"
    before = index.read_bytes()
    code, out, err = _auto(f)
    assert code == 0, err
    assert out["data"]["rerendered"] is True
    assert "def mine" in f.read_text() and "def yours" in f.read_text()
    assert index.read_bytes() == before, "the user's index is not touched"


@pytest.mark.parametrize("style", ["merge", "zdiff3"])
def test_an_attribute_git_moved_out_of_the_hunk_is_kept_on_both_functions(tmp_path, style):
    f = _conflict(tmp_path, "fn z() {}\n", "#[test]\nfn a() {}\nfn z() {}\n",
                  "#[test]\nfn b() {}\nfn z() {}\n", name="m.rs", style=style)
    assert f.read_text().count("#[test]") == 1, "the style must have moved the shared line out"
    code, _out, err = _auto(f, "--no-parse-check")
    assert code == 0, err
    assert f.read_text() == "#[test]\nfn a() {}\n#[test]\nfn b() {}\nfn z() {}\n"


def test_crlf_lines_stay_crlf_through_the_re_render(tmp_path):
    f = _conflict(tmp_path, "a = 1\r\n", "b = 1\r\na = 1\r\n", "c = 1\r\na = 1\r\n")
    code, out, err = _auto(f)
    assert code == 0 and out["data"]["rerendered"] is True, err
    assert f.read_bytes() == b"b = 1\r\nc = 1\r\na = 1\r\n"


def test_a_file_both_sides_added_has_an_empty_base(tmp_path):
    f = _conflict(tmp_path, None, "a = 1\n", "b = 2\n")
    code, out, err = _auto(f)
    assert code == 0 and out["data"]["rerendered"] is True, err
    assert f.read_text() == "a = 1\nb = 2\n"


def test_lines_git_converts_on_checkout_are_converted_in_the_re_render(tmp_path):
    f = _conflict(tmp_path, "a = 1\n", "b = 1\na = 1\n", "c = 1\na = 1\n",
                  attributes="*.py text eol=crlf\n")
    assert b"\r\n" in f.read_bytes(), "git must have converted the file"
    code, _out, err = _auto(f)
    assert code == 0, err
    assert f.read_bytes() == b"b = 1\r\nc = 1\r\na = 1\r\n"


def test_the_repo_variables_a_git_hook_exports_do_not_redirect_the_lookup(tmp_path):
    f = _additions(tmp_path)
    env = dict(os.environ, GIT_INDEX_FILE=str(tmp_path / "no-such-index"))
    code, _out, err = _auto(f, env=env)
    assert code == 0, err


# Base, ours and theirs that histogram and myers cut into different hunks. Many such inputs stop
# differing with another git (2.54 changed how histogram shifts a hunk); these differ on both sides
# of that change.
_CUT_DIFFERENTLY = ("c\nb\nb\n", "b\nc\nb\n", "b\nb\nb\n")


def test_a_conflict_cut_by_the_histogram_diff_is_reproduced(tmp_path):
    f = _conflict(tmp_path, *_CUT_DIFFERENTLY, name="m.txt")  # `git merge` uses histogram
    shown = IO.diff3_form(f, f.read_bytes(), ("HEAD", "other"))
    assert shown is not None and b"|||||||" in shown


def test_a_conflict_cut_by_the_myers_diff_is_reproduced(tmp_path):
    f = _conflict(tmp_path, *_CUT_DIFFERENTLY, name="m.txt")
    histogram = f.read_bytes()
    _git(f.parent, "merge", "--abort")
    _git(f.parent, "merge", "-q", "-X", "diff-algorithm=myers", "other", check=False)
    assert f.read_bytes() != histogram, "the two algorithms must cut different hunks here"
    shown = IO.diff3_form(f, f.read_bytes(), ("HEAD", "other"))
    assert shown is not None and b"|||||||" in shown


def test_a_hand_edited_merge_style_file_is_refused_with_the_edit_kept(tmp_path):
    f = _additions(tmp_path)
    f.write_bytes(f.read_bytes() + b"# a fix made by hand\n")
    assert "--conflict=diff3" in _refused(f)


def test_a_repo_hook_does_not_run_during_the_re_render(tmp_path):
    f = _additions(tmp_path)
    hook = f.parent / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\ntouch '%s'\n" % (tmp_path / "ran").as_posix())
    hook.chmod(0o755)
    assert _auto(f)[0] == 0
    assert not (tmp_path / "ran").exists()


def test_a_merge_style_file_outside_a_repo_is_refused(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("<<<<<<< a\nx = 1\n=======\ny = 2\n>>>>>>> b\n")
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp_path.parent))
    assert "base" in _refused(f, env=env)


def test_auto_with_an_explicit_rule_never_renumbers_a_merge_style_file(tmp_path):
    f = _additions(tmp_path)
    before = f.read_bytes()
    proc = _run(f, "--hunk", "1=auto")
    assert proc.returncode == 2 and "--conflict=diff3" in proc.stderr
    assert f.read_bytes() == before


FIXTURES = ("import pytest\n# note\n", "import pytest\n# note\n@pytest.fixture\ndef a(): return 1\n",
            "import pytest\n# note\n@pytest.fixture\ndef b(): return 2\n")


def test_a_zdiff3_file_edited_by_hand_is_not_judged_as_plain_diff3(tmp_path):
    f = _conflict(tmp_path, *FIXTURES, style="zdiff3")
    f.write_text(f.read_text().replace("# note", "# my note"))
    assert "--conflict=diff3" in _refused(f)


def test_a_diff3_file_outside_a_merge_is_refused(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("<<<<<<< a\nx = 1\n||||||| base\n=======\ny = 2\n>>>>>>> b\n")
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp_path.parent))
    assert "not in a merge" in _refused(f, env=env)


def test_an_edit_outside_the_hunks_of_a_diff3_file_is_kept(tmp_path):
    f = _conflict(tmp_path, *FIXTURES, style="diff3")
    # In bytes: on Windows write_text turns every line end into CRLF, which edits each hunk too.
    f.write_bytes(f.read_bytes().replace(b"# note", b"# my note"))
    code, _out, err = _auto(f)
    assert code == 0, err
    assert "# my note" in f.read_text() and f.read_text().count("@pytest.fixture") == 2


def test_an_edit_inside_a_diff3_hunk_is_refused(tmp_path):
    f = _conflict(tmp_path, *FIXTURES, style="diff3")
    f.write_bytes(f.read_bytes().replace(b"return 1", b"return 7"))
    assert "edited since the merge" in _refused(f)


def test_a_refusal_after_the_re_render_says_whose_numbers_it_names(tmp_path):
    f = _conflict(tmp_path, "v = 1\n", "v = 2\n", "v = 3\n")
    err = _refused(f)
    assert "diff3 form" in err and "--conflict=diff3" in err
    _git(f.parent, "checkout", "--conflict=diff3", "--", f.name)
    assert "--conflict=diff3" not in _refused(f)


@pytest.mark.parametrize("size", ["10", "5"])
def test_markers_of_another_size_are_not_read_as_no_conflict(tmp_path, size):
    f = _conflict(tmp_path, "v = 1\n", "v = 2\n", "v = 3\n")
    (f.parent / ".gitattributes").write_text("* conflict-marker-size=%s\n" % size)
    _git(f.parent, "checkout", "--merge", "--", f.name)
    assert "conflict-marker-size" in _refused(f, rule="ours")


def test_a_file_one_side_deleted_is_not_read_as_no_conflict(tmp_path):
    f = _conflict(tmp_path, "v = 1\n", "v = 2\n", "v = 3\n")
    _git(f.parent, "merge", "--abort")
    _git(f.parent, "rm", "-q", f.name)
    _git(f.parent, "commit", "-qm", "gone")
    _git(f.parent, "merge", "-q", "other", check=False)
    assert "deleted" in _refused(f, rule="ours")


def test_a_file_resolved_by_hand_and_not_added_yet_still_answers_0(tmp_path):
    f = _conflict(tmp_path, "v = 1\n", "v = 2\n", "v = 3\n")
    f.write_text("v = 4\n")
    code, out, _err = _auto(f)
    assert code == 0 and out["data"]["written"] is False


@pytest.mark.skipif(os.name == "nt", reason="creating a symlink needs a privilege on Windows")
def test_a_link_takes_the_language_of_its_target(tmp_path):
    f = _additions(tmp_path)
    link = f.parent / "link"
    link.symlink_to(f.name)
    code, out, err = _auto(link)
    assert code == 0 and out["data"]["parse"] == "ok", err


def test_a_large_hunk_of_repeated_blank_lines_is_judged_without_comparing_them():
    base = [x for n in range(1500) for x in ("line %d\n" % n, "\n")]
    ours = [x for n in range(1500) for x in ("other %d\n" % n, "\n")]
    calls = []

    class Counted(str):
        def __eq__(self, other):
            calls.append(1)
            return str.__eq__(self, other)
        __hash__ = str.__hash__

    assert J([Counted(x) for x in ours], [Counted(x) for x in base], base[:-2]).shape is None
    assert len(calls) < 200 * len(base), "the work must not grow with the square of the hunk"


def test_two_long_lists_of_additions_are_compared_in_linear_time():
    """The ratio, not a limit: the same lines in one list may not cost far more than in eight.

    Both arms judge the same number of lines, so linear work takes equally long in both and
    quadratic work eight times as long in the large one. One small call alone ends within a tick
    of a coarse clock (15.6 ms on Windows) and reads as 0 seconds."""
    def cost(n, calls):
        ours, theirs = ["a%d = 1\n" % i for i in range(n)], ["b%d = 1\n" % i for i in range(n)]
        best = float("inf")
        for _ in range(3):
            began = time.process_time()
            for _ in range(calls):
                assert J(ours, [], theirs).shape is A.Shape.ADD_ADD
            best = min(best, time.process_time() - began)
        return best
    assert cost(12000, 4) < 3 * cost(1500, 32)


# --- the parse check ----------------------------------------------------------------------------

BROKEN = "<<<<<<< a\ndef f(:\n=======\ndef f():\n>>>>>>> b\n    return 1\n"


def test_a_result_that_no_longer_parses_is_not_written(tmp_path):
    f = tmp_path / "m.py"
    f.write_text(BROKEN)
    before = f.read_bytes()
    proc = _run(f, "--all", "ours")
    assert proc.returncode == 2 and "--no-parse-check" in proc.stderr
    assert f.read_bytes() == before
    assert _run(f, "--all", "theirs").returncode == 0


@pytest.mark.parametrize("suffix,text", [
    pytest.param(".json", '{"a": {"b": 1, "b": 2}}', id="json-key-twice"),
    (".py", "import os\nfrom __future__ import annotations\n"),
    (".json", '{"a": 1\n "b": 2}\n'),
    (".toml", "a = 1\na = 2\n"),
])
def test_a_text_its_own_language_refuses_fails_the_check(suffix, text):
    assert IO.parse_check(text.encode(), suffix).status.value == "failed"


@pytest.mark.parametrize("suffix,text", [(".json", '{"a": 1}'), (".toml", "a = 1\n"), (".pyi", "x: int\n")])
def test_a_valid_text_passes_the_check(suffix, text):
    assert IO.parse_check(text.encode(), suffix).status.value == "ok"


def test_a_file_the_parser_never_understood_is_resolved_unchecked(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text('{\n // a comment\n<<<<<<< a\n"x": 1\n=======\n"x": 2\n>>>>>>> b\n}\n')
    code, out, err = _auto(f, rule="theirs")
    assert code == 0 and '"x": 2' in f.read_text(), err
    assert out["data"]["parse"].startswith("skipped: neither side")


def test_no_parse_check_writes_it_and_says_it_was_not_checked(tmp_path):
    f = tmp_path / "m.py"
    f.write_text(BROKEN)
    code, out, _err = _auto(f, "--no-parse-check", rule="ours")
    assert code == 0 and f.read_text() == "def f(:\n    return 1\n"
    assert out["data"]["parse"].startswith("skipped")


def test_a_replacement_that_carries_markers_still_answers_1(tmp_path):
    f, part = tmp_path / "m.py", tmp_path / "part"
    f.write_text(BROKEN)
    part.write_text("<<<<<<< x\n")
    code, out, _err = _auto(f, rule="file:%s" % part)
    assert code == 1 and out["data"]["written"] is True


@needs_rustfmt
@pytest.mark.parametrize("text,status", [
    ("mod elsewhere;\nfn a() {}\n", "ok"),
    ("fn a() { let gen = 1; }\n", "ok"),
    ("fn a() { let x = (1; }\n", "failed"),
])
def test_rust_is_parsed_without_its_other_files_and_in_any_edition(text, status):
    assert IO.parse_check(text.encode(), ".rs").status.value == status


def test_a_rustfmt_that_cannot_run_is_skipped_never_a_parse_failure(tmp_path):
    check = IO.parse_check(b"fn a() {}\n", ".rs", rustfmt=[sys.executable, "-c", "raise SystemExit('no toolchain')"])
    assert check.status.value == "skipped" and "no toolchain" in check.detail
    missing = IO.parse_check(b"fn a() {}\n", ".rs", rustfmt=[str(tmp_path / "absent")])
    assert missing.status.value == "skipped"


def test_a_file_type_without_a_parser_is_reported_as_unchecked():
    check = IO.parse_check(b"( not code", ".txt")
    assert check.status.value == "skipped" and ".txt" in check.detail
