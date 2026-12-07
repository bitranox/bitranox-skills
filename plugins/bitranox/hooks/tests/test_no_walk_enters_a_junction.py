"""No recursive directory walk under plugins/ may enter a Windows junction.

Measured on Windows (Python 3.14): os.walk (even with followlinks=False), Path.rglob, a "**" glob
and glob.glob(recursive=True) all enter a junction; Path.walk does not, and only
os.path.isjunction / DirEntry.is_junction tell one apart. A followed junction double-counts, and
one pointing at an ancestor makes the walk repeat the tree or never end (one walk spun for hours).

This module scans every shipped .py under plugins/ (hooks and skills; any path with a `tests`
component is left out) and flags:
  (a) an os.walk call whose enclosing function (or the module, at top level) never references
      isjunction / is_junction, directly or through a module-level name it calls;
  (b) any `.rglob(...)` call;
  (c) a `.glob(...)` call whose first argument is a string literal holding "**";
  (d) glob.glob / glob.iglob with recursive=True.
A reference means code (an attribute, a name, or the "isjunction" string a getattr fallback
names), never a comment or a docstring that merely mentions junctions. ALLOWED excuses a site by
"relative/path.py:function" with a reason; an entry that excuses nothing fails the test, and so
does a scan that examined no file or no os.walk site, because a guard that looked at nothing is
not green.
"""

import ast
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[3]

#: "relative/path.py:function" -> why that walk must enter junctions. Starts empty on purpose.
ALLOWED: dict[str, str] = {}

_JUNCTION_NAMES = frozenset({"isjunction", "is_junction"})
_SKIP_DIRS = frozenset({".git", "__pycache__", "node_modules"})


@dataclass(frozen=True)
class Finding:
    key: str
    line: int
    rule: str


@dataclass
class Scan:
    files: int = 0
    walk_sites: int = 0
    call_sites: int = 0


def _references_junction_check(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Attribute) and sub.attr in _JUNCTION_NAMES:
            return True
        if isinstance(sub, ast.Name) and sub.id in _JUNCTION_NAMES:
            return True
        if isinstance(sub, ast.Constant) and sub.value in _JUNCTION_NAMES:
            return True
    return False


def _module_bindings(tree: ast.Module) -> dict[str, list[ast.AST]]:
    """Every name the module binds by def or by plain assignment, at any depth."""
    out: dict[str, list[ast.AST]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.setdefault(node.name, []).append(node)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    out.setdefault(target.id, []).append(node.value)
    return out


def _scope_is_pruned(scope: ast.AST, bindings: dict[str, list[ast.AST]]) -> bool:
    if _references_junction_check(scope):
        return True
    called = {n.func.id for n in ast.walk(scope)
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return any(_references_junction_check(bound)
               for name in called for bound in bindings.get(name, ()))


def _imports(tree: ast.Module, module: str, names: frozenset[str]) -> tuple[set[str], set[str]]:
    """(aliases `module` is imported under, local names bound from `from module import <names>`)."""
    aliases: set[str] = set()
    bound: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update(a.asname or a.name for a in node.names if a.name == module)
        elif isinstance(node, ast.ImportFrom) and node.module == module:
            bound.update(a.asname or a.name for a in node.names if a.name in names)
    return aliases, bound


def _is_module_call(call: ast.Call, aliases: set[str], bound: set[str], attrs: frozenset[str]) -> bool:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr in attrs and isinstance(func.value, ast.Name) and func.value.id in aliases
    return isinstance(func, ast.Name) and func.id in bound


def _recursive_true(call: ast.Call) -> bool:
    return any(k.arg == "recursive" and not (isinstance(k.value, ast.Constant) and not k.value.value)
               for k in call.keywords)


def _rules_for(call: ast.Call, os_names: tuple[set[str], set[str]],
               glob_names: tuple[set[str], set[str]]) -> list[str]:
    rules = []
    if _is_module_call(call, *os_names, frozenset({"walk"})):
        rules.append("a")
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr == "rglob":
        rules.append("b")
    if (isinstance(func, ast.Attribute) and func.attr == "glob" and call.args
            and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)
            and "**" in call.args[0].value):
        rules.append("c")
    if _is_module_call(call, *glob_names, frozenset({"glob", "iglob"})) and _recursive_true(call):
        rules.append("d")
    return rules


def _enclosing(parents: dict[ast.AST, ast.AST], node: ast.AST) -> tuple[ast.AST | None, str]:
    """(innermost enclosing function or None, its dotted name or "<module>")."""
    names: list[str] = []
    scope = None
    current = parents.get(node)
    while current is not None:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(current.name)
            if scope is None and not isinstance(current, ast.ClassDef):
                scope = current
        current = parents.get(current)
    return scope, ".".join(reversed(names)) or "<module>"


def scan_source(source: str, rel: str, scan: Scan | None = None) -> list[Finding]:
    """Findings for one module's source; `scan` (when given) counts the sites examined."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    bindings = _module_bindings(tree)
    os_names = _imports(tree, "os", frozenset({"walk"}))
    glob_names = _imports(tree, "glob", frozenset({"glob", "iglob"}))
    findings: list[Finding] = []
    for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
        rules = _rules_for(call, os_names, glob_names)
        if not rules:
            continue
        scope, name = _enclosing(parents, call)
        if scan is not None:
            scan.call_sites += 1
            scan.walk_sites += "a" in rules
        if "a" in rules and _scope_is_pruned(scope or tree, bindings):
            rules.remove("a")
        findings.extend(Finding("%s:%s" % (rel, name), call.lineno, r) for r in rules)
    return findings


def python_files(root: Path, *, use_git: bool) -> list[Path]:
    """Every .py under `root` with no `tests` path component. With git: the files the repo owns
    (tracked plus untracked-not-ignored); otherwise a Path.walk, which declines junctions."""
    if use_git:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                              "--", "."], cwd=root, capture_output=True, env=env, check=True)
        rels = [r for r in os.fsdecode(out.stdout).split("\0") if r.endswith(".py")]
        paths = [root / r for r in rels]
    else:
        paths = []
        for here, dirs, files in root.walk():
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".venv")]
            paths.extend(here / f for f in files if f.endswith(".py"))
    return sorted(p for p in paths
                  if "tests" not in p.relative_to(root).parts[:-1] and p.is_file())


def scan_tree(root: Path, *, use_git: bool) -> tuple[list[Finding], Scan]:
    scan = Scan()
    findings: list[Finding] = []
    for path in python_files(root, use_git=use_git):
        rel = path.relative_to(root).as_posix()
        findings.extend(scan_source(path.read_text(encoding="utf-8"), rel, scan))
        scan.files += 1
    return findings, scan


def judge(findings: list[Finding], allowed: dict[str, str]) -> tuple[list[Finding], list[str]]:
    """(findings no entry excuses, entries that excuse nothing)."""
    keys = {f.key for f in findings}
    return [f for f in findings if f.key not in allowed], sorted(k for k in allowed if k not in keys)


# --- the guard -------------------------------------------------------------------------------

def test_no_walk_under_plugins_enters_a_junction():
    findings, scan = scan_tree(PLUGINS, use_git=True)
    open_findings, stale = judge(findings, ALLOWED)
    summary = "examined %d files, %d walk/glob call sites (%d os.walk)" % (
        scan.files, scan.call_sites, scan.walk_sites)
    print(summary)
    assert scan.files > 0 and scan.walk_sites > 0, "the guard examined nothing: " + summary
    assert not stale, "ALLOWED entries that excuse nothing: %s" % stale
    listed = "\n".join("  %s (line %d) rule %s" % (f.key, f.line, f.rule) for f in open_findings)
    assert not open_findings, "%s; walks that can enter a junction:\n%s" % (summary, listed)


# --- the scanner, proven on minimal samples ---------------------------------------------------

def _rules(source: str) -> list[str]:
    return [f.rule for f in scan_source(source, "m.py")]


def test_a_bare_os_walk_is_flagged():
    assert _rules("import os\ndef f(p):\n    for r, d, fs in os.walk(p):\n        pass\n") == ["a"]


def test_os_walk_with_a_junction_prune_passes():
    src = ("import os\ndef f(p):\n    for r, d, fs in os.walk(p):\n"
           "        d[:] = [x for x in d if not os.path.isjunction(os.path.join(r, x))]\n")
    assert _rules(src) == []


def test_a_prune_in_a_module_function_the_walk_calls_passes():
    src = ("import os\ndef _skip(r, x):\n    return os.path.isjunction(os.path.join(r, x))\n"
           "def f(p):\n    for r, d, fs in os.walk(p):\n        d[:] = [x for x in d if not _skip(r, x)]\n")
    assert _rules(src) == []


def test_the_getattr_fallback_for_old_pythons_counts_as_a_prune():
    src = ("import os\n_isj = getattr(os.path, 'isjunction', lambda _p: False)\n"
           "def f(p):\n    for r, d, fs in os.walk(p):\n        d[:] = [x for x in d if not _isj(x)]\n")
    assert _rules(src) == []


def test_a_junction_named_only_in_a_comment_or_docstring_does_not_count():
    src = ('import os\ndef f(p):\n    """Skips isjunction dirs."""\n'
           "    for r, d, fs in os.walk(p):  # isjunction\n        pass\n")
    assert _rules(src) == ["a"]


@pytest.mark.parametrize("header,call", [("from os import walk", "walk(p)"),
                                         ("from os import walk as w", "w(p)"),
                                         ("import os as o", "o.walk(p)")])
def test_os_walk_under_another_name_is_flagged(header, call):
    assert _rules("%s\ndef f(p):\n    for x in %s:\n        pass\n" % (header, call)) == ["a"]


def test_a_module_level_walk_is_keyed_to_the_module():
    found = scan_source("import os\nfor x in os.walk('.'):\n    pass\n", "pkg/m.py")
    assert [(f.key, f.rule) for f in found] == [("pkg/m.py:<module>", "a")]


def test_a_method_walk_is_keyed_with_its_class():
    found = scan_source("import os\nclass C:\n    def f(self, p):\n        os.walk(p)\n", "m.py")
    assert [f.key for f in found] == ["m.py:C.f"]


def test_rglob_is_flagged_even_beside_a_junction_check():
    src = ("import os\ndef f(p):\n    os.path.isjunction(p)\n    return list(p.rglob('*.py'))\n")
    assert _rules(src) == ["b"]


@pytest.mark.parametrize("call,rules", [("p.glob('**/*.py')", ["c"]), ("p.glob('*.py')", []),
                                        ("p.glob(pattern)", [])])
def test_a_glob_is_flagged_only_for_a_literal_double_star(call, rules):
    assert _rules("def f(p, pattern):\n    return list(%s)\n" % call) == rules


@pytest.mark.parametrize("src,rules", [
    ("import glob\nglob.glob('**', recursive=True)\n", ["c", "d"]),
    ("import glob\nglob.iglob(pat, recursive=True)\n", ["d"]),
    ("from glob import glob\nglob(pat, recursive=True)\n", ["d"]),
    ("import glob\nglob.glob(pat, recursive=False)\n", []),
    ("import glob\nglob.glob(pat)\n", []),
])
def test_glob_glob_is_flagged_when_recursive(src, rules):
    assert _rules(src) == rules


def test_path_walk_passes():
    assert _rules("def f(p):\n    for here, dirs, files in p.walk():\n        pass\n") == []


def test_a_planted_module_in_a_tree_is_flagged_and_its_tests_dir_is_not(tmp_path):
    (tmp_path / "skills" / "s" / "scripts").mkdir(parents=True)
    (tmp_path / "skills" / "s" / "scripts" / "bad.py").write_text(
        "import os\ndef walker(p):\n    return list(os.walk(p))\n", encoding="utf-8")
    (tmp_path / "skills" / "s" / "scripts" / "good.py").write_text(
        "def walker(p):\n    return list(p.walk())\n", encoding="utf-8")
    (tmp_path / "skills" / "s" / "tests").mkdir()
    (tmp_path / "skills" / "s" / "tests" / "test_x.py").write_text(
        "def t(p):\n    return list(p.rglob('*'))\n", encoding="utf-8")
    findings, scan = scan_tree(tmp_path, use_git=False)
    assert [(f.key, f.rule) for f in findings] == [("skills/s/scripts/bad.py:walker", "a")]
    assert (scan.files, scan.walk_sites) == (2, 1)


def test_an_allow_list_entry_excuses_its_site_and_a_stale_one_is_reported():
    found = [Finding("a.py:f", 3, "a")]
    assert judge(found, {"a.py:f": "reason"}) == ([], [])
    assert judge(found, {"a.py:f": "reason", "b.py:g": "gone"}) == ([], ["b.py:g"])
    assert judge(found, {}) == (found, [])
