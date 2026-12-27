# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""The two outside calls conflict_resolve makes: git for a diff3 rendering, a parser for the result.

Not a tool: conflict_resolve imports it. Decisions:

- The diff3 form is rebuilt from the three staged versions with `git merge-file`, never with
  `git checkout --conflict=diff3`, which overwrites the file and so drops every edit made by hand
  since the merge. It is used only when the same call reproduces the file as it stands (marker
  labels aside), or when every hunk of the file is one of git's own diff3 hunks, so an edit outside
  the hunks is kept; the user's file and index are not written.
- A file that already shows base sections is NOT taken for plain diff3 on sight: a zdiff3 hunk looks
  the same and has had shared lines moved out, which put two fixtures under one decorator.
- merge-ort diffs with histogram and `git checkout --conflict` with myers, and the two can cut
  different hunks, so both are tried and the one that reproduces the file is the one used.
- Python is compiled, not only parsed: `ast.parse` accepts a `from __future__` import below another
  statement, which Python then refuses to import.
- A parser that is missing or cannot run gives SKIPPED with its reason, never FAILED: rustfmt's exit
  code alone cannot tell a syntax error from a missing toolchain, its `--> <stdin>` line can.
- rustfmt reads stdin in an empty directory, so a `mod x;` whose file is elsewhere is no error. The
  editions are tried newest first, since the file does not say its own.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

__all__ = ["ParseCheck", "ParseStatus", "diff3_form", "parse_check", "unshown_conflict"]

_TIMEOUT = 60
_ALGORITHMS = ("histogram", "myers")
_STYLES = ((), ("--diff3",), ("--zdiff3",))
_LABELLED = re.compile(rb"^(<{7}|\|{7}|>{7})[ \t][^\r\n]*", re.MULTILINE)
_BLOCK = re.compile(rb"^<{7}(?=[ \t\r\n]).*?^>{7}(?=[ \t\r\n]|\Z)[^\n]*\n?", re.MULTILINE | re.DOTALL)
_REPO_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")


class ParseStatus(StrEnum):
    """What the parse check found."""

    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class ParseCheck:
    """A parse result and, unless it is ok, why."""

    status: ParseStatus
    detail: str = ""

    def __str__(self) -> str:
        return "%s: %s" % (self.status, self.detail) if self.detail else self.status.value


def _run(argv: Sequence[str], *, cwd: Path, stdin: bytes | None = None,
         env: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes] | str:
    """The finished process, or the reason it could not run."""
    try:
        return subprocess.run(list(argv), cwd=cwd, input=stdin, capture_output=True, env=env,
                              timeout=_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "%s could not run: %s" % (Path(argv[0]).name, exc)


def _git_env() -> dict[str, str]:
    # A git hook exports these, and they would point the lookup at another repo or index.
    env = {k: v for k, v in os.environ.items() if k not in _REPO_VARS}
    return {**env, "LC_ALL": "C"}


def _staged(path: Path) -> list[bytes] | None:
    """The ours, base and theirs versions as git would check them out; None when not unmerged."""
    out = []
    for stage in (2, 1, 3):
        got = _run(["git", "cat-file", "--filters", ":%d:./%s" % (stage, path.name)],
                   cwd=path.parent, env=_git_env())
        if isinstance(got, str):
            return None
        if got.returncode != 0:
            if stage != 1:
                return None
            out.append(b"")  # both sides added the file, so there is no base
            continue
        out.append(got.stdout)
    return out


def _unlabelled(data: bytes) -> bytes:
    return _LABELLED.sub(rb"\1", data)


def diff3_form(path: Path, data: bytes, labels: tuple[str, str]) -> bytes | None:
    """`data`, the conflicted content of `path`, in plain diff3 style.

    Args:
        path: The conflicted file, a real path (no symlink).
        data: Its bytes.
        labels: The ours and theirs marker labels to write.

    Returns:
        The diff3 bytes (`data` itself when its hunks are in that style already), or None when git
        holds no unmerged versions of the file or they do not reproduce it, so it was edited since.
    """

    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    versions = _staged(path)
    if versions is None:
        return None
    with tempfile.TemporaryDirectory(prefix="conflict_resolve.") as tmp:
        where = Path(tmp)
        for name, content in zip(("ours", "base", "theirs"), versions):
            (where / name).write_bytes(content)

        def render(style: Sequence[str], algorithm: str) -> bytes | None:
            got = _run(["git", "merge-file", "-p", "--diff-algorithm=" + algorithm, *style,
                        "-L", labels[0], "-L", "base", "-L", labels[1], "ours", "base", "theirs"],
                       cwd=where, env=_git_env())
            # The exit code is the number of conflicts, and 255 (or an empty stdout) an error.
            return got.stdout if not isinstance(got, str) and 0 < got.returncode < 128 else None

        want = _unlabelled(data)
        for algorithm in _ALGORITHMS:
            for style in _STYLES:
                shown = render(style, algorithm)
                if shown is not None and _unlabelled(shown) == want:
                    return data if style == ("--diff3",) else render(("--diff3",), algorithm)
        for algorithm in _ALGORITHMS:
            shown = render(("--diff3",), algorithm)
            if shown is not None and set(_BLOCK.findall(want)) <= set(_BLOCK.findall(_unlabelled(shown))):
                return data
    return None


def unshown_conflict(path: Path, data: bytes) -> str:
    """Why git still has a conflict in `path` although no hunk was found in it; empty when it has none
    that can be told from a file already resolved by hand.

    Args:
        path: The file, a real path (no symlink).
        data: Its bytes.
    """
    listed = _run(["git", "ls-files", "-u", "-z", "--", ":(literal)" + path.name], cwd=path.parent, env=_git_env())
    if isinstance(listed, str) or listed.returncode != 0 or not listed.stdout:
        return ""
    stages = {entry.split(b"\t")[0].split()[-1] for entry in listed.stdout.split(b"\0") if entry}
    if not {b"2", b"3"} <= stages:
        return "one side deleted the file and the other changed it; `git add` keeps it, `git rm` drops it"
    size = _run(["git", "check-attr", "-z", "conflict-marker-size", "--", path.name], cwd=path.parent, env=_git_env())
    value = b"" if isinstance(size, str) else (size.stdout.split(b"\0") + [b""] * 3)[2]
    if value.isdigit() and int(value) != 7 and re.search(rb"^<{%d}[ \t\r\n]" % int(value), data, re.MULTILINE):
        return ("its markers are %d characters long (conflict-marker-size in .gitattributes), and only "
                "7 are read" % int(value))
    return ""


def _parse_python(data: bytes) -> ParseCheck:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(data, "<result>", "exec", dont_inherit=True)
    except SyntaxError as exc:
        return ParseCheck(ParseStatus.FAILED, "%s at line %s" % (exc.msg, exc.lineno))
    except ValueError as exc:  # a NUL byte
        return ParseCheck(ParseStatus.FAILED, str(exc))
    except (RecursionError, MemoryError) as exc:
        return ParseCheck(ParseStatus.SKIPPED, "too deeply nested to parse (%s)" % type(exc).__name__)
    return ParseCheck(ParseStatus.OK)


def _parse_data(data: bytes, load: Callable[[str], object]) -> ParseCheck:
    try:
        load(data.decode("utf-8-sig"))
    except ValueError as exc:  # the base of both libraries' errors and of UnicodeDecodeError
        return ParseCheck(ParseStatus.FAILED, str(exc))
    except RecursionError:
        return ParseCheck(ParseStatus.SKIPPED, "too deeply nested to parse")
    return ParseCheck(ParseStatus.OK)


def _parse_rust(data: bytes, rustfmt: Sequence[str]) -> ParseCheck:
    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    first = None
    with tempfile.TemporaryDirectory(prefix="conflict_resolve.") as tmp:
        for edition in ("2024", "2021", "2015"):
            got = _run([*rustfmt, "--edition", edition, "--emit", "stdout"], cwd=Path(tmp), stdin=data)
            if isinstance(got, str):
                return ParseCheck(ParseStatus.SKIPPED, got)
            if got.returncode == 0:
                return ParseCheck(ParseStatus.OK)
            text = got.stderr.decode("utf-8", errors="replace").strip()
            errors = [x for x in text.splitlines() if x.startswith("error")] or [text]
            place = re.search(r"--> <stdin>:(\d+)", text)
            if place is None:
                return ParseCheck(ParseStatus.SKIPPED, "rustfmt did not judge it: %s" % errors[0][:200])
            first = first or ParseCheck(ParseStatus.FAILED,
                                        "%s at line %s" % (errors[0][:200], place.group(1)))
    assert first is not None  # every edition reported a place
    return first


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) != len(pairs):
        keys = [key for key, _value in pairs]
        raise ValueError("the key %r occurs twice in one object" % next(k for k in keys if keys.count(k) > 1))
    return found


def _load_json(text: str) -> object:
    return json.loads(text, object_pairs_hook=_json_object)


_DATA_LOADERS: dict[str, Callable[[str], object]] = {".json": _load_json, ".toml": tomllib.loads}


def parse_check(data: bytes, suffix: str, rustfmt: Sequence[str] = ("rustfmt",)) -> ParseCheck:
    """Whether `data` still parses as the language of a file ending in `suffix`.

    Args:
        data: The whole file.
        suffix: The file's extension, dot included.
        rustfmt: The command that parses Rust; injectable for tests.

    Examples:
        >>> str(parse_check(b"x = (1", ".py"))
        "failed: '(' was never closed at line 1"
        >>> str(parse_check(b"x", ".txt"))
        'skipped: no parser for .txt'
    """
    if suffix in (".py", ".pyi"):
        return _parse_python(data)
    if suffix == ".rs":
        return _parse_rust(data, rustfmt)
    if suffix in _DATA_LOADERS:
        return _parse_data(data, _DATA_LOADERS[suffix])
    return ParseCheck(ParseStatus.SKIPPED, "no parser for %s" % (suffix or "a file with no extension"))
