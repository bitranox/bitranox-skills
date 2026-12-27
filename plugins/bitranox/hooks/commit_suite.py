"""Pick the tests a commit of the marketplace runs: the ones its changed files can reach.

`repo-gate.py` calls `select` for a `git commit`; a push runs the whole suite. A commit gate that
runs every hook test comes close to the time Claude Code gives a hook, and a hook past that limit
no longer guards anything.

What a changed file selects:

  * a test file: itself; a `conftest.py`: its whole directory (one exception below);
  * a module `D/x.py`: every test in `D/tests` that names it - by import, by the alias
    `_HOOK_MODULES` gives a hyphenated hook, or by file name in a string - or that names a module
    importing it, at any distance;
  * any other file: every hook test naming it (or, below `skills/<skill>/`, naming the skill) in a
    string.

A hook test not named after a hook module, or naming none, always runs: it reads the tree or the
skill texts, so its subject cannot be told from its code. The tests in `_ALSO_GUARDS` do both. A
changed file below `hooks/` that no test names, a file that does not parse and the repo's root
`conftest.py` select the whole hook suite.

Decisions:
  - Reach follows IMPORTS between modules, and strings only in the test file itself. Following
    file names in the modules' strings too would connect nearly every hook to nearly every test
    through the dispatcher's and the nudges' name lists. What is lost is a test reaching a module
    only through another module's string; the push gate runs it. Pinned by
    test_a_file_name_in_a_module_string_is_no_edge.
  - A `conftest.py` edit that changes only `_HOOK_MODULES` counts as a change to the entries added,
    removed or renamed, not to every test: adding a hook always edits that table. Pinned by
    test_a_new_conftest_alias_selects_only_the_tests_of_that_module.
  - A tree-wide guard test is told by its NAME, because its allow list names modules it is not
    about. All tests that always run took 43 s together, one after the other. Pinned by
    test_a_test_named_after_no_module_always_runs and
    test_the_tree_wide_guards_of_this_checkout_always_run.
  - Unknown means more tests, never fewer: see the last two sentences above. Pinned by
    test_a_hook_file_no_test_names_selects_the_whole_suite and
    test_a_file_that_does_not_parse_selects_the_whole_suite.

Pure standard library; reads the working tree, which is what pytest runs.
"""

import ast
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from lazy_load import lazy_re

__all__ = ["Selection", "select"]

_PLUGIN = PurePosixPath("plugins/bitranox")
_HOOKS = _PLUGIN / "hooks"
_SKILLS = _PLUGIN / "skills"
_ALIASES = "_HOOK_MODULES"
_PY_NAME_RX = lazy_re(r"([A-Za-z0-9_-]+)\.py\b")
#: Names too common to say which file a string means.
_GENERIC_NAMES = frozenset({"SKILL.md", "__init__.py", "conftest.py"})
#: Directories whose .py are documentation, which the gate's pytest call ignores too.
_NOT_TESTS = frozenset({"examples", "demos"})
#: Tests of the whole tree that carry a hook module's name.
_ALSO_GUARDS = frozenset({"test_hooks_under_optimize.py", "test_claude_paths.py",
                          "test_hook_registrations.py", "test_harness_checks.py"})


@dataclass(frozen=True, slots=True)
class Selection:
    """The pytest targets of a commit; ``whole_because`` is why the whole hook suite is among them."""

    paths: tuple[Path, ...]
    whole_because: str = ""


@dataclass(frozen=True, slots=True)
class _Names:
    """What one Python file refers to."""

    imports: frozenset[str]
    strings: tuple[str, ...]


class _Whole(Exception):
    """The change cannot be mapped to tests; the message says why."""


def _key(stem: str) -> str:
    """One spelling for `block-x` (the file) and `block_x` (its importable alias)."""
    return stem.replace("-", "_")


def _parse(path: Path) -> ast.Module:
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, SyntaxError) as exc:
        raise _Whole("%s cannot be read as Python (%s)" % (path.name, type(exc).__name__)) from exc


def _docstrings(tree: ast.Module) -> frozenset[int]:
    owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    firsts = (node.body[0] for node in ast.walk(tree) if isinstance(node, owners) and node.body)
    return frozenset(id(first.value) for first in firsts if isinstance(first, ast.Expr))


def _names(path: Path) -> _Names:
    tree = _parse(path)
    prose = _docstrings(tree)
    imports: set[str] = set()
    strings: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(_key(alias.name.split(".")[0]) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(_key(node.module.split(".")[0]))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose:
            strings.append(node.value)
    return _Names(frozenset(imports), tuple(strings))


def _alias_node(tree: ast.Module) -> ast.Assign | ast.AnnAssign | None:
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, ast.AnnAssign) else [])
        if any(isinstance(target, ast.Name) and target.id == _ALIASES for target in targets):
            return node if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
    return None


def _aliases(tree: ast.Module) -> dict[str, str]:
    """alias -> file stem, both as `_key`s, from the conftest's `_HOOK_MODULES` (stem -> alias)."""
    node = _alias_node(tree)
    if node is None or node.value is None:
        return {}
    try:
        table = ast.literal_eval(node.value)
    except ValueError as exc:
        raise _Whole("%s is no literal table" % _ALIASES) from exc
    if not isinstance(table, dict):
        raise _Whole("%s is no literal table" % _ALIASES)
    return {_key(str(alias)): _key(str(stem)) for stem, alias in table.items()}


def _without_aliases(tree: ast.Module) -> str:
    node = _alias_node(tree)
    return ast.dump(ast.Module(body=[n for n in tree.body if n is not node], type_ignores=[]))


def _conftest_stems(path: Path, before: str | None) -> set[str]:
    """The modules a hooks/tests/conftest.py edit concerns, when only its alias table changed."""
    if before is None:
        raise _Whole("conftest.py changed")
    try:
        old = ast.parse(before)
    except (ValueError, SyntaxError) as exc:
        raise _Whole("conftest.py changed") from exc
    new = _parse(path)
    if _without_aliases(old) != _without_aliases(new):
        raise _Whole("conftest.py changed beyond %s" % _ALIASES)
    return {stem for _alias, stem in _aliases(old).items() ^ _aliases(new).items()}


def _test_files(tests: Path) -> Iterator[Path]:
    return (path for path in sorted(tests.glob("test_*.py")) if path.is_file())


def _importers(code: Path, tests: Path, wanted: set[str], aliases: Mapping[str, str]) -> set[str]:
    """``wanted`` plus every module of ``code`` (or helper in ``tests``) that imports one of them,
    at any distance."""
    modules = [*code.glob("*.py"), *(p for p in tests.glob("*.py") if not p.name.startswith("test_"))]
    graph = {_key(path.stem): {aliases.get(name, name) for name in _names(path).imports}
             for path in modules if path.is_file() and path.name != "conftest.py"}
    reached = set(wanted)
    while grown := {name for name, uses in graph.items() if name not in reached and uses & reached}:
        reached |= grown
    return reached


def _named_modules(names: _Names, aliases: Mapping[str, str], known: frozenset[str]) -> set[str]:
    """The modules a test file refers to: imported, or named by file name or bare stem in a string."""
    found = {aliases.get(name, name) for name in names.imports}
    for text in names.strings:
        found.update(_key(match) for match in _PY_NAME_RX.findall(text))
        if _key(text) in known:
            found.add(_key(text))
    return found


def _mentions(names: _Names, tokens: Iterable[str]) -> set[str]:
    return {token for token in tokens
            if any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(token), text) for text in names.strings)}


@dataclass(slots=True)
class _Change:
    """The changed files, sorted by how they select tests."""

    tests: set[Path]
    directories: set[Path]
    modules: dict[Path, set[str]]
    tokens: dict[str, bool]
    """string to look for -> whether finding it nowhere means the whole hook suite"""


def _sort(root: Path, changed: Iterable[str], before: Callable[[str], str | None]) -> _Change:
    change = _Change(set(), set(), {}, {})
    for rel in sorted(set(changed)):
        path = PurePosixPath(rel)
        if rel == "conftest.py":
            raise _Whole("conftest.py sets up every test")
        if not path.is_relative_to(_PLUGIN):
            change.tokens.setdefault(path.name, False)
            continue
        if _NOT_TESTS & set(path.parts):
            continue
        in_tests = path.parent.name == "tests"
        if path.suffix == ".py" and in_tests and path.name.startswith("test_"):
            change.tests.add(root / path)
        elif path == _HOOKS / "tests" / "conftest.py":
            stems = _conftest_stems(root / path, before(rel))
            change.modules.setdefault(root / _HOOKS, set()).update(stems)
        elif path.name == "conftest.py":
            change.directories.add(root / path.parent)
        elif path.suffix == ".py":
            code = root / (path.parent.parent if in_tests else path.parent)
            change.modules.setdefault(code, set()).add(_key(path.stem))
        if path.is_relative_to(_SKILLS) and path != _SKILLS:
            change.tokens.setdefault(path.relative_to(_SKILLS).parts[0], False)
        if path.name not in _GENERIC_NAMES and not path.name.startswith("test_"):
            # register.ts and its like are tested by `claude plugin test`, which the push gate runs.
            below_hooks = path.is_relative_to(_HOOKS) and path.suffix not in (".py", ".ts")
            change.tokens[path.name] = change.tokens.get(path.name, False) or below_hooks
    return change


def _is_guard(test: Path, known: frozenset[str]) -> bool:
    """Is ``test`` about the tree rather than one module: named after none of ``known``?"""
    subject = _key(test.stem.removeprefix("test_"))
    return test.name in _ALSO_GUARDS or not any(
        subject == module or subject.startswith(module + "_") for module in known)


def _hook_tests(root: Path, change: _Change) -> set[Path]:
    """The hook tests the change reaches, those that always run included."""
    code = root / _HOOKS
    tests = code / "tests"
    conftest = tests / "conftest.py"
    aliases = _aliases(_parse(conftest)) if conftest.is_file() else {}
    changed = change.modules.get(code, set())
    known = frozenset({_key(path.stem) for path in code.glob("*.py")} | changed)
    reached = _importers(code, tests, changed, aliases) if changed else set[str]()
    chosen: set[Path] = set()
    unnamed = {token for token, must in change.tokens.items() if must}
    orphans = set(changed)
    for path in _test_files(tests):
        names = _names(path)
        modules = _named_modules(names, aliases, known)
        mentioned = _mentions(names, change.tokens)
        unnamed -= mentioned
        if modules & reached:
            orphans.clear()
        if modules & reached or mentioned or not modules & known or _is_guard(path, known):
            chosen.add(path)
    if unnamed or orphans:
        raise _Whole("no hook test names %s" % ", ".join(sorted(unnamed or orphans)))
    return chosen


def _script_tests(code: Path, changed: set[str]) -> set[Path]:
    """The tests beside a skill's scripts that reach a changed one."""
    tests = code / "tests"
    if not tests.is_dir() and code.name == "scripts":
        tests = code.parent / "tests"
    if not tests.is_dir():
        return set()
    known = frozenset({_key(path.stem) for path in code.glob("*.py")} | changed)
    try:
        reached = _importers(code, tests, changed, {})
        return {path for path in _test_files(tests)
                if path.stem.removeprefix("test_") in reached
                or _named_modules(_names(path), {}, known) & reached}
    except _Whole:
        return {tests}


def select(root: Path, changed: Iterable[str], before: Callable[[str], str | None]) -> Selection:
    """The tests a commit changing the repo-relative paths ``changed`` runs.

    Args:
        root: The marketplace checkout; its working tree is what the tests read.
        changed: Repo-relative POSIX paths the commit ships, deleted ones included.
        before: A changed path's text at HEAD, or None when HEAD has none.

    Returns:
        Existing files and directories for pytest. Empty only when no hook test exists.
    """
    files = list(changed)
    whole = root / _HOOKS / "tests"
    try:
        change = _sort(root, files, before)
        chosen, because = _hook_tests(root, change), ""
    except _Whole as exc:
        change = _sort(root, [rel for rel in files if PurePosixPath(rel).is_relative_to(_SKILLS)], before)
        chosen, because = {whole}, str(exc)
    chosen |= change.directories
    chosen |= {path for path in change.tests if not (because and path.is_relative_to(whole))}
    for code, modules in change.modules.items():
        if code != root / _HOOKS:
            chosen |= _script_tests(code, modules)
    return Selection(tuple(sorted(path for path in chosen if path.exists())), because)
