#!/usr/bin/env python3
# /// script
# requires-python = ">=3.14"
# dependencies = ["tomlkit"]
# ///
"""Bump the marketplace version: plugin.json, pyproject.toml and a new CHANGELOG.md section at once.

A maintainer tool for this repo, not something the plugin runs. The version lives in two files
(plugin.json is the source of truth, pyproject.toml the copy the build backend reads) and every
release needs a CHANGELOG heading for it; repo-gate refuses a commit where they disagree. This
jig moves all three together from the version ORIGIN holds:

    bump_version.py --part patch --changelog notes.md        # 10.4.3 -> 10.4.4
    bump_version.py --to 10.5.0 --changelog notes.md [--json]

`notes.md` holds the section BODY (`### Fixed` and its bullets); the jig writes the
`## [<version>]` heading above the newest release heading. It runs from any directory inside the
repo (or `--root <dir>`): the three files are found from that work tree's top level.

`--rebase` renumbers a version a peer TOOK: the one unpushed commit on this branch bumped to a
version origin now names too (two sessions picked the same next number). It sets the old commit
aside under `refs/bump-version/pre-rebase`, resets onto the ref (`git reset --keep`), re-applies
the commit's change apart from the three version files (`git apply --3way`), bumps all three to
the next free version above origin's (`--part`, patch by default) with the commit's OWN changelog
section moved above origin's newest heading, and commits with the original author, date and
message, every whole-word mention of the taken version in that message replaced by the new one:

    bump_version.py --rebase [--part minor] [--json]

It refuses (exit 1, nothing changed) on uncommitted tracked changes, on more than one unpushed
commit (squash first: a renumber is one commit's job), when the commit's version is still above
origin's (nothing was taken; an ordinary rebase will do), and when the change does not apply on
top of origin, in which case the old commit is checked out again.

`--merge` is the same renumber for a branch of ANY length, the shape a long-lived branch has when
its release bump came first (so every later commit passes the version-bump gate) and a peer then
released that number. It merges the ref in one merge commit, and the three version files in it
are three-way merges with the version set to the next free one on every side, so only the
version line is settled for you: the branch's own changelog section moves under the new number
above the ref's newest release, and the peer's section stays. History is not rewritten, so older
commit messages keep the taken number. The texts are built before anything is touched; it
refuses (exit 1, the branch as it was) on uncommitted tracked changes, a version not taken, a
branch that never bumped, and a conflict in any other file or in the version files apart from
the version, and keeps the old HEAD at `refs/bump-version/pre-rebase`:

    bump_version.py --merge [--part minor] [--json]

It fetches the remote first and reads origin's plugin.json with `git show`, because the shared
checkout moves under a session: it refuses when the working copy's plugin.json or pyproject.toml
does not name origin's version (a peer pushed a bump, or this checkout was bumped already), when
the target is not above origin's, and when CHANGELOG.md already documents the target. Every new
text is built and checked in memory before the first file is written, then all three are read
back and must agree.

pyproject.toml is edited with tomlkit when it is importable (`uv run` provides it from the
header above); under a bare interpreter the one `version` line of `[project]` is replaced and the
whole document re-parsed with tomllib, which must equal the original apart from that key.

Exit codes: 0 bumped (or renumbered), 1 refused (nothing written), 2 could not run (no git, the fetch or the ref
failed, a file is missing or unreadable).
"""

import json
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module, lazy_re

if TYPE_CHECKING:
    import argparse
    import subprocess
    import tempfile
    import tomllib
else:
    argparse = lazy_module("argparse")
    subprocess = lazy_module("subprocess")
    tempfile = lazy_module("tempfile")
    tomllib = lazy_module("tomllib")

try:
    import tomlkit
except ImportError:  # the hooks suite runs under a bare interpreter; see the module docstring
    tomlkit = None

__all__ = [
    "HAVE_TOMLKIT",
    "BACKUP_REF",
    "BumpRefused",
    "CouldNotRun",
    "Part",
    "main",
    "next_version",
    "set_pyproject_version",
]

HAVE_TOMLKIT = tomlkit is not None
PLUGIN_JSON = Path("plugins") / "bitranox" / ".claude-plugin" / "plugin.json"
PYPROJECT = Path("pyproject.toml")
CHANGELOG = Path("CHANGELOG.md")
_SEMVER = lazy_re(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_RELEASE_HEADING = lazy_re(r"^## \[", re.M)
_ANY_H2 = lazy_re(r"^## ", re.M)
BACKUP_REF = "refs/bump-version/pre-rebase"
_VERSION_FILES = (PLUGIN_JSON, PYPROJECT, CHANGELOG)


class Part(StrEnum):
    """Which part of MAJOR.MINOR.PATCH a bump raises; the values are the `--part` spellings."""

    PATCH = "patch"
    MINOR = "minor"
    MAJOR = "major"


class BumpRefused(Exception):
    """The bump would be wrong; nothing was written. Exit 1."""


class CouldNotRun(Exception):
    """An input could not be read or git could not answer. Exit 2."""


@dataclass(frozen=True)
class Plan:
    origin: str
    new: str
    texts: dict[Path, str]


# ---- versions -------------------------------------------------------------------------------


def _parse(version: str) -> tuple[int, int, int]:
    match = _SEMVER.fullmatch(version)
    if match is None:
        raise BumpRefused("%r is not a MAJOR.MINOR.PATCH version" % version)
    return int(match[1]), int(match[2]), int(match[3])


def next_version(current: str, part: Part) -> str:
    """`current` raised by one `part` (patch, minor or major), lower parts reset to 0.

    Raises ValueError for a `part` naming no Part: a public function is a boundary, and a raw
    typo would otherwise fall through to the patch branch and bump the wrong part.
    """
    part = Part(part)
    major, minor, patch = _parse(current)
    if part == Part.MAJOR:
        return "%d.0.0" % (major + 1)
    if part == Part.MINOR:
        return "%d.%d.0" % (major, minor + 1)
    return "%d.%d.%d" % (major, minor, patch + 1)


# ---- git ------------------------------------------------------------------------------------


def _git(root: Path, *args: str, stdin: str | None = None, env_extra: dict[str, str] | None = None) -> str:
    """git's stdout as text, for answers that are text (shas, versions, messages)."""
    raw = _git_bytes(root, *args, stdin=None if stdin is None else stdin.encode("utf-8"), env_extra=env_extra)
    # Decoded here rather than by subprocess's text mode, which would also rewrite line endings.
    return raw.decode("utf-8", errors="replace")


def _git_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The environment every git call here runs with: no inherited ``GIT_*``, C locale, ``extra``."""
    # An inherited GIT_DIR (a hook, a linked worktree's push) would aim git at another repo.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["LC_ALL"] = "C"
    env.update(extra or {})
    return env


def _git_bytes(root: Path, *args: str, stdin: bytes | None = None,
               env_extra: dict[str, str] | None = None) -> bytes:
    """git's stdout as BYTES, stdin passed as bytes.

    A patch must cross from `git diff` to `git apply` untouched: text mode would decode a
    non-UTF-8 file's bytes into U+FFFD, read CRLF lines back as LF, and on Windows write every
    \n of stdin as \r\n, so the patch would no longer match the file it was taken from.
    """
    try:
        proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=_git_env(env_extra),
                              input=stdin, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CouldNotRun("git %s failed to run: %s" % (args[0], exc)) from exc
    if proc.returncode != 0:
        raise CouldNotRun("git %s exited %d: %s" % (" ".join(args), proc.returncode,
                                                     proc.stderr.decode("utf-8", errors="replace").strip()))
    return proc.stdout


def repo_root(start: Path) -> Path:
    """The top level of the work tree holding `start`, so a run from a subdirectory finds the
    three version files rather than reporting them unreadable under a doubled path. A linked
    worktree answers with its own top level, which is the copy that run means to bump."""
    top = _git(start, "rev-parse", "--show-toplevel").strip()
    if not top:
        raise CouldNotRun("git named no top level for %s" % start)
    return Path(top).resolve()


def origin_version(root: Path, ref: str, *, fetch: bool) -> str:
    """The version plugin.json names on `ref`, after fetching that ref's branch when asked."""
    if fetch:
        remote, _, branch = ref.partition("/")
        _git(root, "fetch", "--quiet", remote, branch)
    return _version_at(root, ref)


def _version_at(root: Path, rev: str) -> str:
    blob = _git(root, "show", "%s:%s" % (rev, PLUGIN_JSON.as_posix()))
    try:
        return str(json.loads(blob)["version"])
    except (ValueError, KeyError, TypeError) as exc:
        raise CouldNotRun("%s on %s names no version: %s" % (PLUGIN_JSON.as_posix(), rev, exc)) from exc


# ---- the three edits ------------------------------------------------------------------------


def _read(root: Path, rel: Path) -> str:
    try:
        return (root / rel).read_text(encoding="utf-8")
    except OSError as exc:
        raise CouldNotRun("%s could not be read: %s" % (rel.as_posix(), exc)) from exc


def _pyproject_version(text: str) -> str:
    try:
        return str(tomllib.loads(text)["project"]["version"])
    except (tomllib.TOMLDecodeError, KeyError, TypeError) as exc:
        raise CouldNotRun("pyproject.toml declares no readable [project] version: %s" % exc) from exc


def set_plugin_version(text: str, version: str) -> str:
    """plugin.json with `version` replaced, key order and two-space layout kept."""
    data = json.loads(text)
    data["version"] = version
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def set_pyproject_version(text: str, version: str, *, editor: str | None = None) -> str:
    """pyproject.toml with `[project].version` replaced and every other byte kept.

    `editor` is "tomlkit" or "stdlib"; None takes tomlkit when it is importable.
    """
    chosen = editor or ("tomlkit" if HAVE_TOMLKIT else "stdlib")
    if chosen == "tomlkit":
        if tomlkit is None:
            raise CouldNotRun("tomlkit is not installed")
        doc = tomlkit.parse(text)
        doc["project"]["version"] = version  # type: ignore[index]
        new = tomlkit.dumps(doc)
    else:
        new = _stdlib_set_version(text, version)
    _assert_only_version_moved(text, new, version)
    return new


def _stdlib_set_version(text: str, version: str) -> str:
    """Replace the one `version = "..."` line inside `[project]`; refuse anything less clear-cut."""
    lines = text.splitlines(keepends=True)
    section, hits = None, []
    for index, line in enumerate(lines):
        header = re.match(r"\s*\[([^\[\]]+)\]\s*(?:#.*)?$", line)
        if header:
            section = header[1].strip()
            continue
        if section == "project" and re.match(r'\s*version\s*=\s*"[^"]*"', line):
            hits.append(index)
    if len(hits) != 1:
        raise BumpRefused("found %d `version = \"...\"` lines in [project]; edit pyproject.toml with tomlkit "
                          "(uv run bump_version.py) instead" % len(hits))
    lines[hits[0]] = re.sub(r'"[^"]*"', '"%s"' % version, lines[hits[0]], count=1)
    return "".join(lines)


def _assert_only_version_moved(old: str, new: str, version: str) -> None:
    # The proof the edit was safe, whichever editor made it: the parsed documents differ in that
    # one key and nowhere else.
    before, after = tomllib.loads(old), tomllib.loads(new)
    if after.get("project", {}).get("version") != version:
        raise BumpRefused("the pyproject.toml edit did not land on [project].version")
    after["project"]["version"] = before.get("project", {}).get("version")
    if before != after:
        raise BumpRefused("the pyproject.toml edit changed more than [project].version")


def add_changelog_section(text: str, version: str, body: str) -> str:
    """CHANGELOG.md with `## [version]` and `body` above the newest release heading."""
    body = body.strip("\n")
    if not body.strip():
        raise BumpRefused("the changelog section is empty")
    if _ANY_H2.search(body):
        raise BumpRefused("the changelog section carries its own `## ` heading; give only its body")
    if re.search(r"^## \[" + re.escape(version) + r"\]", text, re.M):
        raise BumpRefused("CHANGELOG.md already has a ## [%s] section" % version)
    match = _RELEASE_HEADING.search(text)
    if match is None:
        raise CouldNotRun("CHANGELOG.md has no `## [` release heading to insert above")
    section = "## [%s]\n\n%s\n\n" % (version, body)
    return text[: match.start()] + section + text[match.start():]


def changelog_section(text: str, version: str) -> str:
    """The body of the `## [version]` section of a CHANGELOG, up to the next `## ` heading."""
    match = re.search(r"^## \[" + re.escape(version) + r"\][^\n]*\n", text, re.M)
    if match is None:
        raise BumpRefused("CHANGELOG.md has no ## [%s] section to move" % version)
    nxt = _ANY_H2.search(text, match.end())
    return text[match.end(): nxt.start() if nxt else len(text)].strip("\n")


def renumber_message(message: str, old: str, new: str) -> str:
    """`message` with every whole-word `old` version replaced by `new`."""
    # A trailing sentence period is not part of the version; a further `.N` component is.
    return re.sub(r"(?<![\w.])" + re.escape(old) + r"(?!\w|\.\d)", new, message)


# ---- --rebase -------------------------------------------------------------------------------


def _rebase_preconditions(root: Path, ref: str) -> tuple[str, str]:
    """(HEAD sha, merge-base sha) when HEAD is exactly one commit ahead of `ref` and the tree is clean."""
    if _git(root, "status", "--porcelain", "--untracked-files=no").strip():
        raise BumpRefused("uncommitted tracked changes; commit or set them aside first")
    head = _git(root, "rev-parse", "HEAD").strip()
    base = _git(root, "merge-base", "HEAD", ref).strip()
    ahead = int(_git(root, "rev-list", "--count", "%s..HEAD" % base).strip())
    if ahead != 1:
        raise BumpRefused("HEAD is %d commits ahead of %s; --rebase renumbers exactly one (squash first)"
                          % (ahead, ref))
    return head, base


def _content_patch(root: Path, base: str, head: str) -> bytes:
    excludes = [":(exclude)%s" % rel.as_posix() for rel in _VERSION_FILES]
    return _git_bytes(root, "diff", "--binary", "--full-index", base, head, "--", ".", *excludes)


def _apply_or_restore(root: Path, patch: bytes, head: str) -> None:
    if not patch.strip():
        return
    try:
        _git_bytes(root, "apply", "--3way", "--index", "-", stdin=patch)
    except CouldNotRun as exc:
        _git(root, "reset", "-q", "--hard", head)
        raise BumpRefused("the commit's change does not apply on top of origin; %s is checked out again "
                          "(%s)" % (head[:12], exc)) from exc


def _commit_like(root: Path, head: str, message: str) -> None:
    fields = _git(root, "log", "-1", "--format=%an%x00%ae%x00%aI", head).strip().split("\x00")
    env = {"GIT_AUTHOR_NAME": fields[0], "GIT_AUTHOR_EMAIL": fields[1], "GIT_AUTHOR_DATE": fields[2]}
    _git(root, "add", "--", *(rel.as_posix() for rel in _VERSION_FILES))
    _git(root, "commit", "-q", "--no-verify", "-F", "-", stdin=message, env_extra=env)


def rebase_bump(root: Path, args: argparse.Namespace) -> Plan:
    """Renumber HEAD's taken version onto `args.ref`. Raises BumpRefused or CouldNotRun."""
    origin = origin_version(root, args.ref, fetch=args.fetch)
    head, base = _rebase_preconditions(root, args.ref)
    mine = _version_at(root, head)
    if _parse(mine) > _parse(origin):
        raise BumpRefused("HEAD's version %s is still above %s's %s: nothing was taken, an ordinary "
                          "rebase will do" % (mine, args.ref, origin))
    if mine == _version_at(root, base):
        raise BumpRefused("HEAD does not bump the version (it stays %s); nothing to renumber" % mine)
    body = changelog_section(_git(root, "show", "%s:%s" % (head, CHANGELOG.as_posix())), mine)
    message = _git(root, "log", "-1", "--format=%B", head).rstrip("\n") + "\n"
    patch = _content_patch(root, base, head)
    new = next_version(origin, args.part or Part.PATCH)
    _git(root, "update-ref", BACKUP_REF, head)
    _git(root, "reset", "-q", "--keep", args.ref)
    _apply_or_restore(root, patch, head)
    try:
        texts = {
            PLUGIN_JSON: set_plugin_version(_read(root, PLUGIN_JSON), new),
            PYPROJECT: set_pyproject_version(_read(root, PYPROJECT), new),
            CHANGELOG: add_changelog_section(_read(root, CHANGELOG), new, body),
        }
        plan = Plan(origin, new, texts)
        apply_plan(root, plan)
        _commit_like(root, head, renumber_message(message, mine, new))
    except (BumpRefused, CouldNotRun):
        # Half a renumber on top of origin is worse than none: put the original commit back.
        _git(root, "reset", "-q", "--hard", head)
        raise
    return plan


# ---- --merge --------------------------------------------------------------------------------


def _merge3(ours: str, base: str, theirs: str) -> str:
    """`git merge-file -p` of three texts; BumpRefused on a conflict, so nothing is written.

    It runs in its own temp dir: merge-file needs no repository, but git still looks for one in
    its working directory and dies (exit 128) on a broken one there, such as a linked worktree's
    `.git` file naming a path this machine cannot reach. The caller's cwd is not the repo merged.
    """
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, text in (("ours", ours), ("base", base), ("theirs", theirs)):
            path = Path(tmp) / name
            path.write_bytes(text.encode("utf-8"))
            paths.append(name)
        try:
            proc = subprocess.run(["git", "merge-file", "-p", "--", *paths], cwd=tmp, env=_git_env(),
                                  capture_output=True, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CouldNotRun("git merge-file failed to run: %s" % exc) from exc
    if proc.returncode != 0:
        raise BumpRefused("the version files conflict apart from the version itself (git merge-file "
                          "exited %d); merge the ref by hand" % proc.returncode)
    return proc.stdout.decode("utf-8")


def _without_section(text: str, version: str) -> str:
    """CHANGELOG text with the `## [version]` section (heading through the next `## `) removed."""
    match = re.search(r"^## \[" + re.escape(version) + r"\][^\n]*\n", text, re.M)
    if match is None:
        raise BumpRefused("CHANGELOG.md has no ## [%s] section to move" % version)
    nxt = _ANY_H2.search(text, match.end())
    return text[: match.start()] + (text[nxt.start():] if nxt else "")


def _merged_texts(root: Path, revs: dict[str, str], mine: str, new: str) -> dict[Path, str]:
    """The three version files as the merge must leave them, built before anything is touched.

    Each is a three-way merge of base, this branch and the ref with the version first set to
    `new` on all three sides, so the version line itself can never conflict while every other
    change on either side still merges or is refused. The branch's own changelog section is
    lifted out and re-added under `new` above the ref's newest release.
    """
    def side(rel: Path, rev: str) -> str:
        return _git(root, "show", "%s:%s" % (rev, rel.as_posix()))

    texts: dict[Path, str] = {}
    texts[PLUGIN_JSON] = _merge3(*(set_plugin_version(side(PLUGIN_JSON, revs[s]), new)
                                   for s in ("ours", "base", "theirs")))
    texts[PYPROJECT] = _merge3(*(set_pyproject_version(side(PYPROJECT, revs[s]), new)
                                 for s in ("ours", "base", "theirs")))
    ours_log = side(CHANGELOG, revs["ours"])
    body = changelog_section(ours_log, mine)
    merged_log = _merge3(_without_section(ours_log, mine), side(CHANGELOG, revs["base"]),
                         side(CHANGELOG, revs["theirs"]))
    texts[CHANGELOG] = add_changelog_section(merged_log, new, body)
    return texts


def merge_bump(root: Path, args: argparse.Namespace) -> Plan:
    """Merge `args.ref` into a branch of any length whose release number the ref took, and
    renumber that release to the next free version in the merge commit. Raises BumpRefused or
    CouldNotRun; the branch's old HEAD is kept at BACKUP_REF either way."""
    origin = origin_version(root, args.ref, fetch=args.fetch)
    if _git(root, "status", "--porcelain", "--untracked-files=no").strip():
        raise BumpRefused("uncommitted tracked changes; commit or set them aside first")
    head = _git(root, "rev-parse", "HEAD").strip()
    theirs = _git(root, "rev-parse", "%s^{commit}" % args.ref).strip()
    base = _git(root, "merge-base", "HEAD", args.ref).strip()
    if base == theirs:
        raise BumpRefused("%s holds nothing this branch lacks; there is nothing to merge" % args.ref)
    mine = _version_at(root, head)
    if _parse(mine) > _parse(origin):
        raise BumpRefused("HEAD's version %s is still above %s's %s: nothing was taken, an ordinary "
                          "merge will do" % (mine, args.ref, origin))
    if mine == _version_at(root, base):
        raise BumpRefused("this branch does not bump the version (it stays %s); nothing to renumber" % mine)
    new = next_version(origin, args.part or Part.PATCH)
    texts = _merged_texts(root, {"ours": head, "base": base, "theirs": theirs}, mine, new)
    _git(root, "update-ref", BACKUP_REF, head)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["LC_ALL"] = "C"
    proc = subprocess.run(["git", "-C", str(root), "merge", "--no-ff", "--no-commit", theirs],
                          capture_output=True, env=env, timeout=120, check=False)
    try:
        unmerged = set(_git(root, "diff", "--name-only", "--diff-filter=U").split())
        others = sorted(unmerged - {rel.as_posix() for rel in _VERSION_FILES})
        if others:
            raise BumpRefused("%s conflicts outside the version files: %s; merge it by hand"
                              % (args.ref, ", ".join(others)))
        if proc.returncode not in (0, 1):
            raise CouldNotRun("git merge exited %d: %s" % (proc.returncode,
                                                          proc.stderr.decode("utf-8", errors="replace").strip()))
        plan = Plan(origin, new, texts)
        apply_plan(root, plan)
        _git(root, "add", "--", *(rel.as_posix() for rel in _VERSION_FILES))
        message = "Merge %s; renumber %s to %s, which %s took\n" % (args.ref, mine, new, args.ref)
        _git(root, "commit", "-q", "--no-verify", "-F", "-", stdin=message)
    except (BumpRefused, CouldNotRun):
        # A half-done merge is worse than none: the branch goes back to the commit it was on
        # (a hard reset also ends the merge in progress).
        _git(root, "reset", "-q", "--hard", head)
        raise
    return plan


# ---- the run --------------------------------------------------------------------------------


def plan_bump(root: Path, args: argparse.Namespace) -> Plan:
    """Every new text, built and checked in memory. Raises BumpRefused or CouldNotRun."""
    origin = origin_version(root, args.ref, fetch=args.fetch)
    pj_text, pp_text, cl_text = _read(root, PLUGIN_JSON), _read(root, PYPROJECT), _read(root, CHANGELOG)
    try:
        working = str(json.loads(pj_text)["version"])
    except (ValueError, KeyError, TypeError) as exc:
        raise CouldNotRun("%s names no readable version: %s" % (PLUGIN_JSON.as_posix(), exc)) from exc
    declared = _pyproject_version(pp_text)
    if working != origin or declared != origin:
        raise BumpRefused("the working copy is not at origin's version: %s says %s, plugin.json says %s, "
                          "pyproject.toml says %s. Another session bumped, or this checkout already was; "
                          "sync with %s first." % (args.ref, origin, working, declared, args.ref))
    new = args.to or next_version(origin, args.part)
    if _parse(new) <= _parse(origin):
        raise BumpRefused("%s is not above %s's version %s" % (new, args.ref, origin))
    try:
        body = Path(args.changelog).read_text(encoding="utf-8")
    except OSError as exc:
        raise CouldNotRun("the changelog section file could not be read: %s" % exc) from exc
    texts = {
        PLUGIN_JSON: set_plugin_version(pj_text, new),
        PYPROJECT: set_pyproject_version(pp_text, new),
        CHANGELOG: add_changelog_section(cl_text, new, body),
    }
    return Plan(origin, new, texts)


def apply_plan(root: Path, plan: Plan) -> None:
    for rel, text in plan.texts.items():
        (root / rel).write_text(text, encoding="utf-8", newline="\n")
    _assert_agree(root, plan.new)


def _assert_agree(root: Path, version: str) -> None:
    pj = str(json.loads(_read(root, PLUGIN_JSON))["version"])
    pp = _pyproject_version(_read(root, PYPROJECT))
    documented = re.search(r"^## \[" + re.escape(version) + r"\]", _read(root, CHANGELOG), re.M) is not None
    if not (pj == pp == version and documented):
        raise CouldNotRun("read back plugin.json=%s pyproject.toml=%s changelog documents %s: %s"
                          % (pj, pp, version, documented))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "bump_version").split("\n\n")[0])
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--part", type=Part, choices=tuple(Part), help="raise this part of origin's version")
    target.add_argument("--to", help="the exact new version (must be above origin's)")
    parser.add_argument("--changelog", help="file holding the new section's body (required without --rebase)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rebase", action="store_true",
                      help="renumber the one unpushed commit's version, which a peer took, onto the ref")
    mode.add_argument("--merge", action="store_true",
                      help="merge the ref into a branch of any length whose version it took, renumbering it")
    parser.add_argument("--root", default=".",
                        help="any directory inside the repo (default: the cwd); the jig works from its top level")
    parser.add_argument("--ref", default="origin/master", help="remote-tracking ref holding the released version")
    parser.add_argument("--no-fetch", dest="fetch", action="store_false", help="trust the ref as last fetched")
    parser.add_argument("--json", action="store_true", help="print a JSON envelope")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    renumber = args.rebase or args.merge
    if renumber and args.to:
        parser.error("--rebase and --merge pick the next free version themselves; use --part, not --to")
    if not renumber and not (args.changelog and (args.part or args.to)):
        parser.error("a bump needs --part or --to, and --changelog")
    try:
        root = repo_root(Path(args.root).resolve())
        if args.rebase:
            plan = rebase_bump(root, args)
        elif args.merge:
            plan = merge_bump(root, args)
        else:
            plan = plan_bump(root, args)
            apply_plan(root, plan)
    except BumpRefused as exc:
        return _emit(args.json, 1, "refused: %s" % exc, None)
    except CouldNotRun as exc:
        return _emit(args.json, 2, "could not run: %s" % exc, None)
    data = {"origin": plan.origin, "new": plan.new, "ref": args.ref}
    if args.merge:
        data["backup_ref"] = BACKUP_REF
        return _emit(args.json, 0, "merged %s (at %s) and renumbered this branch's release to %s; the old HEAD "
                     "is kept at %s" % (args.ref, plan.origin, plan.new, BACKUP_REF), data)
    if args.rebase:
        data["backup_ref"] = BACKUP_REF
        return _emit(args.json, 0, "renumbered onto %s at %s -> %s; the old commit is kept at %s"
                     % (args.ref, plan.origin, plan.new, BACKUP_REF), data)
    return _emit(args.json, 0, "bumped %s -> %s (plugin.json, pyproject.toml, CHANGELOG.md)" % (plan.origin, plan.new), data)


def _emit(as_json: bool, code: int, message: str, data: dict[str, str] | None) -> int:
    if as_json:
        print(json.dumps({"ok": code == 0, "command": "bump", "message": message, "data": data}))
    else:
        print(message, file=sys.stdout if code == 0 else sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
