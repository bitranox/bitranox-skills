#!/usr/bin/env python3
"""Deterministic checks over a shipped-script corpus, run BEFORE any reviewer spends a token.

Anything a script can decide, decide with a script: it covers the whole corpus in seconds, it cannot
hallucinate a quote, and it costs nothing to re-run after every fix. The hits are then fed into each
reviewer's prompt as ALREADY KNOWN, because without that 133 reviewers independently rediscover the
same 28 lines and the triage drowns in duplicates.

WHAT IS DELIBERATELY NOT HERE. The plugin's own `hooks/repo-gate.py` and `hooks/harness_checks.py`
already implement a large gate, and re-implementing any of it would create a second rule that can
drift from the one that actually blocks a commit. Already covered there, do not add it here:

    CRLF endings ............... repo_gate.check_lf_endings
    JSON parses ................ repo_gate.check_json_valid
    a package has tests ........ repo_gate.check_tests_exist / harness_checks.packages_missing_tests
    duplicate basenames ........ repo_gate.check_duplicate_basenames
    secrets and private keys ... repo_gate.check_secrets
    SKILL.md front matter ...... repo_gate.check_frontmatter / harness_checks.frontmatter_problems
    a tests dir that cannot be collected ... harness_checks.uncollectable_tests
    a registration naming a missing path ... harness_checks.registration_problems
    an unregistered hook ................... harness_checks.orphan_scripts
    retired shims, stale bytecode .......... harness_checks.shim_problems / graveyard_entries

`test_script_prepass.py` asserts no check here shares a name with a `repo_gate.check_*`, which is the
only automatic defence against that rule rotting.

Pure standard library.
"""

import argparse
import ast
import fnmatch
import io
import json
import os
import re
import sys
import textwrap
import warnings
from pathlib import Path

# A hook is launched by run-python.sh, which execs a plain python3: no venv, no PEP 723 resolution.
# So a hook may import only the standard library and its own siblings.
_STDLIB = set(getattr(sys, "stdlib_module_names", ()))

_PEP723_OPEN = re.compile(r"^#\s*///\s*script\s*$", re.M)
_PEP723_CLOSE = re.compile(r"^#\s*///\s*$", re.M)
_REQUIRES_PY = re.compile(r"requires-python\s*=\s*[\"']([^\"']+)[\"']")
_FLOOR = re.compile(r">=\s*(\d+)\.(\d+)")
# The oldest Python cell .github/workflows/ci.yml tests; a test pins the two together.
CI_MIN = "3.14"
# A quoted /tmp or /var, bare or followed by a path: `Path("/tmp") / "x"` is the same hazard as
# "/tmp/x". A longer name that merely starts with those letters ("/variable") is not.
_TMP_LITERAL = re.compile(r"[\"'](/tmp|/var)(/|[\"'])")
_FLAG_IN_TEXT = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]{1,30}")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def _source(path):
    """A file's text as Python reads it: a UTF-8 BOM stripped, undecodable bytes replaced.

    Plain `utf-8` keeps the BOM as U+FEFF, which ast.parse rejects - so a file the interpreter
    runs happily was reported as not parsing and then skipped by every AST check. Raises OSError."""
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def _parse(path):
    """The AST of a Python file, or None when it does not parse."""
    try:
        return ast.parse(_source(path))
    except (OSError, SyntaxError, ValueError):
        return None


def _lines(path):
    """Physical lines, split on CR/LF only so they carry the line numbers Python reports.

    `str.splitlines()` also splits on form feed and U+2028, numbering every later line too high."""
    try:
        text = _source(path)
    except OSError:
        return []
    return _split_lines(text)


def _split_lines(text):
    lines = _LINE_BREAK.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _read_once(rel, path):
    """One read and one parse of a target: (syntax hits, AST or None, physical lines).

    `run_prepass` hands the same tree and lines to every per-file check, so a corpus costs one
    read and one parse per file instead of one per check, and only the current file is held."""
    try:
        text = _source(path)
    except OSError as exc:
        return [(rel, 0, "unreadable: %s" % exc)], None, []
    lines = _split_lines(text)
    try:
        return [], ast.parse(text), lines
    except SyntaxError as exc:
        return [(rel, exc.lineno or 0, "does not parse: %s" % exc.msg)], None, lines
    except ValueError as exc:
        return [(rel, 0, "unreadable: %s" % exc)], None, lines


def syntax_errors(paths):
    """Every shipped example must at least parse. Returns [(rel, line, message)]."""
    out = []
    for rel, path in paths:
        out.extend(_read_once(rel, path)[0])
    return out


# A fence opener per CommonMark: three or more backticks or tildes. Any indentation is accepted,
# because a fence nested in a list item sits deeper than the three spaces a top-level one may have.
_FENCE_OPEN = re.compile(r"^( *)(`{3,}|~{3,})(.*)$")
_PYTHON_INFO = frozenset({"python", "py", "python3"})


def _fenced_blocks(lines):
    """Yield (language, first content line index, content lines) for every fenced block.

    CommonMark rules, because a scanner that miscounts fences reads prose as code or code as
    prose: a backtick opener's info string may not hold a backtick (then it is no fence at all), a
    closer is the same character at least as long with nothing after it, an unclosed block runs to
    the end of the document, and each content line loses up to the opener's own indentation."""
    i = 0
    while i < len(lines):
        match = _FENCE_OPEN.match(lines[i])
        if match is None or (match.group(2)[0] == "`" and "`" in match.group(3)):
            i += 1
            continue
        indent, fence, info = len(match.group(1)), match.group(2), match.group(3).strip()
        closer = re.compile(r"^ *%s{%d,}[ \t]*$" % (re.escape(fence[0]), len(fence)))
        end = i + 1
        while end < len(lines) and not closer.match(lines[end]):
            end += 1
        content = [line[min(indent, len(line) - len(line.lstrip(" "))):]
                   for line in lines[i + 1:end]]
        yield (info.split()[0].lower() if info else ""), i + 1, content
        i = end + 1


def _quiet_parse(src):
    """ast.parse without the SyntaxWarnings a doc's string literals raise (an invalid escape such
    as a regex's backslash-semicolon): the check asks only whether the block parses, and those
    warnings would bury the summary."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(src)


def _fragment_error(src):
    """None when the block parses as a module, a dedented excerpt, or a class body; otherwise
    the SyntaxError of the block as written.

    Docs show method bodies and indented excerpts on purpose; those parse once dedented or wrapped
    in a class, so only a block no reading can parse is reported."""
    dedented = textwrap.dedent(src)
    for candidate in (dedented, "class _Fragment:\n" + textwrap.indent(dedented, "    ")):
        try:
            _quiet_parse(candidate)
            return None
        except SyntaxError:
            continue
    try:
        _quiet_parse(src)
    except SyntaxError as exc:
        return exc
    return None


def _doctest_errors(src):
    """[(line offset in the block, message)] for each `>>>` example that does not parse."""

    import doctest  # noqa: PLC0415 - slow to import, so loaded where it is used

    out = []
    for example in doctest.DocTestParser().get_examples(textwrap.dedent(src)):
        try:
            _quiet_parse(example.source)
        except SyntaxError as exc:
            out.append((example.lineno + (exc.lineno or 1) - 1, exc.msg))
    return out


def _block_errors(src):
    """[(line offset in the block, message)] for one fenced Python block."""
    first = next((line.strip() for line in src.split("\n") if line.strip()), "")
    if first.startswith(">>>"):
        return _doctest_errors(src)
    exc = _fragment_error(src)
    return [] if exc is None else [((exc.lineno or 1) - 1, exc.msg)]


def fenced_python_syntax(paths):
    """Every ```python example in shipped Markdown must at least parse, as the .py files must.

    Returns [(rel, markdown line, message)]. A reader copies these blocks as they are, and nothing
    else ever parsed them: syntax_errors sees only .py files."""
    out = []
    for rel, path in paths:
        try:
            lines = _lines(path)
        except (OSError, ValueError) as exc:
            out.append((rel, 0, "unreadable: %s" % exc))
            continue
        for language, start, content in _fenced_blocks(lines):
            if language not in _PYTHON_INFO:
                continue
            for offset, message in _block_errors("\n".join(content)):
                out.append((rel, start + offset + 1,
                            "fenced python block does not parse: %s" % message))
    return out


def _rglob_no_junction(root, pattern):
    """What `root.rglob(pattern)` yields - every file AND directory below `root` whose NAME matches
    `pattern`, unordered - without descending into a Windows junction. rglob and os.walk both
    enter a junction (os.path.islink is False for one), so a junction pointing at an ancestor
    repeats the tree without end; a symlinked directory is listed and not entered, as rglob does.
    fnmatch.fnmatch applies the platform's case rule, as rglob does."""
    for dirpath, dirnames, filenames in os.walk(root):
        yield from (Path(dirpath, n) for n in (*dirnames, *filenames)
                    if fnmatch.fnmatch(n, pattern))
        dirnames[:] = [d for d in dirnames if not os.path.isjunction(os.path.join(dirpath, d))]


def markdown_targets(room):
    """[(rel, path)] for every Markdown file shipped under the room's skills/, minus the
    directories a skill does not ship to readers (its .skillwriter ledger, caches)."""
    skills = Path(room) / "skills"
    if not skills.is_dir():
        return []
    skip = {".skillwriter", ".pytest_cache", ".git", "node_modules", "__pycache__"}
    return [(path.relative_to(room).as_posix(), path)
            for path in sorted(_rglob_no_junction(skills, "*.md"))
            if not skip.intersection(path.relative_to(skills).parts)]


_IMPORT_ERROR_CATCHERS = frozenset({"ImportError", "ModuleNotFoundError", "Exception",
                                    "BaseException"})
_TRY_NODES = tuple(t for t in (ast.Try, getattr(ast, "TryStar", None)) if t is not None)


def _catches_import_error(handler):
    """True when this except clause would catch a failed import."""
    if handler.type is None:
        return True
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    for kind in kinds:
        name = kind.id if isinstance(kind, ast.Name) else getattr(kind, "attr", "")
        if name in _IMPORT_ERROR_CATCHERS:
            return True
    return False


def _is_guard(node):
    """A lazy scope (function or class body), or a try: whose handlers catch ImportError.

    A try: with only `except ValueError` or only `finally` still lets ModuleNotFoundError out,
    so counting every try: as a fallback hid exactly the crash this check exists to find."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return True
    return isinstance(node, _TRY_NODES) and any(_catches_import_error(h) for h in node.handlers)


def _guarded_nodes(tree):
    """Every node sitting inside an ImportError-catching try: or a function/class body.

    An import there is conditional or lazy, which is exactly the shape the fail-open rule wants,
    so it must not be reported as unguarded."""
    guarded = set()
    for node in ast.walk(tree):
        if _is_guard(node):
            for child in ast.walk(node):
                if child is not node:
                    guarded.add(id(child))
    return guarded


def unguarded_third_party_imports(paths, siblings=()):
    """A non-stdlib import at module level with no try/except, in something that gets no provisioning.

    AST, never grep: a line-prefix grep over this tree matches docstring prose that merely starts
    with the word `from`."""
    siblings = _sibling_names(siblings)
    out = []
    for rel, path in paths:
        tree = _parse(path)
        if tree is not None:
            out.extend(_unguarded_imports_in(rel, tree, siblings))
    return out


def _sibling_names(siblings):
    return {str(s).replace("-", "_") for s in siblings}


def _unguarded_imports_in(rel, tree, siblings):
    out = []
    guarded = _guarded_nodes(tree)
    for node in ast.walk(tree):
        if id(node) in guarded:
            continue
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [] if node.level else [(node.module or "").split(".")[0]]
        else:
            continue
        for name in names:
            if name and name not in _STDLIB and name.replace("-", "_") not in siblings:
                out.append((rel, node.lineno,
                            "module-level import of non-stdlib '%s' with no ImportError "
                            "fallback" % name))
    return out


def _call_name(node):
    """`subprocess.run` / `run` for a Call node, or ''."""
    func = node.func
    if isinstance(func, ast.Attribute):
        base = func.value.id if isinstance(func.value, ast.Name) else ""
        return ("%s.%s" % (base, func.attr)).strip(".")
    return func.id if isinstance(func, ast.Name) else ""


def subprocess_text_without_encoding(paths):
    """`text=True` with no `encoding=`: decodes with the machine's locale codec.

    Fails differently on each platform and never on the author's: Windows decodes in a reader thread
    so stdout comes back None, POSIX raises past handlers that only catch OSError."""
    out = []
    for rel, path in paths:
        tree = _parse(path)
        if tree is not None:
            out.extend(_text_without_encoding_in(rel, tree))
    return out


_SUBPROCESS_CALLS = frozenset({"run", "Popen", "check_output", "subprocess.run",
                               "subprocess.Popen", "subprocess.check_output"})


def _text_without_encoding_in(rel, tree):
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in _SUBPROCESS_CALLS:
            continue
        kw = {k.arg for k in node.keywords if k.arg}
        textish = {"text", "universal_newlines"} & kw
        if textish and "encoding" not in kw:
            out.append((rel, node.lineno,
                        "subprocess with %s and no encoding= (locale-codec decode)"
                        % sorted(textish)[0]))
    return out


_PLATFORM_ATTRS = frozenset({("os", "name"), ("sys", "platform")})


def _reads_platform(node):
    """True when this node reads `os.name`, `sys.platform`, or calls `platform.system()`."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return (node.value.id, node.attr) in _PLATFORM_ATTRS
    if isinstance(node, ast.Call):
        func = node.func
        return (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                and func.value.id == "platform" and func.attr in ("system", "machine"))
    return False


def _names_windows_or_posix(node):
    """True when a string literal in this node names Windows or POSIX.

    Only those two sides decide X_OK. A `sys.platform == "darwin"` branch tests the platform but
    leaves Windows falling through to the os.access call, so it must not count as a guard."""
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            value = n.value.lower()
            if value in ("nt", "posix", "cygwin", "msys") or value.startswith("win"):
                return True
    return False


def _platform_test(node):
    """True when this node TESTS for Windows or POSIX, rather than merely mentioning a platform.

    Two shapes: a comparison somewhere containing a platform read (`os.name == "posix"`,
    `platform.system() == "Windows"`), and a method call ON a platform read
    (`sys.platform.startswith("win")`) - either way against a Windows or POSIX value. Whether the
    test actually guards a given call is decided separately, by `_platform_guarded_nodes`."""
    if isinstance(node, ast.Compare):
        return any(_reads_platform(n) for n in ast.walk(node)) and _names_windows_or_posix(node)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return _reads_platform(node.func.value) and _names_windows_or_posix(node)
    return False


_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
_BLOCK_EXITS = (ast.Return, ast.Raise, ast.Continue, ast.Break)
_PROCESS_EXITS = frozenset({"sys.exit", "exit", "quit", "os._exit"})


def _own_nodes(scope):
    """Every node of `scope` that is not inside a nested function, lambda or class."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _platform_flags(scope):
    """Names this scope assigns from a platform test, e.g. `on_posix = os.name == "posix"`.

    Scoped to the assigning function: a parameter that merely shares the name in another function
    carries no platform test, and this rule's only job is to SUPPRESS a finding."""
    names = set()
    for node in _own_nodes(scope):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and any(
                _platform_test(n) for n in ast.walk(node.value)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(t.id for t in targets if isinstance(t, ast.Name))
    return names


def _tests_platform(expr, flags):
    """True when `expr` contains a platform test, or reads a name assigned from one."""
    return any(_platform_test(n) or (isinstance(n, ast.Name) and n.id in flags)
               for n in ast.walk(expr))


def _always_leaves(block):
    """True when a statement block ends by returning, raising, continuing, breaking or exiting."""
    if not block:
        return False
    last = block[-1]
    if isinstance(last, _BLOCK_EXITS):
        return True
    return (isinstance(last, ast.Expr) and isinstance(last.value, ast.Call)
            and _call_name(last.value) in _PROCESS_EXITS)


def _mark(guarded, nodes):
    for node in nodes:
        guarded.update(id(n) for n in ast.walk(node))


def _child_blocks(stmt):
    """The statement lists nested in `stmt`: bodies, else/finally blocks, handler and case bodies."""
    for _field, value in ast.iter_fields(stmt):
        if not isinstance(value, list) or not value:
            continue
        if isinstance(value[0], ast.stmt):
            yield value
            continue
        for item in value:
            body = getattr(item, "body", None)
            if isinstance(body, list):
                yield body


def _guard_block(block, flags, guarded):
    """Mark what runs only after, or inside, a platform branch of this block.

    Dominance, not presence: a platform `if` guards its own branches, and guards the REST of this
    block only when one of its branches always leaves it. A call before the test, or after a branch
    that falls through, still runs on Windows. Nested functions start over with their own flags."""
    shielded = False
    for stmt in block:
        if shielded:
            _mark(guarded, [stmt])
            continue
        if isinstance(stmt, ast.If) and _tests_platform(stmt.test, flags):
            _mark(guarded, stmt.body + stmt.orelse)
            shielded = _always_leaves(stmt.body) or _always_leaves(stmt.orelse)
            continue
        inner = flags | _platform_flags(stmt) if isinstance(stmt, _SCOPES) else flags
        for child in _child_blocks(stmt):
            _guard_block(child, inner, guarded)


def _platform_guarded_nodes(tree):
    """ids of every node that runs only on a platform the code has already tested for.

    Structural, never a substring of the dumped AST. The substring form suppressed real defects
    three ways: `"posix" in source` matched a DOCSTRING saying "only meaningful on posix", or a
    parameter named `posix`; and `attr='name' and id='os'` matched an unrelated `os.path.join(f.name)`.
    Every one of those reads as a guard while the `os.access(X_OK)` under it is genuinely unguarded,
    and this function's only job is to SUPPRESS a finding - so a loose rule here is silent.

    Three guard shapes count: a platform `if` (its branches, and the rest of the block when a branch
    always leaves), a conditional expression whose test is a platform test, and a boolean operation
    with a platform test among its operands. `harness_checks.is_executable` is the reference shape:
    `on_posix = (os.name == "posix") if posix is None else posix`, then `if not on_posix: return
    False` before ever reaching os.access, so its X_OK call is correct and reporting it is a false
    positive."""
    guarded = set()
    _guard_block(tree.body, _platform_flags(tree), guarded)
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, _SCOPES)]:
        flags = _platform_flags(tree) | _platform_flags(scope)
        for node in _own_nodes(scope):
            if isinstance(node, ast.IfExp) and _tests_platform(node.test, flags):
                _mark(guarded, [node.body, node.orelse])
            elif isinstance(node, ast.BoolOp) and any(_tests_platform(v, flags)
                                                      for v in node.values):
                _mark(guarded, node.values)
    return guarded


def os_access_x_ok(paths, allow=()):
    """An UNGUARDED `os.access(p, os.X_OK)` reports True for every file on Windows.

    The concept does not exist there, so the branch under it is dead and the check silently stops
    checking. A call that runs only after, or inside, a Windows/POSIX test is fine and is not
    reported; see `_platform_guarded_nodes` for what counts."""
    allow = set(allow)
    out = []
    for rel, path in paths:
        if rel in allow:
            continue
        tree = _parse(path)
        if tree is not None:
            out.extend(_x_ok_in(rel, tree))
    return out


def _x_ok_in(rel, tree):
    out = []
    guarded = _platform_guarded_nodes(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in ("os.access", "access"):
            continue
        if id(node) in guarded:
            continue
        if any(_names_x_ok(arg) for arg in node.args[1:]):
            out.append((rel, node.lineno,
                        "unguarded os.access(..., os.X_OK) is always True on Windows"))
    return out


def _names_x_ok(arg):
    """True when a mode argument includes X_OK in any spelling: `os.X_OK`, a bare `X_OK` from
    `from os import X_OK`, or either inside an OR (`os.X_OK | os.R_OK`)."""
    for n in ast.walk(arg):
        if isinstance(n, ast.Attribute) and n.attr == "X_OK":
            return True
        if isinstance(n, ast.Name) and n.id == "X_OK":
            return True
    return False


def shlex_on_paths(paths, allow=()):
    """`shlex` in POSIX mode eats the backslashes out of a Windows path. Reported as a lead."""
    allow = set(allow)
    out = []
    for rel, path in paths:
        if rel in allow:
            continue
        tree = _parse(path)
        if tree is not None:
            out.extend(_shlex_in(rel, tree))
    return out


def _shlex_in(rel, tree):
    return [(rel, node.lineno, "shlex in POSIX mode eats backslashes in a Windows path (lead)")
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _call_name(node) in ("shlex.split", "shlex.quote")]


def hardcoded_tmp(paths):
    """A literal /tmp or /var path is drive-relative on Windows."""
    out = []
    for rel, path in paths:
        out.extend(_tmp_literals_in(rel, _lines(path)))
    return out


def _tmp_literals_in(rel, lines):
    out = []
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("#"):
            continue
        if _TMP_LITERAL.search(line):
            out.append((rel, n, "hard-coded POSIX path literal (drive-relative on Windows)"))
    return out


def pep723_block(path):
    """The text of a script's PEP 723 inline metadata block, or ''."""
    return _pep723_block_of(_lines(path))


def _pep723_block_of(lines):
    text = "\n".join(lines)
    opened = _PEP723_OPEN.search(text)
    if not opened:
        return ""
    closed = _PEP723_CLOSE.search(text, opened.end())
    return text[opened.end():closed.start()] if closed else ""


def pep723_problems(paths, ci_min=CI_MIN, hook_kinds=()):
    """A hook must carry NO PEP 723 block, and no script may demand MORE than CI's oldest cell.

    A hook is launched by `run-python.sh`, which resolves nothing, so inline metadata on one is a
    claim the runtime never honours.

    On floors: ci.yml states CI_MIN is the supported minimum and that shipped scripts declare their
    own floors, so a floor BELOW that is a deliberate, wider promise and is correct. Only a floor
    ABOVE ci_min is a defect - that script cannot run on the oldest cell CI tests."""
    minimum = _ci_floor(ci_min)
    hook_rels = set(hook_kinds)
    out = []
    for rel, path in paths:
        out.extend(_pep723_in(rel, _lines(path), (ci_min, minimum), hook_rels))
    return out


def _ci_floor(ci_min):
    return tuple(int(p) for p in ci_min.split("."))


def _pep723_in(rel, lines, ci, hook_rels):
    """`ci` is (ci_min as written, ci_min as a version tuple)."""
    ci_min, minimum = ci
    block = _pep723_block_of(lines)
    if not block:
        return []
    if rel in hook_rels:
        return [(rel, 1, "a hook carries PEP 723 metadata, but run-python.sh resolves none")]
    found = _REQUIRES_PY.search(block)
    if not found:
        return []
    floor = _FLOOR.search(found.group(1))
    if floor and (int(floor.group(1)), int(floor.group(2))) > minimum:
        return [(rel, 1, "requires-python floor %s is ABOVE the CI minimum %s, so the "
                         "oldest cell cannot run it" % (found.group(1), ci_min))]
    return []


def per_file_test_module(paths, test_roots=()):
    """A shipped script with no test module naming its stem. A LEAD: coverage may live elsewhere.

    Distinct from `repo_gate.check_tests_exist`, which asks the question per PACKAGE and passes as
    long as the package has any tests at all.

    "Names" means a real reference, never a substring: a `test_<stem>.py` file, an import of the
    stem, the literal `<stem>.py`, or the stem as a quoted string IN A LOADER - the first argument of
    a call whose name says it loads or imports (`load_script("batch_convert")`,
    `importlib.import_module("x")`), or a string-to-string entry of an alias map (a hyphenated
    hook's `{"my-guard": "my_guard"}`) - which is why conftest.py files are read too. A substring
    test let every short stem pass - `check.py` was "covered" by an unrelated `test_check_output` -
    and so did ANY quoted string: `mode="check"` in an unrelated test covered `check.py`."""
    corpus, files, loaded = [], set(), set()
    for root in test_roots:
        for pattern in ("test_*.py", "conftest.py"):
            for path in _rglob_no_junction(Path(root), pattern):
                files.add(path.name)
                text = _source(path)
                corpus.append(text)
                loaded.update(_loader_strings(text))
    blob = "\n".join(corpus)
    out = []
    for rel, _path in paths:
        if not str(rel).endswith(".py"):
            continue
        stem = Path(rel).stem
        if not _test_names(stem, files, blob, loaded):
            out.append((rel, 0, "no test module anywhere names '%s' (lead: coverage may be "
                                "indirect)" % stem))
    return out


_LOADER_WORDS = ("load", "import", "spec")


def _loader_strings(text):
    """Strings a test module hands to a loader: a loader call's first argument, an alias-map entry.

    A loader call is one whose function name contains load, import or spec. An alias-map entry is a
    dict item whose key AND value are both strings, from a dict that is itself the RIGHT-HAND SIDE
    of an assignment (`_HOOK_MODULES = {"my-guard": "my_guard", ...}`, as hooks/tests/conftest.py
    has it) - both sides count then, because the map may run stem-to-alias or alias-to-stem. A dict
    literal used inline, never bound to a name (`assert {"check": "ok"}`), is not a loader's alias
    map - it is an incidental mapping (an expected-output table, a CLI choice-to-label map), and
    without the assignment check BOTH its strings wrongly read as loaded. A test module that does
    not parse contributes nothing here."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return set()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and _is_str(node.args[0]):
            if any(word in _call_name(node).lower() for word in _LOADER_WORDS):
                out.add(node.args[0].value)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Dict):
            for key, value in zip(node.value.keys, node.value.values):
                if _is_str(key) and _is_str(value):
                    out.update((key.value, value.value))
    return out


def _is_str(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _test_names(stem, test_files, blob, loaded=frozenset()):
    """True when a test module is named for `stem`, imports it, names `<stem>.py`, or loads it."""
    for name in {stem, stem.replace("-", "_")}:
        if "test_%s.py" % name in test_files:
            return True
        word = r"(?<![\w-])%s(?![\w-])" % re.escape(name)
        if re.search(r"^[ \t]*(?:import|from)[ \t][^\n#]*" + word, blob, re.M):
            return True
        if re.search(r"(?<![\w-])%s\.py(?!\w)" % re.escape(name), blob):
            return True
        if name in loaded:
            return True
    return False


def _run(cmd, cwd, timeout=20):
    """Default subprocess seam, injectable so the tests never spawn anything."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def argparse_flags_vs_docs(targets, room, docs_text, run=_run, unmeasured=None):
    """Flags the shipped documentation names that `--help` does not accept.

    A manual instrument, deliberately NOT one of `run_prepass`'s checks: it executes every target
    with `--help`, and the sweep's own rule is that a script whose name says it mutates a host is
    never run. Call it by hand over a vetted target list.

    A non-zero exit or a timeout is UNMEASURED, never a finding: plenty of these cannot run in a
    room with no host, no browser and no network. When `unmeasured` (a list) is passed, every such
    target is appended as (rel, reason) - the same out-parameter convention js_parse uses - so a
    caller can tell "measured and clean" from "could not run anywhere" instead of the two reading
    identically as zero hits."""
    out = []
    for rel in targets:
        documented = set(_FLAG_IN_TEXT.findall(docs_text.get(rel, "")))
        if not documented:
            continue
        try:
            proc = run([sys.executable, rel, "--help"], room)
        except Exception as exc:
            if unmeasured is not None:
                unmeasured.append((rel, "could not be launched (%s)" % exc.__class__.__name__))
            continue                                     # UNMEASURED: could not even launch it
        if proc.returncode != 0:
            if unmeasured is not None:
                unmeasured.append((rel, "--help exited %d" % proc.returncode))
            continue                                     # UNMEASURED: no parser, or it needs stdin
        offered = set(_FLAG_IN_TEXT.findall(proc.stdout or ""))
        for flag in sorted(documented - offered):
            out.append((rel, 0, "documentation names %s but --help does not offer it" % flag))
    return out


def js_parse(paths, run=_run, room=".", unmeasured=None):
    """`node --check` over each JS file. The only mechanical check for the JS.

    A file node could not judge is UNMEASURED, never clean, and is appended to `unmeasured` as
    (rel, reason) when a list is passed: every file when node cannot be launched at all (it is not
    on PATH), or the one file whose check timed out. Hits already found are kept either way - a
    timeout on the last file used to discard every earlier failure and report a clean zero."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    unmeasured = [] if unmeasured is None else unmeasured
    paths = list(paths)
    out = []
    for index, (rel, _path) in enumerate(paths):
        try:
            proc = run(["node", "--check", rel], room)
        except subprocess.TimeoutExpired:
            unmeasured.append((rel, "node --check timed out"))
            continue
        except OSError as exc:
            reason = "node could not be launched (%s)" % exc.__class__.__name__
            unmeasured.extend((r, reason) for r, _p in paths[index:])
            break
        if proc.returncode != 0:
            out.append((rel, 0, "node --check fails: %s" % (proc.stderr or "").strip()[:200]))
    return out


def _unmeasured_note(unmeasured):
    """The summary-line suffix for files a check could not judge, or ''."""
    if not unmeasured:
        return ""
    reasons = sorted({reason for _rel, reason in unmeasured})
    return ", UNMEASURED for %d file(s): %s" % (len(unmeasured), "; ".join(reasons))


CHECKS = {
    "syntax_errors": syntax_errors,
    "fenced_python_syntax": fenced_python_syntax,
    "unguarded_third_party_imports": unguarded_third_party_imports,
    "subprocess_text_without_encoding": subprocess_text_without_encoding,
    "os_access_x_ok": os_access_x_ok,
    "shlex_on_paths": shlex_on_paths,
    "hardcoded_tmp": hardcoded_tmp,
    "pep723_problems": pep723_problems,
    "per_file_test_module": per_file_test_module,
    "js_parse": js_parse,
}

# A hit that is a SETTLED FACT and a hit that is a LEAD need opposite instructions, and a single
# ALREADY KNOWN - DO NOT RE-REPORT block gives them the same one. `text=True` with no encoding is
# settled: it is wrong wherever it appears and one line names the fix. `shlex.split` on a path and
# "no test module names this stem" are not: whether either is a defect depends on what the code
# does with the result, which is exactly the judgement the reviewer exists to make. Suppressing
# those silences the only reader who can answer, in the files most likely to hold a real defect.
LEAD_CHECKS = frozenset({"shlex_on_paths", "per_file_test_module"})


def group_by_file(hits):
    """{rel: ["line N: message", ...]} - the shape a reviewer prompt interpolates."""
    out = {}
    for rel, line, message in hits:
        out.setdefault(rel, []).append("line %d: %s" % (line, message) if line else message)
    return out


def _per_file_hits(py, hooks, siblings, ci_min):
    """The per-file checks' hits over `py`, each file read and parsed ONCE.

    File-major on purpose: a check-major loop re-read and re-parsed every file once per check,
    and holding every tree to avoid that would grow with the corpus. Only the current file's text
    and tree are alive at a time; each list keeps the file order its own check would produce."""
    names = ("syntax_errors", "unguarded_third_party_imports", "subprocess_text_without_encoding",
             "os_access_x_ok", "shlex_on_paths", "hardcoded_tmp", "pep723_problems")
    hits = {name: [] for name in names}
    ci = (ci_min, _ci_floor(ci_min))
    for rel, path in py:
        syntax, tree, lines = _read_once(rel, path)
        hits["syntax_errors"].extend(syntax)
        if tree is not None:
            if rel in hooks:
                hits["unguarded_third_party_imports"].extend(
                    _unguarded_imports_in(rel, tree, siblings))
            hits["subprocess_text_without_encoding"].extend(_text_without_encoding_in(rel, tree))
            hits["os_access_x_ok"].extend(_x_ok_in(rel, tree))
            hits["shlex_on_paths"].extend(_shlex_in(rel, tree))
        hits["hardcoded_tmp"].extend(_tmp_literals_in(rel, lines))
        hits["pep723_problems"].extend(_pep723_in(rel, lines, ci, hooks))
    return hits


def run_prepass(room, targets, ci_min=CI_MIN, vendored=(), run=_run, unmeasured=None):
    """Every deterministic check over the enumerated corpus.

    Returns (facts_per_file, leads_per_file, summary_lines). The two maps carry opposite
    instructions to a reviewer, so they must not be merged - see LEAD_CHECKS.

    `unmeasured`, when passed, is filled in place with {check_name: [(rel, reason), ...]} for
    every file a check could not judge (js_parse when node is absent or times out) - the same
    out-parameter shape js_parse itself uses. A caller that needs this machine-readable, such as
    `_scan`'s --json branch, passes a dict; one that only wants the human summary line can ignore
    it, since every entry is already folded into `summary` via `_unmeasured_note`.

    `vendored` is the corpus that is deliberately kept OUT of the reviewer sweep, because fixing a
    defect in upstream sample code diverges our copy from upstream. It still gets `ast.parse`: that
    is the one property we own whatever upstream says, and without it those files were the only
    shipped Python in the plugin that nothing checked at all. Nothing else is run over them, and
    they reach no reviewer prompt - the hits are for the operator reading the summary.

    `run` is the subprocess seam `js_parse` uses for `node --check` over the JS targets. A file it
    could not judge is named UNMEASURED on its summary line, so "0 hit(s)" there means checked."""
    room = Path(room)
    py = [(rel, room / rel) for rel, _k in targets if rel.endswith(".py")]
    js = [(rel, room / rel) for rel, _k in targets if rel.endswith(".js")]
    hooks = frozenset(rel for rel, kind in targets if kind in ("hook", "hook-lib"))
    siblings = [p.stem for p in _rglob_no_junction(room, "*.py")]
    test_roots = [d for d in _rglob_no_junction(room, "tests") if d.is_dir()]
    vendored_py = [(rel, room / rel) for rel, _k in vendored if rel.endswith(".py")]
    per_file = _per_file_hits(py, hooks, _sibling_names(siblings), ci_min)
    per_file["syntax_errors"].extend(syntax_errors(vendored_py))

    facts, leads, summary = [], [], []
    unmeasured = {} if unmeasured is None else unmeasured
    unmeasured.setdefault("js_parse", [])
    for name, fn in (("syntax_errors", lambda: per_file["syntax_errors"]),
                     ("fenced_python_syntax",
                      lambda: fenced_python_syntax(markdown_targets(room))),
                     ("unguarded_third_party_imports",
                      lambda: per_file["unguarded_third_party_imports"]),
                     ("subprocess_text_without_encoding",
                      lambda: per_file["subprocess_text_without_encoding"]),
                     ("os_access_x_ok", lambda: per_file["os_access_x_ok"]),
                     ("shlex_on_paths", lambda: per_file["shlex_on_paths"]),
                     ("hardcoded_tmp", lambda: per_file["hardcoded_tmp"]),
                     ("pep723_problems", lambda: per_file["pep723_problems"]),
                     ("per_file_test_module", lambda: per_file_test_module(py, test_roots)),
                     ("js_parse", lambda: js_parse(js, run=run, room=room,
                                                   unmeasured=unmeasured["js_parse"]))):
        found = fn()
        (leads if name in LEAD_CHECKS else facts).extend(found)
        summary.append("%-34s %d hit(s)%s%s" % (name, len(found),
                                                " (lead)" if name in LEAD_CHECKS else "",
                                                _unmeasured_note(unmeasured.get(name))))
    return group_by_file(facts), group_by_file(leads), summary


def vendored_targets(audit_skills, room):
    """The vendored corpus: everything the reviewer sweep excludes, and nothing it includes.

    Derived as a set difference rather than by re-testing each path, so it cannot disagree with
    `script_targets`' own exclusion rule - which is the rule that decides who gets a reviewer."""
    reviewed = {rel for rel, _k in audit_skills.script_targets(room)}
    return [(rel, kind) for rel, kind in audit_skills.script_targets(room, include_vendored=True)
            if rel not in reviewed]


def _tolerant_stdio():
    """Replace, rather than crash on, a character a cp1252 console cannot encode."""
    for stream in (sys.stdout, sys.stderr):
        if not isinstance(stream, io.TextIOWrapper):
            continue
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def room_problem(room):
    """Why `room` is not a plugin dir to scan, or '' when it is.

    A missing path, a file, or a skill dir enumerates zero targets, and zero targets printed a
    clean "0 hits" report with exit 0 - indistinguishable from a corpus that really is clean."""
    room = Path(room)
    if not room.is_dir():
        return "%s is not a directory" % room
    if not (room / "hooks").is_dir() and not (room / "skills").is_dir():
        return "%s has neither hooks/ nor skills/ - pass the plugin dir itself" % room
    return ""


def _envelope(ok, data, skipped, error=None):
    """The plugin-wide --json shape: {ok, command, data, skipped}, plus `error` on a failure.
    ok means 'ran without error'; hits are data, never a reason for ok to be false."""
    env = {"ok": ok, "command": "script_prepass", "data": data, "skipped": skipped}
    if error is not None:
        env["error"] = error
    return json.dumps(env, indent=2, sort_keys=True)


def _refuse(args, message):
    print("script_prepass: %s" % message, file=sys.stderr)
    if args.json:
        print(_envelope(False, {}, [], error=message))
    return 2


def main(argv=None):
    """Exit 0 after a scan (hits or not: a report), 2 when the room is refused or the scan
    crashes. Under --json every exit prints the envelope, the exit-2 one with ok false."""

    import traceback  # noqa: PLC0415 - slow to import, so loaded where it is used

    _tolerant_stdio()
    ap = argparse.ArgumentParser(
        description="Deterministic pre-pass over a shipped-script corpus.",
        epilog="Exit codes: 0 the scan ran (with or without hits); 2 refused or crashed. "
               "--json prints {ok, command, data, skipped} on every exit.")
    ap.add_argument("--room", required=True, help="the room's plugin dir")
    ap.add_argument("--json", action="store_true",
                    help="emit the envelope {ok, command, data: {facts, leads, unmeasured}, "
                         "skipped}")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    problem = room_problem(args.room)
    if problem:
        return _refuse(args, problem)
    try:
        return _scan(args)
    except Exception as exc:
        traceback.print_exc()
        return _refuse(args, "crashed before a result (exit 2): %s: %s"
                       % (type(exc).__name__, exc))


def _scan(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import audit_skills  # noqa: PLC0415 - sibling script, resolved from this file's own dir

    targets = audit_skills.script_targets(args.room)
    unmeasured = {}
    facts, leads, summary = run_prepass(args.room, targets,
                                        vendored=vendored_targets(audit_skills, args.room),
                                        unmeasured=unmeasured)
    if args.json:
        skipped = ["%s: %s: %s" % (check, entry[0], entry[1] if len(entry) > 1 else "")
                   for check, entries in sorted(unmeasured.items()) for entry in entries]
        print(_envelope(True, {"facts": facts, "leads": leads, "unmeasured": unmeasured},
                        skipped))
        return 0
    for line in summary:
        print(line)
    print("TOTAL: %d target(s) scanned, %d file(s) with a settled hit, %d with a lead"
          % (len(targets), len(facts), len(leads)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
