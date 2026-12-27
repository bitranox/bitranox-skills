"""Every hook file, against the rules of lazy_load.py.

A regex that does not compile, or a module name that does not exist, no longer fails when a hook
starts but at its first use, which may be a rare branch. So this resolves all of them here. It
also keeps a hook from importing a slow module while it loads, which one new `import` line would
bring back for the whole event.
"""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
#: The two files that must work without lazy_load.py, and lazy_load.py itself.
_EXEMPT = {"lazy_load.py", "hook_dispatch.py"}
_FILES = sorted(p for p in HOOKS_DIR.glob("*.py"))
_SIBLINGS = {p.stem for p in _FILES}
#: Modules that cost a millisecond or more to import and that a quiet hook does not need.
_SLOW = ("argparse", "concurrent.futures", "difflib", "hashlib", "http.client", "importlib.metadata",
         "logging", "shutil", "ssl", "statistics", "subprocess", "tarfile", "tempfile", "tomllib",
         "traceback", "urllib.error", "urllib.parse", "urllib.request", "yaml")
#: file -> slow modules it may import while loading, each with the reason beside it.
_ALLOWED: dict[str, set[str]] = {}

# Runs in a fresh interpreter: loads one hook file, reports what loading it imported and which
# lazy objects it made, then uses every one of those.
_PROBE = r"""
import importlib.util, json, sys
sys.path.insert(0, sys.argv[1])
import lazy_load
patterns, modules = [], []
def make_pattern(source, flags=0, _real=lazy_load.lazy_re):
    patterns.append((sys._getframe(1).f_code.co_filename, _real(source, flags)))
    return patterns[-1][1]
def make_module(*names, _real=lazy_load.lazy_module):
    modules.append((sys._getframe(1).f_code.co_filename, names))
    return _real(*names)
lazy_load.lazy_re, lazy_load.lazy_module = make_pattern, make_module
before = set(sys.modules)
spec = importlib.util.spec_from_file_location("_swept_hook", sys.argv[2])
module = importlib.util.module_from_spec(spec)
sys.modules["_swept_hook"] = module
spec.loader.exec_module(module)
loaded = sorted(set(sys.modules) - before)
bad = []
for _, pattern in patterns:
    try:
        pattern.search(b"" if isinstance(pattern.pattern, bytes) else "")
    except Exception as exc:
        bad.append(f"{pattern!r}: {exc!r}")
for _, names in modules:
    try:
        for name in names:
            importlib.import_module(name)
    except ImportError as exc:
        bad.append(f"{names}: {exc!r}")
own = lambda made: sum(1 for file, _ in made if file == sys.argv[2])
print(json.dumps({"loaded": loaded, "bad": bad, "patterns": own(patterns), "modules": own(modules),
                  "names": [n for _, names in modules for n in names]}))
"""


def _load_time_calls(tree: ast.AST, name: str) -> int:
    """Calls of ``name`` that run while the file loads: everything outside a function body."""
    found = 0
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == name:
            found += 1
        found += _load_time_calls(child, name)
    return found


def _eager_compiles(tree: ast.AST) -> list[int]:
    lines = []
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(child, ast.Call) and ast.unparse(child.func) == "re.compile":
            lines.append(child.lineno)
        lines += _eager_compiles(child)
    return lines


def _quoted_fields_naming(tree: ast.AST, modules: set[str]) -> list[int]:
    """Lines of class fields whose quoted annotation starts with ``<one of modules>.``.

    Python 3.15's dataclass looks such a name up while the class is made, and reading an attribute
    of a lazy module imports it. Python 3.14 does not, so only this check sees it there."""
    return [field.lineno for made in ast.walk(tree) if isinstance(made, ast.ClassDef)
            for field in made.body
            if isinstance(field, ast.AnnAssign) and isinstance(field.annotation, ast.Constant)
            and isinstance(field.annotation.value, str)
            and field.annotation.value.split(".")[0].strip() in modules]


def _lazy_names(tree: ast.AST) -> set[str]:
    """The names a file binds with ``x = lazy_module(...)``."""
    return {target.id for node in ast.walk(tree)
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func) == "lazy_module"
            for target in node.targets if isinstance(target, ast.Name)}


@pytest.fixture(scope="module", params=_FILES, ids=lambda p: p.name)
def swept(request):
    """(file, its syntax tree, what the probe reported) for one hook file."""
    done = subprocess.run([sys.executable, "-c", _PROBE, str(HOOKS_DIR), str(request.param)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 0, done.stderr
    return (request.param, ast.parse(request.param.read_text(encoding="utf-8")),
            json.loads(done.stdout.splitlines()[-1]))


def test_every_lazy_pattern_compiles_and_every_lazy_module_exists(swept):
    path, tree, report = swept
    assert report["bad"] == []
    # At least one object per call in the text: a sweep that met none of them proves nothing. A
    # call inside a loop or a comprehension makes several.
    assert report["patterns"] >= _load_time_calls(tree, "lazy_re"), path.name
    assert report["modules"] >= _load_time_calls(tree, "lazy_module"), path.name


def test_loading_a_hook_imports_no_slow_module(swept):
    path, _tree, report = swept
    assert set(report["loaded"]) & set(_SLOW) - _ALLOWED.get(path.name, set()) == set()


def test_no_class_field_names_a_lazy_module_in_quotes(swept):
    path, tree, _report = swept
    assert _quoted_fields_naming(tree, _lazy_names(tree)) == [], path.name


def test_no_module_of_this_directory_is_lazy(swept):
    assert [n for n in swept[2]["names"] if n.split(".")[0] in _SIBLINGS] == []


def test_no_hook_compiles_a_pattern_while_it_loads(swept):
    path, tree, _report = swept
    if path.name not in _EXEMPT:
        assert _eager_compiles(tree) == [], f"{path.name}: use lazy_re"


def test_the_sweep_covers_the_hooks():
    """The counts the rules above rest on: neither an empty file list nor a renamed helper passes."""
    calls = sum(_load_time_calls(ast.parse(p.read_text(encoding="utf-8")), "lazy_re") for p in _FILES)
    assert len(_FILES) > 100
    assert calls > 500


@pytest.mark.parametrize("source, name", [
    ("from lazy_load import lazy_re\nX = [lazy_re('(')]\n", "bad"),
    ("from lazy_load import lazy_module\nx = lazy_module('bx_no_such')\n", "bad"),
    ("import tempfile\n", "loaded"),
])
def test_the_probe_reports_a_planted_mistake(tmp_path, source, name):
    planted = tmp_path / "planted.py"
    planted.write_text(source, encoding="utf-8")
    done = subprocess.run([sys.executable, "-c", _PROBE, str(HOOKS_DIR), str(planted)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    report = json.loads(done.stdout.splitlines()[-1])
    assert report[name] and (name == "bad" or set(report["loaded"]) & set(_SLOW))


def test_the_quoted_field_check_sees_a_planted_one():
    tree = ast.parse("ssl = lazy_module('ssl')\nclass A:\n    a: 'ssl.X | None' = None\n    b: 'X' = None\n")
    assert _quoted_fields_naming(tree, _lazy_names(tree)) == [3]


def test_the_eager_compile_check_sees_a_planted_one():
    assert _eager_compiles(ast.parse("X = {'a': re.compile('a')}\ndef f():\n    re.compile('b')\n")) == [1]
    assert re.compile("a").search("a")
