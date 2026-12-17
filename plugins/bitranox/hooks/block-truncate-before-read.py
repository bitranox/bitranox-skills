#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell) guard: a Python program that opens a file for writing BEFORE it reads it back.

`open(X, 'w')` truncates the file the moment it is called. In

    open(X, 'w').write(fix(open(X).read()))

the receiver `open(X, 'w')` is evaluated before the argument, so the read sees an empty file and
the program writes back what `fix("")` returns, with exit 0. A `with open(X, 'w') as f:` whose body
reads X, or a later item of the same `with` that opens X for reading, does the same. Each recorded
case emptied a large tracked working file and needed a recovery from file history.

What is refused: a program a Python interpreter runs from this command - a heredoc it reads as its
program (`python3 - <<EOF`, the same detection block-index-splice uses) or a `python3 -c '...'`
argument - in which a write-mode open of a path (`open(P, 'w'|'w+'|'wb'|...)` or `<path>.open('w')`)
is evaluated before a read of the SAME path expression (`open(P)`, `open(P, 'r')`,
`Path(P).read_text()`, `p.read_bytes()`, ...). "Before" means: the write-open is the receiver of a
method call whose arguments read the path, or a `with` item whose body or later items read it.

Decisions:

- `Path(P).write_text(fix(Path(P).read_text()))` is NOT refused: the arguments are evaluated
  before `write_text` opens the file, so it reads the old content (measured: the file came back
  upper-cased, while the `open(P, 'w').write(...)` shape came back empty). Refusing it would
  push the safe shape away. Likewise `json.dump(json.load(open(P)), open(P, 'w'))` reads first
  and is let through.
- Paths are paired by their expression text (the same name, the same literal, the same call), so
  `open(a, 'w')` beside a read of `b` that names the same file is not seen. Missing that case costs
  what the guard did not exist to prevent; pairing by guess would refuse correct programs.
- A script AUTHORED with Write/Edit or `cat > f.py <<EOF` and run later is not read: the program a
  command runs from a file is not in the command.
- Append mode (`'a'`) does not truncate and is not a write-open here.
- PRICED 2026-12-11 by replaying 267,424 recorded Bash calls: it refused exactly one, the prepend
  one-liner `open(p,'w').write(open(S).read()+'\n'+open(p).read())` that cut a large tracked
  decision log to a few lines. The other recorded losses went through a helper reading and writing
  two path names, which this pairing by text does not see.

Exit 2 through `shell_text.refuse`; every other path, any error included, exits 0. Pure standard
library. ASCII only.
"""

import ast
import json
import shlex
import sys
import warnings

from hook_event import parse_pre_tool_use
import shell_text
import splice_span

__all__ = ["assess", "main", "programs_in", "truncating_reads"]

_READ_METHODS = frozenset({"read_text", "read_bytes"})
_PATH_NAMES = frozenset({"Path", "PurePath", "PosixPath", "WindowsPath"})


def _path_key(node):
    """The text naming a file: the argument of `Path(x)`, else the expression itself."""
    if (isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords
            and ((isinstance(node.func, ast.Name) and node.func.id in _PATH_NAMES)
                 or (isinstance(node.func, ast.Attribute) and node.func.attr in _PATH_NAMES))):
        node = node.args[0]
    return ast.dump(node)


def _mode(call, at):
    """An open call's mode (positional `at` or `mode=`): '' when absent, None when unknown."""
    if len(call.args) > at:
        mode = call.args[at]
    else:
        mode = next((kw.value for kw in call.keywords if kw.arg == "mode"), None)
        if mode is None:
            return ""
    return mode.value if isinstance(mode, ast.Constant) and isinstance(mode.value, str) else None


def _opened(node):
    """(path key, mode) when `node` is `open(P, ...)` or `<path>.open(...)`, else None."""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name) and func.id == "open" and node.args:
        return _path_key(node.args[0]), _mode(node, 1)
    if isinstance(func, ast.Attribute) and func.attr == "open":
        return _path_key(func.value), _mode(node, 0)
    return None


def _write_open_key(node):
    """The path key when `node` opens a file in a truncating mode ('w' or 'x' style)."""
    opened = _opened(node)
    if opened is None or opened[1] is None:
        return None
    key, mode = opened
    return key if "w" in mode else None


def _read_keys(tree):
    """Path keys every read inside `tree` names: a reading open, `.read_text()`, `.read_bytes()`."""
    keys = set()
    for node in ast.walk(tree):
        opened = _opened(node)
        if opened is not None and opened[1] is not None and ("r" in opened[1] or opened[1] == ""):
            keys.add(opened[0])
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr in _READ_METHODS):
            keys.add(_path_key(node.func.value))
    return keys


def _receiver_truncations(node):
    """A write-open used as the receiver of a call whose arguments read the same path."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
        return []
    key = _write_open_key(node.func.value)
    if key is None:
        return []
    argument_reads = set()
    for arg in [*node.args, *(kw.value for kw in node.keywords)]:
        argument_reads |= _read_keys(arg)
    return [node] if key in argument_reads else []


def _with_truncations(node):
    """A `with` item opening a path for writing whose later items or body read that path."""
    if not isinstance(node, (ast.With, ast.AsyncWith)):
        return []
    for at, item in enumerate(node.items):
        key = _write_open_key(item.context_expr)
        if key is None:
            continue
        later = set()
        for rest in node.items[at + 1:]:
            later |= _read_keys(rest.context_expr)
        for stmt in node.body:
            later |= _read_keys(stmt)
        if key in later:
            return [node]
    return []


def truncating_reads(program):
    """The source lines of `program` that open a file for writing before reading it back.

    Examples:
        >>> truncating_reads("open(p, 'w').write(open(p).read().upper())\\n")
        ["open(p, 'w').write(open(p).read().upper())"]
        >>> truncating_reads("Path(p).write_text(Path(p).read_text().upper())\\n")
        []
        >>> truncating_reads("s = open(p).read()\\nopen(p, 'w').write(s.upper())\\n")
        []
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(program or "")
    except (SyntaxError, ValueError):
        return []
    lines = (program or "").split("\n")
    found = []
    for node in ast.walk(tree):
        for hit in _receiver_truncations(node) + _with_truncations(node):
            found.append(lines[hit.lineno - 1].strip())
    return list(dict.fromkeys(found))


def _c_programs(command):
    """The `-c` arguments of every Python interpreter call in `command`."""
    programs = []
    for _at, segment in shell_text.iter_segments(shell_text.strip_heredoc_bodies(command), "Bash"):
        try:
            words = shlex.split(segment)
        except ValueError:
            continue
        for at, word in enumerate(words[:-1]):
            if splice_span._INTERPRETER.search(word) and "-c" in words[at + 1:at + 3]:
                index = words.index("-c", at + 1)
                if index + 1 < len(words):
                    programs.append(words[index + 1])
                break
    return programs


def programs_in(command):
    """Every Python program `command` runs from its own text: heredoc programs, `-c` arguments."""
    return splice_span.programs_run_by(command) + _c_programs(command)


def assess(command, tool_name="Bash"):
    """The refusal message for `command`, or None when it may run. PURE.

    Examples:
        >>> assess("git status") is None
        True
    """
    if tool_name != "Bash" or not command or "open" not in command:
        return None
    hits = [line for program in programs_in(command) for line in truncating_reads(program)]
    if not hits:
        return None
    return "\n".join([
        "BLOCKED: this Python program opens a file for writing before it reads that file back.",
        "`open(P, 'w')` truncates at once, so the read sees an empty file and the program writes",
        "back what it computed from nothing, with exit 0:",
        "",
        *("  " + line[:160] for line in hits),
        "",
        "Read first, check, then write, in separate statements:",
        "  s = Path(P).read_text(encoding='utf-8')",
        "  assert s, 'empty input'",
        "  Path(P).write_text(fix(s), encoding='utf-8')",
    ])


def main():
    try:
        event = parse_pre_tool_use(json.load(sys.stdin))
    except ValueError:                                   # no or invalid stdin: nothing to judge
        return 0
    if event is None:
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    message = assess(command, event.get("tool_name") or "")
    return shell_text.refuse(message) if message else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - a broken guard never wedges a turn
        sys.exit(0)
