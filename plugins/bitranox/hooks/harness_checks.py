"""Deterministic checks for the skills and hooks that no plugin ships.

The marketplace surface is gated from several directions: `repo-gate.py` on commit and push,
`meta-skill-audit` in a clean room, the mirror checks for twin drift. None of it reaches a file
outside the `bitranox-skills` repo, so a personal `~/.claude/skills` entry or a project's
`.claude/skills` has no gate at all.

Selecting what to check is the delicate part, because the same shipped skill is reachable at
several paths at once: the writable source checkout, the marketplace clone under
`~/.claude/plugins/marketplaces`, and the version cache under `~/.claude/plugins/cache`. Tool repos
that ship a mirrored twin add more. Selecting by path shape would review all of them and, worse,
would invite a "fix" into a tool repo outside the mirror ritual, which is exactly the drift the
marketplace CLAUDE.md exists to prevent. So selection asks who OWNS a dir, not where it sits.
"""

import fnmatch
import json
import os
import re
import shlex
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any, Literal, Protocol, overload

import claude_paths
from lazy_load import lazy_module, lazy_re
import skill_frontmatter
import tell_chars

if TYPE_CHECKING:
    import difflib
    import shutil
    import subprocess
else:
    difflib = lazy_module("difflib")
    shutil = lazy_module("shutil")
    subprocess = lazy_module("subprocess")

#: A path argument: a str or anything os.fspath turns into one.
type StrPath = str | os.PathLike[str]
#: A decoded JSON object (a settings file, a hooks group); values are checked where they are read.
type JsonObject = dict[str, object]
#: One hook a settings file registers: (event, matcher as the file holds it, command).
type Registration = tuple[str, object, str]
#: One test dir pytest could not collect: (path, message, unmeasured).
type Uncollectable = tuple[str, str, bool]
#: A retired artifact a reader would take for a live one: (path, why).
type GraveyardEntry = tuple[Path, str]


class CollectionResult(Protocol):
    """What `uncollectable_tests` reads of a finished collection attempt: a CompletedProcess, or
    a test double carrying the same three attributes."""

    @property
    def returncode(self) -> int: ...

    @property
    def stdout(self) -> str | None: ...

    @property
    def stderr(self) -> str | None: ...


class PytestRunner(Protocol):
    """The `run` seam of `uncollectable_tests`: one collection attempt, argv and a timeout."""

    def __call__(self, argv: Sequence[str], timeout: float) -> CollectionResult: ...

# A plugin root announces itself with one of these; either means some other gate owns the content.
PLUGIN_MANIFESTS = ("plugin.json", "marketplace.json")

# Never worth walking: caches, virtualenvs and vendored trees hold no first-party skill.
PRUNE_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", ".venv-win", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "site-packages", ".cache",
})


# Every walk here declines a Windows junction: os.walk, Path.rglob and an is_dir()-driven scandir
# all enter one (it is a directory to them, even with followlinks=False), and a junction pointing
# at an ancestor makes the walk repeat the tree or never end. os.path.isjunction and
# DirEntry.is_junction answer False off Windows without a system call.


def _listing(directory: str) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(directory) as entries:
            return list(entries)
    except OSError:
        return []


def rglob_skipping_junctions(base: StrPath, pattern: str) -> Iterator[Path]:
    """`Path(base).rglob(pattern)` that never enters a junction: the same paths (files and
    directories whose NAME matches `pattern`; a symlinked dir is listed, never entered) in the
    same order. That order is Path.rglob's own (CPython 3.14): the base's matches, then a stack of
    directories where each popped one hands over the matches of every subdirectory it holds, in
    scandir order, before any of them is popped."""
    top = os.fspath(base)
    yield from (Path(e.path) for e in _listing(top) if fnmatch.fnmatch(e.name, pattern))
    stack = [top]
    while stack:
        for entry in _listing(stack.pop()):
            try:
                descend = entry.is_dir(follow_symlinks=False) and not entry.is_junction()
            except OSError:
                descend = False
            if descend:
                yield from (Path(e.path) for e in _listing(entry.path)
                            if fnmatch.fnmatch(e.name, pattern))
                stack.append(entry.path)


def owning_plugin(path: StrPath) -> Path | None:
    """The nearest ancestor a plugin manifest marks as shipped, or None.

    Nearest rather than outermost: a marketplace repo that also ships the plugin carries two
    manifests, and the inner one is the unit that actually installs."""
    candidate = Path(path)
    for parent in (candidate, *candidate.parents):
        marker_dir = parent / ".claude-plugin"
        if any((marker_dir / name).is_file() for name in PLUGIN_MANIFESTS):
            return parent
    return None


def claude_dir(home: StrPath | None = None) -> Path:
    """Claude's config dir: `<home>/.claude` for an explicit `home`, else
    `claude_paths.config_dir()`, which follows CLAUDE_CONFIG_DIR. Resolved per call."""
    return Path(home) / ".claude" if home is not None else claude_paths.config_dir()


def under_installed_plugins(path: StrPath, home: StrPath | None = None) -> bool:
    """True when `path` sits under `<config dir>/plugins` (see `claude_dir`).

    That tree holds installed copies - the marketplace clone and the per-version cache. They carry
    no manifest of their own at every level, and editing one is pointless anyway: the next
    marketplace update overwrites it."""
    base = claude_dir(home) / "plugins"
    try:
        Path(path).relative_to(base)
    except ValueError:
        return False
    return True


def is_shipped(skills_dir: StrPath, home: StrPath | None = None) -> bool:
    """True when a plugin already ships this skills dir, so another gate owns it."""
    return under_installed_plugins(skills_dir, home) or owning_plugin(skills_dir) is not None


def skip_reason(skills_dir: StrPath, home: StrPath | None = None) -> str | None:
    """Why this dir is not a target, or None when it is one.

    The reason matters more than the verdict: a selection that silently drops most of what it
    found reads the same whether the ownership rule worked or a path typo emptied the walk."""
    if under_installed_plugins(skills_dir, home):
        return "installed plugin content under ~/.claude/plugins"
    owner = owning_plugin(skills_dir)
    if owner is not None:
        return "shipped by the plugin at %s" % owner
    return None


def _run_git(cwd: StrPath, args: Sequence[str]) -> str | None:
    """Git stdout, or None when git is absent, errors, or the path is outside a repository."""
    try:
        proc = subprocess.run(["git", "-C", str(cwd), *args],
                              capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _git_identity_dirs(path: StrPath) -> tuple[Path, Path] | tuple[None, None]:
    """(common git dir, worktree toplevel) for `path`, or (None, None) outside a repository.

    The COMMON dir is what makes a linked worktree recognisable: every worktree of one repository
    reports the same one, while each reports its own toplevel."""
    for extra in (["--path-format=absolute"], []):
        out = _run_git(path, ["rev-parse", *extra, "--git-common-dir", "--show-toplevel"])
        if out is None:
            continue
        lines = [line for line in out.splitlines() if line.strip()]
        # git before 2.31 does not know --path-format and ECHOES it back with exit 0, so the
        # first line is the flag, not the common dir; fall through to the plain form.
        if len(lines) != 2 or lines[0].startswith("-"):
            continue
        common, top = Path(lines[0]), Path(lines[1])
        if not common.is_absolute():
            common = Path(path) / common
        return common, top
    return None, None


def target_identity(skills_dir: StrPath) -> tuple[str, ...]:
    """A stable key so two checkouts of one repository are audited once.

    A linked worktree is a second checkout, so the same SKILL.md sits at two paths; auditing both
    spends a reviewer twice and reports every finding twice."""
    path = Path(skills_dir)
    common, top = _git_identity_dirs(path)
    # Both are None together; naming `top` too lets the type checker see it is a Path below.
    if common is None or top is None:
        return (str(_norm(path)),)
    try:
        relative = _norm(path).relative_to(_norm(top))
    except ValueError:
        relative = Path(path.name)
    return (str(_norm(common)), str(relative))


def _norm(path: StrPath) -> Path:
    """Resolved when it exists, normalised otherwise - never raises on a missing path."""
    path = Path(path)
    try:
        return path.resolve()
    except OSError:
        return Path(os.path.normpath(str(path)))


def select_targets(candidates: Iterable[StrPath], home: StrPath | None = None) -> list[Path]:
    """The candidates no plugin ships, de-duplicated by repository identity, sorted.

    Where two paths share an identity the shorter one wins, which is the main checkout rather than
    a linked worktree nested inside it."""
    keep: dict[tuple[str, ...], Path] = {}
    for candidate in candidates:
        path = Path(candidate)
        if is_shipped(path, home):
            continue
        key = target_identity(path)
        current = keep.get(key)
        if current is None or (len(str(path)), str(path)) < (len(str(current)), str(current)):
            keep[key] = path
    return sorted(keep.values())


# --- packaging: what must carry tests -------------------------------------------------------
#
# Lifted out of repo-gate.py so the same rule reaches skills the marketplace does not ship. The
# gate applied it only under `plugins/bitranox`, which is why a personal skill could ship an
# untested script indefinitely.

EXCLUDE_DIRS = frozenset({"tests", "demos", "examples", "__pycache__", "scripts_examples"})
EXCLUDE_FILES = frozenset({"conftest.py", "__init__.py"})


def ships_scripts(pkg: StrPath) -> bool:
    """True when `pkg` ships a .py someone actually runs - fixtures and demos do not count."""
    pkg = Path(pkg)
    for path in rglob_skipping_junctions(pkg, "*.py"):
        rel_parts = set(path.relative_to(pkg).parts[:-1])
        if rel_parts & EXCLUDE_DIRS or path.name in EXCLUDE_FILES:
            continue
        return True
    return False


def has_tests(pkg: StrPath) -> bool:
    """True when `pkg` carries at least one real test module."""
    pkg = Path(pkg)
    for path in rglob_skipping_junctions(pkg, "test_*.py"):
        parts = path.relative_to(pkg).parts
        if "examples" not in parts and "demos" not in parts:
            return True
    return False


def packages_missing_tests[PackagePath: StrPath](packages: Iterable[PackagePath]
                                             ) -> list[PackagePath]:
    """Those that ship a runnable .py but carry no test. A script with no test is incomplete."""
    return [p for p in packages if ships_scripts(p) and not has_tests(p)]


# --- skill front matter: the CSO rules -------------------------------------------------------

CSO_STOP = frozenset({
    "use", "when", "the", "and", "for", "with", "that", "this", "from", "into", "your", "you",
    "are", "was", "has", "have", "not", "but", "its", "any", "all", "one", "how", "what", "why",
    "where", "which", "should", "must", "can", "will", "also", "such", "them", "then", "than",
    "good", "need", "want", "like", "just",
})

def frontmatter_description(path: StrPath) -> str | None:
    """The `description:` value from a SKILL.md front matter, or None when there is none.

    Read through `skill_frontmatter`, the reader the trigger and catalog builders use too: the
    gate must lint exactly the string the router and the catalog ship."""
    return skill_frontmatter.description(path)


def frontmatter_name(path: StrPath) -> str | None:
    """The `name:` value from a SKILL.md front matter, or None (see `frontmatter_description`)."""
    return skill_frontmatter.name(path)


#: Claude Code's documented cap on a skill's front-matter `description`. Going over is not
#: refused: the injected available-skills listing truncates the field mid-word, so the triggers
#: past the cut are invisible to the router while the SKILL.md still reads complete. Nothing
#: warns, which is why this is a gate rather than a rule someone remembers.
DESCRIPTION_CAP = 1024

#: Claude Code's documented cap on a skill's front-matter `name`. Unlike `DESCRIPTION_CAP`, whose
#: truncation was observed directly, what the harness does past this one is NOT measured here - so
#: the gate holds the documented line rather than a measured one. The name is what the router keys
#: on and what the loader matches against the directory, so a name the harness alters is not a
#: cosmetic problem.
NAME_CAP = 64


def cso_failures_for(label: str, description: str) -> list[str]:
    """Why `description` fails the CSO rules, at most one message, empty when it passes.

    One message rather than all of them: the first failure is the one to fix, and a description
    that is not trigger-first has not earned a keyword count yet."""
    if len(description) > DESCRIPTION_CAP:
        return ["%s: description is %d characters, over the %d cap - the injected "
                "available-skills listing truncates the tail silently, so those triggers never "
                "reach the router. Rewrite it shorter; appending or inserting only moves which "
                "trigger is lost." % (label, len(description), DESCRIPTION_CAP)]
    if description[:1] in (">", "|", '"', "'"):
        return ["%s: description must be a single-line plain YAML scalar - no "
                "'>-'/'|' block scalar and no wrapping quotes (the style marker leaks "
                "into the generated catalog and router; reword any ': ' instead)." % label]
    if not description.lower().startswith("use "):
        return ["%s: description must be trigger-first ('Use when <situations>...'), "
                "never a summary of what the skill does (CSO rule)." % label]
    keywords = {t for t in _KEYWORD_TOKEN.findall(description.lower())
                if t not in CSO_STOP}
    if len(keywords) < 3:
        return ["%s: description yields fewer than 3 distinctive keywords - the "
                "skill router cannot derive triggers from it; name concrete situations, "
                "tools, and symptoms." % label]
    return []


def _holds_skill(skills_dir: Path) -> bool:
    """True when at least one immediate child ships a SKILL.md. An empty dir is not a target."""
    try:
        return any((child / "SKILL.md").is_file() for child in skills_dir.iterdir() if child.is_dir())
    except OSError:
        return False


def _walk_error_sink(errors: list[tuple[str, str]] | None
                     ) -> Callable[[OSError], None] | None:
    """An os.walk onerror that records (path, reason) into `errors`, or None when not asked.

    Without one, os.walk skips a directory it cannot list and says nothing, so an unreadable
    subtree reads exactly like one that holds no skills."""
    if errors is None:
        return None
    return lambda err: errors.append((str(getattr(err, "filename", None) or "?"), str(err)))


def discover_shipped(roots: Iterable[StrPath], home: StrPath | None = None,
                     errors: list[tuple[str, str]] | None = None) -> list[Path]:
    """Plugin-owned `<dir>/skills` dirs under `roots`. Reported as skipped, never audited.

    Selection would drop these anyway, but INVISIBLY: a tool repo's `skills/` is not
    `.claude/skills`-shaped, so it never becomes a candidate and the skipped list comes back empty.
    An ownership filter whose work leaves no trace reads exactly like one that never ran, and the
    reader has no way to tell a correctly-scoped audit from a walk that missed half the tree.
    Pass a list as `errors` to receive (path, reason) for every directory the walk could not list."""
    found: set[Path] = set()
    for root in [Path(r) for r in roots]:
        if not root.is_dir():
            continue
        for dirpath, dirnames, _ in os.walk(root, onerror=_walk_error_sink(errors)):
            dirnames[:] = [d for d in dirnames if d not in PRUNE_DIRS
                           and not os.path.isjunction(os.path.join(dirpath, d))]
            here = Path(dirpath)
            if here.name == "skills" and _holds_skill(here) and is_shipped(here, home):
                dirnames[:] = []
                found.add(here)
    return sorted(found)


def discover_candidates(roots: Iterable[StrPath], home: StrPath | None = None,
                        personal: bool = True,
                        errors: list[tuple[str, str]] | None = None) -> list[Path]:
    """Every `<dir>/.claude/skills` holding a SKILL.md under `roots`, plus the personal
    `<config dir>/skills` (see `claude_dir`; it need not be named `.claude`).

    Shape only - ownership is `select_targets`' job. A plugin's own `skills/` dir is not a
    candidate at all: Claude Code loads it through the plugin, never as a project skill.
    Pass a list as `errors` to receive (path, reason) for every directory the walk could not list."""
    personal_dir = claude_dir(home)
    extra = [personal_dir] if personal else []
    found: set[Path] = set()
    for root in [*[Path(r) for r in roots], *extra]:
        if not root.is_dir():
            continue
        for dirpath, dirnames, _ in os.walk(root, onerror=_walk_error_sink(errors)):
            dirnames[:] = [d for d in dirnames if d not in PRUNE_DIRS
                           and not os.path.isjunction(os.path.join(dirpath, d))]
            here = Path(dirpath)
            if here.name == ".claude" or here == personal_dir:
                # The installed-plugin tree is large and owned elsewhere; never descend it.
                dirnames[:] = [d for d in dirnames if d != "plugins"]
            if here.name == "skills" and (here.parent.name == ".claude"
                                          or here.parent == personal_dir):
                dirnames[:] = []
                if _holds_skill(here):
                    found.add(here)
    return sorted(found)


# --- hook registrations: does the command point at anything real? ----------------------------
#
# repo-gate proves hooks.json PARSES; it never proves a registered command resolves. A typo in a
# path yields a hook that silently never fires, which reads exactly like a hook that fires and
# finds nothing.

_KEYWORD_TOKEN = lazy_re(r"[a-z0-9][a-z0-9_-]{3,}")
_FRONTMATTER_KEY = lazy_re(r"^([A-Za-z_][A-Za-z0-9_-]*):(?:\s|$)")
# POSIX-absolute plus the two shapes an absolute path takes on Windows: a drive letter
# ("C:\...", "C:/...") and a UNC share ("\\server\share"). Without the Windows shapes,
# command_paths matched NOTHING there, so registration_problems reported zero problems for
# any registration naming a Windows path - the audit silently passed on the platform it was
# supposed to be auditing, which reads as approval rather than as a broken check.
# A leading '/' must be followed by a real name character. A bare "//" is not a path, and it
# reaches here as its own token out of any shell pipeline ("jq '.a // .b'"), where counting it
# invents a finding out of an operator.
_PATHISH_POSIX = lazy_re(r"^(/[\w.@+-]|~/|\$HOME/|\$\{HOME\}/)")
_PATHISH_WINDOWS = lazy_re(r"^([A-Za-z]:[\\/]|\\\\[^\\])")


def _is_pathish(token: str, windows: bool | None = None) -> bool:
    """True when the token unambiguously names a file path on the platform in question.

    `windows` overrides the platform so both shapes stay askable from either OS; leave it None
    outside tests."""
    on_windows = (os.name == "nt") if windows is None else windows
    return bool(_PATHISH_POSIX.match(token) or (on_windows and _PATHISH_WINDOWS.match(token)))


def _windows_argv(command: str) -> list[str]:
    r"""Windows argv via CommandLineToArgvW - the C runtime's OWN command-line parser.

    This is the function every Windows program uses to read its own command line, so a command
    string is split here exactly as the program it names would split it. ctypes is stdlib, which
    matters: a hook runs on a bare interpreter with no venv and no third-party import available.

    `ctypes.wintypes` does not import on POSIX at all, so the import has to be function-local.
    """
    if not command.strip():
        # CommandLineToArgvW("") does NOT return an empty list - it returns the path of the
        # CURRENT executable, so an empty command would silently become a path to python itself.
        return []
    if sys.platform != "win32":
        # shell32 exists only on Windows, where `split_command_line` is the one caller; the
        # check also tells the type checker that everything below is Windows-only code.
        raise OSError("CommandLineToArgvW exists only on Windows")
    import ctypes                       # noqa: PLC0415 - Windows-only; wintypes cannot import on POSIX
    from ctypes import wintypes         # noqa: PLC0415 - same

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    count = ctypes.c_int(0)
    argv = shell32.CommandLineToArgvW(command, ctypes.byref(count))
    if not argv:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        kernel32.LocalFree(argv)


def split_command_line(command: str) -> list[str]:
    r"""Split a command string into argv, by the platform's own rules.

    POSIX: shlex. Windows: CommandLineToArgvW, so the string is split exactly as the program it
    names would split it.

    shlex's POSIX mode was the bug. It treats a backslash as an ESCAPE, so "bash C:\dir\hook.sh"
    tokenised to "C:dirhook.sh" - a path that cannot exist, silently dropped by the pathish test,
    leaving the caller with nothing to check. Approximating the rules with shlex-minus-escapes
    fixed the common shapes but still mis-read the C runtime's own `"a\"b"` quoting, so the real
    parser is called instead: it removes the class of problem rather than the instances.

    Kept identical in gate.py and diffbehave.py.

    NOT the same question as `shell_text.split_for_tool`, and the two are deliberately not merged.
    This one splits a command line THIS MACHINE will run, so keying on `os.name` and calling the
    host's own parser is exactly right. That one splits a TOOL's command string, which arrives in
    the tool's language whatever the host, so it keys on the tool and implements the rules in pure
    Python - a host-only call would be unavailable when a PowerShell command reaches a hook on
    Linux, and untestable on the platform most of this suite runs on.
    """
    if os.name != "nt":
        return shlex.split(command)
    return _windows_argv(command)


def _expand(token: str, home: StrPath | None) -> str:
    """`~` and `$HOME` expanded against `home`. Other variables are left alone on purpose."""
    home = str(home) if home is not None else str(Path.home())
    for prefix in ("~/", "$HOME/", "${HOME}/"):
        if token.startswith(prefix):
            return str(Path(home) / token[len(prefix):])
    return token


class SettingsUnreadable(ValueError):
    """A settings file that exists but cannot be read for its hooks: unopenable, not UTF-8, not
    JSON, or an event whose value is a string - the whole-file shapes Claude Code 2.1.289 itself
    rejects. Any other malformed entry is skipped and named by `scan_hook_registrations`.

    Its own error rather than an empty result, because an empty result is also the honest answer
    for a file with no hooks - and a caller that cannot tell the two apart reports a harness whose
    every hook is dead as clean."""

    def __init__(self, path: StrPath, reason: str) -> None:
        super().__init__("%s: %s" % (path, reason))
        self.path, self.reason = str(path), reason


def _load_settings(settings_path: StrPath) -> object:
    """The parsed settings object, None when the file does not exist, SettingsUnreadable else.

    Decoded as `utf-8-sig`: a BOM is what a Windows editor leaves, and reading it strictly made
    the file look like it registered nothing."""
    try:
        raw = Path(settings_path).read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SettingsUnreadable(settings_path, "unreadable: %s" % exc) from exc
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise SettingsUnreadable(settings_path, "not UTF-8: %s" % exc) from exc
    except ValueError as exc:
        raise SettingsUnreadable(settings_path, "not valid JSON: %s" % exc) from exc


@overload
def _as(value: object, kind: type[dict[Any, Any]], what: str, malformed: list[str]
        ) -> JsonObject | None: ...
@overload
def _as(value: object, kind: type[list[Any]], what: str, malformed: list[str]
        ) -> list[object] | None: ...
@overload
def _as(value: object, kind: type[str], what: str, malformed: list[str]) -> str | None: ...
def _as(value: object, kind: type[object], what: str, malformed: list[str]) -> object:
    """`value` when it is a `kind` (None reads as empty); else None, with `what` named in
    `malformed` - the entry is skipped and the rest of the file still read."""
    if value is None:
        return kind()
    if not isinstance(value, kind):
        malformed.append("%s is %s, not a %s - skipped" % (what, type(value).__name__, kind.__name__))
        return None
    return value


def scan_hook_registrations(settings_path: StrPath) -> tuple[list[Registration], list[str]]:
    """(registrations, malformed) for a settings file.

    `registrations` is (event, matcher, command) for every hook the file registers; `malformed`
    names each entry of the wrong shape that was skipped. Measured on Claude Code 2.1.289: a
    malformed entry leaves the file's other hooks running, so it is skipped and named rather than
    the whole file refused - refusing reported a live harness as dead. Raises SettingsUnreadable
    only for what that version rejects as a whole file: unreadable, not UTF-8, not JSON, or an
    event whose value is a string. Empty when the file has no hooks or does not exist, so "none"
    and "could not look" never share an answer."""
    data = _load_settings(settings_path)
    if data is None:
        return [], []
    malformed: list[str] = []
    out: list[Registration] = []
    data = _as(data, dict, "the top level", malformed)
    hooks = _as(data.get("hooks"), dict, '"hooks"', malformed) if data is not None else None
    for event, groups in (hooks or {}).items():
        if isinstance(groups, str):
            raise SettingsUnreadable(settings_path, '"hooks.%s" is a string, not a list' % event)
        for group in _as(groups, list, '"hooks.%s"' % event, malformed) or []:
            group = _as(group, dict, 'a "hooks.%s" group' % event, malformed)
            if group is None:
                continue
            matcher = group.get("matcher", "")
            for hook in _as(group.get("hooks"), list, '"hooks.%s[].hooks"' % event, malformed) or []:
                hook = _as(hook, dict, 'a "hooks.%s" hook' % event, malformed)
                command = hook.get("command") if hook is not None else None
                # A falsy command (0, [], {}, "") registers nothing, and Claude Code (measured on
                # 2.1.289) keeps the file's other hooks running, so it is skipped silently: it is
                # an empty entry, not a malformed one.
                if command:
                    command = _as(command, str, 'a "hooks.%s" command' % event, malformed)
                    if command is not None:
                        out.append((event, matcher, command))
    return out, malformed


def hook_registrations(settings_path: StrPath) -> list[Registration]:
    """(event, matcher, command) for every hook a settings file registers - `scan_hook_registrations`
    without the list of skipped entries."""
    return scan_hook_registrations(settings_path)[0]


def command_paths(command: str, home: StrPath | None = None) -> list[str]:
    """The file paths a shell command names. Only unambiguous ones - a token that still holds an
    unresolved ${VAR} is skipped rather than guessed at.

    The split is the platform's own now, so it cannot be asked about the other one; `_is_pathish`
    still can, and is where the per-platform shapes are tested from either OS.
    """
    try:
        tokens = split_command_line(command)
    except (ValueError, OSError):
        tokens = command.split()
    on_windows = os.name == "nt"
    found: list[str] = []
    for token in tokens:
        if not _is_pathish(token, on_windows):
            continue
        expanded = _expand(token, home)
        if "$" in expanded:
            continue
        found.append(expanded)
    return found


def registration_problems(settings_path: StrPath, home: StrPath | None = None
                          ) -> list[tuple[str, str, str]]:
    """Registered commands whose target file is missing, as (event, command, missing path).

    An mcp_tool handler has no command: its server's `.mcp.json` entry is what starts a process,
    so for a plugin's own server that entry is checked instead (`mcp_tool_problems`)."""
    problems: list[tuple[str, str, str]] = []
    for event, _matcher, command in hook_registrations(settings_path):
        for path in command_paths(command, home):
            if not Path(path).exists():
                problems.append((event, command, path))
    return problems + mcp_tool_problems(settings_path, home)


_PLUGIN_ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"


def _resolves(path: str, command: bool) -> bool:
    """Whether `path` names a file; a COMMAND with no extension also resolves on Windows through
    PATHEXT, because Claude Code starts a stdio server there through cmd.exe (measured: an
    extensionless `hook-server` ran `hook-server.cmd` beside it)."""
    if Path(path).exists():
        return True
    if not command or os.name != "nt" or Path(path).suffix:
        return False
    return any(Path(path + ext).exists() for ext in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if ext)


def mcp_server_problems(mcp_json: StrPath, home: StrPath | None = None) -> list[tuple[str, str]]:
    """(server, missing path) for each `.mcp.json` server whose command or an arg names a file
    that is not there.

    `${CLAUDE_PLUGIN_ROOT}` is expanded when the file sits at a plugin's root, as Claude Code does
    for a plugin's servers; a token still holding a variable is skipped rather than guessed at,
    and a bare command name (`npx`) is found on PATH at start, so it is not checked either.
    Raises SettingsUnreadable for a file that is not JSON, like the settings readers."""
    data = _load_settings(mcp_json)
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        return []
    plugin = owning_plugin(mcp_json)
    root = str(Path(mcp_json).parent) if plugin is not None and plugin == Path(mcp_json).parent else None
    problems: list[tuple[str, str]] = []
    for name, spec in servers.items():
        if not isinstance(spec, dict):
            continue
        args = spec.get("args")
        tokens = [spec.get("command"), *(args if isinstance(args, list) else [])]
        for index, token in enumerate(tokens):
            if not isinstance(token, str):
                continue
            if root is not None:
                token = token.replace(_PLUGIN_ROOT_VAR, root)
            path = _expand(token, home)
            if "$" in path or not _is_pathish(path, os.name == "nt"):
                continue
            if not _resolves(path, command=index == 0):
                problems.append((str(name), path))
    return problems


def _mcp_tool_handlers(settings_path: StrPath) -> Iterator[tuple[str, JsonObject]]:
    """(event, handler) for every mcp_tool handler a hooks file registers; wrong shapes skipped."""
    data = _load_settings(settings_path)
    hooks = data.get("hooks") if isinstance(data, dict) else None
    for event, groups in (hooks if isinstance(hooks, dict) else {}).items():
        for group in groups if isinstance(groups, list) else []:
            handlers = group.get("hooks") if isinstance(group, dict) else None
            for handler in handlers if isinstance(handlers, list) else []:
                if isinstance(handler, dict) and handler.get("type") == "mcp_tool":
                    yield str(event), handler


def _plugin_server_names(plugin: Path) -> tuple[str | None, set[str] | None]:
    """(the plugin's name, the server keys its `.mcp.json` defines, None when it defines none)."""
    manifest = _load_settings(plugin / ".claude-plugin" / "plugin.json")
    mcp = _load_settings(plugin / ".mcp.json")
    servers = mcp.get("mcpServers") if isinstance(mcp, dict) else None
    name = manifest.get("name") if isinstance(manifest, dict) else None
    return (str(name) if name is not None else None,
            {str(k) for k in servers} if isinstance(servers, dict) else None)


def mcp_tool_problems(settings_path: StrPath, home: StrPath | None = None) -> list[tuple[str, str, str]]:
    """(event, `mcp_tool <server>/<tool>`, what is missing) for each mcp_tool handler of a plugin's
    hooks.json that names the plugin's own server (`plugin:<name>:<key>`).

    The server must be in the plugin's `.mcp.json`, and its command and args must resolve
    (`mcp_server_problems`). A server outside the plugin - another plugin's, or one a user
    configures - is defined in a file this check does not own, so it yields no finding."""
    plugin = owning_plugin(Path(settings_path).parent)
    if plugin is None:
        return []
    name, defined = _plugin_server_names(plugin)
    mcp_json = plugin / ".mcp.json"
    problems: list[tuple[str, str, str]] = []
    for event, handler in _mcp_tool_handlers(settings_path):
        server = str(handler.get("server", ""))
        prefix, _sep, key = server.rpartition(":")
        if prefix != f"plugin:{name}":
            continue
        label = f"mcp_tool {server}/{handler.get('tool', '')}"
        if defined is None or key not in defined:
            problems.append((event, label, f"{mcp_json}: no server {key!r}"))
            continue
        problems += [(event, label, path) for srv, path in mcp_server_problems(mcp_json, home) if srv == key]
    return problems


def registered_paths(settings_paths: Iterable[StrPath], home: StrPath | None = None) -> set[str]:
    """Every file path any of these settings files registers, existing or not."""
    out: set[str] = set()
    for settings in settings_paths:
        for _event, _matcher, command in hook_registrations(settings):
            out.update(command_paths(command, home))
    return out


# --- retired shims: a tombstone has to behave like one ---------------------------------------

_RETIRED_RX = lazy_re(r"\bRETIRED\b")
# A string argument exits 1 too - Python prints it and exits 1 - so a shim that says WHY it is
# retired (`raise SystemExit("use x.py")`) exits non-zero; reading only digits called it success.
_NONZERO_EXIT_RX = lazy_re(
    r"(?:SystemExit|sys\.exit)\(\s*(?:[1-9]|[rRbBfFuU]{0,2}[\"'])|^[^\S\n]*exit\s+[1-9]", re.M)


def is_retired_shim(path: StrPath) -> bool:
    """True when the file announces itself retired in its opening lines."""
    try:
        head = Path(path).read_text(encoding="utf-8", errors="replace")[:1200]
    except OSError:
        return False
    return bool(_RETIRED_RX.search(head))


# Only ever asked WHETHER a path is named, so one character before the last slash is as good as
# the whole leading path, and each component is then scanned once rather than once per start.
_SCRIPT_PATH_RX = lazy_re(r"[\w.-]/[\w.-]+\.(?:py|sh)\b")
# A name starts where its run starts (the leftmost match always did), so a long run without a
# script suffix is not rescanned from each of its characters.
_SCRIPT_NAME_RX = lazy_re(r"(?<![\w.-])[\w.-]+\.(?:py|sh)\b")


def _names_replacement(text: str, own_name: str) -> bool:
    """True when the tombstone points a reader somewhere else.

    Phrase-matching is the wrong instrument here: real tombstones say "superseded by", "ships with
    the plugin as", or simply give the path, and a first pass looking for "Replacement:" called a
    perfectly good shim broken. What actually matters is whether another script is named - either
    as a path, or as a basename that is not this file's own."""
    if _SCRIPT_PATH_RX.search(text):
        return True
    return bool({m.group(0) for m in _SCRIPT_NAME_RX.finditer(text)} - {own_name})


def is_executable(path: StrPath, posix: bool | None = None) -> bool:
    """True if the file carries a POSIX executable bit.

    Windows has no such bit, and os.access(X_OK) there returns True for ANY existing file. Asked
    bare, it reports every retired shim as "still executable" - a finding that is always true and
    never informative - and it makes the `elif not live.exists()` branch in graveyard_entries()
    unreachable, silently retiring a real check. Where the concept does not exist, say False.
    """
    on_posix = (os.name == "posix") if posix is None else posix
    if not on_posix:
        return False
    return os.access(path, os.X_OK)


def shim_problems(path: StrPath, registered: Iterable[str] = (),
                  home: StrPath | None = None) -> list[str]:
    """What is wrong with a retired shim, empty when it is a well-formed tombstone.

    A shim that exits zero is worse than no shim: the caller sees success and carries on, so the
    guard reads as present and passing while it enforces nothing."""
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    problems: list[str] = []
    if is_executable(path):
        problems.append("still executable - a retired file should not be runnable")
    if not _NONZERO_EXIT_RX.search(text):
        problems.append("does not exit non-zero - a caller would read it as success")
    if not _names_replacement(text, path.name):
        problems.append("names no replacement - a reader cannot tell what to call instead")
    if str(path) in set(registered):
        problems.append("still registered in a settings file - it would fire and block")
    return problems


def orphan_scripts(hooks_dir: StrPath, registered: Iterable[str] = ()) -> list[Path]:
    """Scripts in `hooks_dir` that nothing registers and that are neither library nor tombstone.

    The convention the marketplace follows exactly: a hyphenated name is a hook entry point, an
    underscored name is an importable module. So an unregistered hyphenated script is a hook that
    can never fire."""
    hooks_dir = Path(hooks_dir)
    if not hooks_dir.is_dir():
        return []
    registered = set(registered)
    orphans: list[Path] = []
    for path in sorted(hooks_dir.iterdir()):
        if not path.is_file() or path.suffix not in (".py", ".sh"):
            continue
        if "-" not in path.stem or str(path) in registered:
            continue
        if is_retired_shim(path):
            continue
        orphans.append(path)
    return orphans


# --- tests that exist but cannot run ---------------------------------------------------------

_DIRECT_COLLECT_TIMEOUT_S = 180
_UV_FALLBACK_TIMEOUT_S = 240


def _run_pytest(argv: Sequence[str], timeout: float) -> subprocess.CompletedProcess[str]:
    """Real subprocess seam for a pytest collection attempt, direct or via the uv fallback.

    Explicit encoding/errors: with no encoding, subprocess decodes with the machine's locale
    codec and fails differently per platform - stdout comes back None on Windows, POSIX raises."""
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def uncollectable_tests(tests_dir: StrPath, python: str | None = None,
                        run: PytestRunner = _run_pytest,
                        resolve_uv: Callable[[], str | None] | None = None,
                        extra_deps: Sequence[str] = ()) -> list[Uncollectable]:
    """Test modules pytest cannot even import, as (path, message, unmeasured) triples.

    `unmeasured` is True only when the CHECK itself could not run - neither the launching
    interpreter nor a `uv run --with pytest` fallback could attempt collection. That is a fact
    about this machine's environment, not about the target, so it must never be reported under
    the same label as a real collection failure: a reader who cannot tell the two apart reads an
    unmeasured result as a defect, exactly what happened when this checker's own missing pytest
    surfaced as `[tests-uncollectable] pytest not installed`.

    A `tests/` dir that exists is not a `tests/` dir that runs. Every check that asks only
    "is there a test file?" reports a module green when it errors during collection.

    `extra_deps` are requirement strings the code under test declares for itself (a PEP 723
    script's inline `dependencies`, which `uv run` provides when the tool is launched). When the
    direct collection fails on a missing module and these are given, collection is retried under
    `uv run --with pytest --with <each>`, so a suite that passes under its tool's real launch is
    not reported dead for lacking deps the checker's own interpreter never had.

    `run` and `resolve_uv` are the injectable seams (a subprocess call, a PATH lookup); their
    defaults are the real collaborators."""
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return []
    direct_argv = [python or sys.executable, "-m", "pytest", "--collect-only", "-q",
                   "-p", "no:cacheprovider", str(tests_dir)]
    try:
        proc = run(direct_argv, timeout=_DIRECT_COLLECT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        return [(str(tests_dir), "could not run pytest: %s" % exc, True)]
    if proc.returncode in (0, 5):  # 5 = nothing collected, which is not a collection failure
        return []
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    pytest_missing = "No module named pytest" in text
    if pytest_missing or (extra_deps and "No module named" in text):
        return _collect_via_uv_fallback(tests_dir, run, resolve_uv or _default_resolve_uv,
                                        extra_deps, pytest_missing)
    return _parse_collection_failure(text, tests_dir)


def _default_resolve_uv() -> str | None:
    """Real `resolve_uv` seam: where `uv` sits on PATH, or None."""
    return shutil.which("uv")


def _collect_via_uv_fallback(tests_dir: Path, run: PytestRunner,
                             resolve_uv: Callable[[], str | None],
                             extra_deps: Sequence[str] = (), pytest_missing: bool = True
                             ) -> list[Uncollectable]:
    """Retry collection under `uv run --with pytest`, since uv is already required to launch this
    script and can provision pytest on demand. Only when this ALSO cannot run does the launching
    interpreter's missing pytest become an unmeasured result instead of a real measurement."""
    uv_path = resolve_uv()
    if not uv_path:
        missing = ("pytest is not importable by the launching interpreter" if pytest_missing else
                   "a module the tests import is missing and their declared dependencies could "
                   "not be provided")
        return [(str(tests_dir), "%s, and uv is not on PATH to fall back to - collection "
                 "unverified" % missing, True)]
    # --no-project: the retry provisions only what is named here, and must not sync a .venv of
    # whatever project the checker happens to be launched from.
    argv = [uv_path, "run", "--no-project", "--with", "pytest"]
    for dep in extra_deps:
        argv += ["--with", dep]
    argv += ["python", "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
             str(tests_dir)]
    try:
        proc = run(argv, timeout=_UV_FALLBACK_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return [(str(tests_dir), "uv run --with pytest fallback timed out after %ss - collection "
                 "unverified" % _UV_FALLBACK_TIMEOUT_S, True)]
    except (OSError, subprocess.SubprocessError) as exc:
        return [(str(tests_dir), "uv run --with pytest fallback failed to start: %s - collection "
                 "unverified" % exc, True)]
    if proc.returncode in (0, 5):
        return []
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if "No module named pytest" in text:
        return [(str(tests_dir), "pytest is not importable by the launching interpreter, and the "
                 "uv fallback did not provide it either - collection unverified", True)]
    return _parse_collection_failure(text, tests_dir)


def _parse_collection_failure(text: str, tests_dir: StrPath) -> list[Uncollectable]:
    """A real, target-attributable collection failure, as (path, message, unmeasured=False)."""
    out = [(_resolve_reported_path(line[len("ERROR "):].strip(), tests_dir),
            _first_error_line(text), False)
           for line in text.splitlines() if line.startswith("ERROR ")]
    if out:
        return out
    culprit = _internalerror_culprit(text, tests_dir)
    if culprit:
        path, exception = culprit
        return [(path, exception, False)]
    return [(str(tests_dir), _first_error_line(text) or "collection failed", False)]


def _resolve_reported_path(token: str, tests_dir: StrPath | None = None) -> str:
    """pytest's `ERROR <path>` rendered as an absolute path when it resolves.

    pytest prints that path relative to its own ROOTDIR, which is not this process's cwd. Two
    renderings both occur and only one used to survive: a `../../../../..` chain (when rootdir
    sits near the cwd) absolutised correctly, but a BARE `test_x.py` (when pytest makes the
    target dir itself the rootdir, which is what a Windows CI runner produced) resolved against
    the cwd, did not exist there, and was handed back as a bare relative name - the very
    "only resolves from one directory" defect this function exists to remove.

    So the target dir is tried as a base before the cwd. Anything that still does not point at a
    real file (a nodeid, an odd rendering) is left untouched rather than turned into an invented
    path."""
    bases: list[str] = []
    if tests_dir is not None:
        bases += [str(tests_dir), str(Path(tests_dir).parent)]
    bases.append(os.getcwd())
    for base in bases:
        candidate = os.path.abspath(os.path.join(base, token))
        if os.path.exists(candidate):
            return candidate
    return token


def _first_error_line(text: str | None) -> str:
    for line in (text or "").splitlines():
        if line.startswith("E   "):
            return line[4:].strip()
    return ""


_TB_FILE_RX = lazy_re(r'File "([^"]+)", line \d+')
_EXC_RX = lazy_re(r"^[A-Za-z_][A-Za-z0-9_.]*(Error|Exit|Exception)\b")


def _internalerror_culprit(text: str, tests_dir: StrPath) -> tuple[str, str] | None:
    """The test file a pytest INTERNALERROR blames, as (path, exception line), or None.

    A module raising SystemExit at import time never produces a normal `ERROR` line: pytest
    reraises it and dies with INTERNALERROR, so a parser reading only `ERROR ` reports the
    directory and loses the file. That is the exact shape of a test importing a retired shim."""
    base = os.path.abspath(str(tests_dir))
    blamed: str | None = None
    exception = ""
    for line in text.splitlines():
        match = _TB_FILE_RX.search(line)
        if match and os.path.abspath(match.group(1)).startswith(base):
            blamed = match.group(1)
        stripped = line.replace("INTERNALERROR>", "").strip()
        if _EXC_RX.match(stripped):
            exception = stripped
    return (blamed, exception or "raised during import") if blamed else None


# --- a local skill that shadows a shipped one -------------------------------------------------

def unmanaged_twins(local_skills_dir: StrPath,
                    shipped_descriptions: Mapping[str, str | None] | None,
                    threshold: float = 0.90) -> list[tuple[str, str, float]]:
    """Local skills whose description matches a shipped skill's, as (name, shipped name, ratio).

    The marketplace runs a mirror gate over the twins it knows about. A local copy is in nobody's
    map, so it drifts silently and an install keeps steering by whichever the router picks."""
    local_skills_dir = Path(local_skills_dir)
    if not local_skills_dir.is_dir():
        return []
    found: list[tuple[str, str, float]] = []
    for skill in sorted(d for d in local_skills_dir.iterdir() if d.is_dir()):
        description = frontmatter_description(skill / "SKILL.md")
        if not description:
            continue
        best: str | None = None
        best_ratio = 0.0
        for shipped_name, shipped_desc in (shipped_descriptions or {}).items():
            ratio = difflib.SequenceMatcher(None, description, shipped_desc or "").ratio()
            if ratio > best_ratio:
                best, best_ratio = shipped_name, ratio
        if best is not None and best_ratio >= threshold:
            found.append((skill.name, best, round(best_ratio, 3)))
    return found


def shipped_descriptions(skills_dir: StrPath) -> dict[str, str]:
    """{skill name: description} for a shipped catalogue, to compare local copies against."""
    skills_dir = Path(skills_dir)
    if not skills_dir.is_dir():
        return {}
    out: dict[str, str] = {}
    for skill in skills_dir.iterdir():
        if skill.is_dir():
            description = frontmatter_description(skill / "SKILL.md")
            if description:
                out[skill.name] = description
    return out


# --- front matter parity ----------------------------------------------------------------------

def _skill_lines(path: StrPath) -> list[str] | None:
    """The lines of a SKILL.md as every front-matter reader here sees them, or None if unreadable.

    Decoded by `skill_frontmatter.read_text` - BOM dropped, undecodable bytes REPLACED - so these
    structural checks read exactly the text the router and the catalog read. Each reader used to
    decode strictly on its own, and a single cp1252 byte raised UnicodeDecodeError out of the
    whole sweep; `frontmatter_undecodable` is where such a byte is reported instead."""
    text = skill_frontmatter.read_text(path)
    return None if text is None else text.lstrip("\ufeff").splitlines()


def frontmatter_undecodable(path: StrPath) -> str | None:
    """Where a SKILL.md stops being UTF-8 (`byte 0xe9 at offset 141`), or None when it is UTF-8
    or cannot be read at all (a missing file is the callers' problem, reported elsewhere)."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    return _undecodable_in(data)


def _undecodable_in(data: bytes) -> str | None:
    """`frontmatter_undecodable` over bytes already read."""
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return "byte 0x%02x at offset %d" % (data[exc.start], exc.start)
    return None


def frontmatter_unterminated(path: StrPath) -> bool:
    """True when a SKILL.md opens a front-matter block that never closes on a line of its own.

    The failure shape is a closing `---` glued to the end of the last value
    (`...ship an OVM change.---`). Every reader in this module splits on a bare `---` substring,
    so they all recover the right value and no other check here notices - the file reads as
    perfectly fine until a loader that wants the delimiter on its own line refuses it.
    """
    return _unterminated_in(_skill_lines(path))


def _unterminated_in(lines: Sequence[str] | None) -> bool:
    """`frontmatter_unterminated` over lines already read (None when unreadable)."""
    if lines is None:
        return False
    if not lines or lines[0].strip() != "---":
        return False  # no front matter at all is a different problem, reported by the callers
    return not any(line.strip() == "---" for line in lines[1:])


def _fenced_lines(lines: Sequence[str]) -> set[int]:
    """Indices of lines in a fenced code block, fence lines included, by the shared fence rule
    (`tell_chars.code_line_flags`). Skills that DOCUMENT front matter show one in a fence, so a scan
    that cannot see fences reads the example as a real second block."""
    return {index for index, is_code in enumerate(tell_chars.code_line_flags(lines)) if is_code}


def _bare_delimiters(lines: Sequence[str]) -> list[int]:
    """Indices of `---` lines that stand alone outside any code fence."""
    fenced = _fenced_lines(lines)
    return [i for i, line in enumerate(lines)
            if i not in fenced and line.strip() == "---" and not line.startswith("    ")]


def _top_level_keys(lines: Sequence[str]) -> list[tuple[str, int]]:
    """`key` names that begin a line, in order, with the index each was found at."""
    found: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = _FRONTMATTER_KEY.match(line)
        if match:
            found.append((match.group(1), index))
    return found


#: The keys that make a `---`-delimited region a front matter rather than a horizontal rule.
FRONTMATTER_KEYS = frozenset({"name", "description"})


def frontmatter_second_block(path: StrPath) -> int | None:
    """The 1-based line of a second front-matter-shaped block, or None.

    Every other reader in this module splits on the FIRST bare `---`, so anything past the
    closing delimiter is an unexamined remainder: a smuggled block with a divergent description
    passes all of them. A bare `---` in the body is an ordinary horizontal rule though, so a
    delimiter alone proves nothing - what makes a later region a second FRONT MATTER is that it
    carries front-matter keys."""
    return _second_block_in(_skill_lines(path))


def _second_block_in(lines: Sequence[str] | None) -> int | None:
    """`frontmatter_second_block` over lines already read (None when unreadable)."""
    if not lines or lines[0].strip() != "---":
        return None
    closes = [i for i in _bare_delimiters(lines) if i > 0]
    if len(closes) < 2:
        return None
    for position, opener in enumerate(closes[1:], start=1):
        end = closes[position + 1] if position + 1 < len(closes) else len(lines)
        keys = {name for name, _ in _top_level_keys(lines[opener + 1:end])}
        if FRONTMATTER_KEYS & keys:
            return opener + 1
    return None


def frontmatter_scalar_colon(path: StrPath) -> str | None:
    """The front-matter key whose plain scalar holds a YAML-breaking colon, or None.

    A `: ` inside an unquoted value makes YAML read a nested mapping, and a trailing `:` does
    the same, so the whole block stops being valid YAML. Nothing here notices: every reader
    above is a regex that recovers the value regardless, which is why three shipped skills
    carried one. Quoted and block scalars are exempt - the colon is inside the quoting - and
    the CSO rules reject those styles separately."""
    return _scalar_colon_in(_skill_lines(path))


def _scalar_colon_in(lines: Sequence[str] | None) -> str | None:
    """`frontmatter_scalar_colon` over lines already read (None when unreadable)."""
    if not lines or lines[0].strip() != "---":
        return None
    closes = [i for i in _bare_delimiters(lines) if i > 0]
    if not closes:
        return None
    block = lines[1:closes[0]]
    keys = _top_level_keys(block)
    for position, (name, index) in enumerate(keys):
        value = block[index].split(":", 1)[1].strip()
        if not value or value[0] in (">", "|", '"', "'"):
            continue          # a nested mapping, or a quoting style the CSO rules own
        end = keys[position + 1][1] if position + 1 < len(keys) else len(block)
        folded = " ".join(" ".join([value, *block[index + 1:end]]).split())
        if ": " in folded or folded.endswith(":"):
            return name
    return None


class _YamlLoader(Protocol):
    """The one method of a ruamel `YAML` loader that `_load_yaml` hands out."""

    def load(self, stream: str) -> object: ...


def _bound_load(loader: _YamlLoader) -> Callable[[str], object]:
    """`loader.load`, typed through `_YamlLoader`: ruamel leaves `stream` unannotated."""
    return loader.load


def _load_yaml() -> Callable[[str], object] | None:
    """PyYAML, ruamel as a fallback, or None when neither is installed.

    A seam rather than a bare import so the no-library path is testable: nothing provisions a
    hook's dependencies, so "no parser" is a real runtime state, not a hypothetical."""
    try:
        import yaml                                   # noqa: PLC0415 - optional dependency
        return yaml.safe_load
    except ImportError:
        pass
    try:
        from ruamel.yaml import YAML                  # noqa: PLC0415 - optional dependency
    except ImportError:
        return None
    return _bound_load(YAML(typ="safe"))


def frontmatter_yaml_error(path: StrPath) -> str | None:
    """What a real YAML parser rejects about the front-matter block, or None.

    The stdlib checks above are shaped for the malformations that have actually occurred here;
    a parser catches the ones nobody predicted (an unclosed flow sequence, a bad indicator).
    It returns None BOTH when the block is valid and when no parser is installed - a hook gets
    a bare interpreter, so the deep pass has to degrade to the stdlib rules rather than raise.
    CI installs PyYAML, so the two run at deliberately different depths, in favour of catching
    more where a library is available.

    It does NOT catch a duplicate key: YAML permits one and the parsers here keep the last
    silently, so `frontmatter_problems` cannot see that through this route."""
    if _load_yaml() is None:
        return None
    return _yaml_error_in(_skill_lines(path))


def _yaml_error_in(lines: Sequence[str] | None) -> str | None:
    """`frontmatter_yaml_error` over lines already read (None when unreadable)."""
    load = _load_yaml()
    if load is None:
        return None
    if not lines or lines[0].strip() != "---":
        return None
    closes = [i for i in _bare_delimiters(lines) if i > 0]
    if not closes:
        return None
    try:
        parsed = load("\n".join(lines[1:closes[0]]))
    except Exception as exc:                          # noqa: BLE001 - any parser complaint counts
        return str(exc).splitlines()[0].strip()
    if not isinstance(parsed, dict):
        return "front matter is %s, not a mapping" % type(parsed).__name__
    return None


def frontmatter_file_problems(md: StrPath, label: str, expect_name: str | None = None
                              ) -> list[str]:
    """Front-matter failures for ONE SKILL.md, as a list of messages.

    Split out from `frontmatter_problems` so the commit gate can run the same checks over the
    files a change touches. Two callers, one implementation: a second copy would drift, and the
    half that drifted would be the one nobody runs."""
    # Read once: each check below used to open the file itself, seven reads per SKILL.md. The
    # text is decoded exactly as `skill_frontmatter.read_text` decodes it (BOM dropped, bad bytes
    # replaced), so every check still sees what the router and the catalog see.
    try:
        data = Path(md).read_bytes()
    except OSError:
        data = None
    text = None if data is None else data.decode("utf-8-sig", errors="replace")
    lines = None if text is None else text.lstrip("\ufeff").splitlines()
    block = None if text is None else skill_frontmatter.frontmatter_block(text)
    problems: list[str] = []
    undecodable = None if data is None else _undecodable_in(data)
    if undecodable is not None:
        problems.append("%s: SKILL.md is not valid UTF-8 (%s) - every reader here replaces the "
                        "bad bytes, so the name and description that ship are not the ones in "
                        "the file; re-save it as UTF-8." % (label, undecodable))
    if _unterminated_in(lines):
        problems.append("%s: SKILL.md front matter never closes - the `---` is glued to the "
                        "end of a value instead of standing on its own line." % label)
    second = _second_block_in(lines)
    if second is not None:
        problems.append("%s: SKILL.md carries a second front matter at line %d - every "
                        "reader stops at the first closing delimiter, so those keys ship "
                        "unexamined." % (label, second))
    broken = _yaml_error_in(lines)
    if broken is not None:
        problems.append("%s: the YAML parser rejects the front matter - %s. (Skipped when no "
                        "YAML library is installed, so the stdlib checks stay the floor.)"
                        % (label, broken))
    colon = _scalar_colon_in(lines)
    if colon is not None:
        problems.append("%s: front-matter `%s:` holds a `: ` (or ends with `:`) in a plain "
                        "scalar, so the block is not valid YAML - reword it with ` - `. The "
                        "regex readers here recover the value and notice nothing."
                        % (label, colon))
    name = skill_frontmatter.field(block, "name")
    if name is None:
        problems.append("%s: SKILL.md has no `name:` in its front matter." % label)
    else:
        # Both, not one or the other: an over-cap name that ALSO disagrees with its directory has
        # two separate things to fix, and reporting only the first sends the author back twice.
        if len(name) > NAME_CAP:
            problems.append("%s: front-matter name is %d characters, over the %d cap - the name "
                            "is what the router keys on and what the loader matches against the "
                            "directory, so shorten it (and the directory with it)."
                            % (label, len(name), NAME_CAP))
        if expect_name is not None and name != expect_name:
            problems.append("%s: front-matter name is %r but the directory is %r - the router "
                            "keys on one and the loader on the other." % (label, name, expect_name))
    description = skill_frontmatter.field(block, "description")
    if description is None:
        problems.append("%s: SKILL.md has no `description:` - nothing can route to it." % label)
    else:
        problems.extend(cso_failures_for(label, description))
    return problems


def frontmatter_problems(skills_dir: StrPath) -> list[str]:
    """Per-skill front-matter failures across a whole skills dir."""
    skills_dir = Path(skills_dir)
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for skill in sorted(d for d in skills_dir.iterdir() if d.is_dir()):
        md = skill / "SKILL.md"
        if md.is_file():
            problems.extend(frontmatter_file_problems(md, skill.name, expect_name=skill.name))
    return problems


# --- graveyards: retired artifacts left where they read as live -------------------------------

def graveyard_entries(root: StrPath) -> list[GraveyardEntry]:
    """Retired artifacts that a reader would mistake for live ones, as (path, why).

    A `.orig-<date>` beside its replacement is the SANCTIONED way to retire a file here, so it is
    not flagged for existing. It is flagged when it is still executable, or when the file it backs
    up is gone and it has quietly become the only copy."""
    root = Path(root)
    if not root.is_dir():
        return []
    walk = _graveyard_walk(root)
    found: list[GraveyardEntry] = []
    for path in sorted(walk.backups):
        if not path.is_file():
            continue
        live = path.parent / path.name.split(".orig-")[0]
        if is_executable(path):
            found.append((path, "retired backup is still executable"))
        elif not live.exists():
            found.append((path, "backs up %s, which no longer exists" % live.name))
    for path, count in sorted(walk.parked.items()):
        found.append((path, "parked dir holding %d skill(s); indistinguishable from live at a "
                            "glance" % count))
    found.extend(_stale_bytecode(walk))
    found.extend(_stale_nodeids(walk))
    return found


class _GraveyardWalk:
    """What one pruned walk of a root found: `.orig-*` files, `__pycache__/*.pyc`, pytest node-id
    caches, every `.py` source (as a `/`-separated path relative to the root), and each top-level
    `*.bak` dir with the skills directly in it. One walk feeds every graveyard check, so a root
    holding many `.pytest_cache` dirs is not re-walked once per cache."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.parked: dict[Path, int] = {}
        self.backups: list[Path] = []
        self.bytecode: list[Path] = []
        self.nodeid_caches: list[Path] = []
        self.sources: set[str] = set()


def _graveyard_walk(root: StrPath) -> _GraveyardWalk:
    """Walk `root` once, never descending PRUNE_DIRS: a virtualenv or node_modules holds no
    first-party artifact and can be larger than everything else together. The two caches a check
    reads are opened at their known path rather than walked. Paths stay strings in the loop: a
    Path per file costs more than the walk itself."""
    walk = _GraveyardWalk(Path(root))
    top = str(walk.root)
    parked: dict[str, int] = {}
    for dirpath, dirnames, filenames in os.walk(top):
        dirnames[:] = [d for d in dirnames if not os.path.isjunction(os.path.join(dirpath, d))]
        if dirpath == top:
            parked = {os.path.join(top, d): 0 for d in dirnames if d.endswith(".bak")}
        elif "SKILL.md" in filenames and os.path.dirname(dirpath) in parked:
            parked[os.path.dirname(dirpath)] += 1
        if "__pycache__" in dirnames:
            try:
                walk.bytecode.extend(e for e in Path(dirpath, "__pycache__").iterdir()
                                     if e.suffix == ".pyc")
            except OSError:
                pass
        if ".pytest_cache" in dirnames:
            cache = Path(dirpath, ".pytest_cache", "v", "cache", "nodeids")
            if cache.is_file():
                walk.nodeid_caches.append(cache)
        dirnames[:] = [d for d in dirnames if d not in PRUNE_DIRS]
        rel = dirpath[len(top):].lstrip("\\/").replace(os.sep, "/")
        prefix = rel + "/" if rel else ""
        for name in filenames:
            if ".orig-" in name:
                walk.backups.append(Path(dirpath, name))
            if name.endswith(".py"):
                walk.sources.add(prefix + name)
    walk.parked = {Path(k): v for k, v in parked.items()}
    return walk


def _stale_bytecode(walk: _GraveyardWalk) -> list[GraveyardEntry]:
    """Compiled modules whose source is gone - the usual trace of a deleted script."""
    out: list[GraveyardEntry] = []
    for pyc in sorted(walk.bytecode):
        source = pyc.parent.parent / (pyc.name.split(".")[0] + ".py")
        if not source.exists():
            out.append((pyc, "bytecode for %s, which no longer exists" % source.name))
    return out


def _relative_posix(path: PurePath, base: PurePath) -> str:
    """`path` relative to `base`, with `/` separators - the form pytest writes node ids in on
    every OS. A native Windows relative path has `\\`, so no cached id would ever match it."""
    return path.relative_to(base).as_posix()


def _stale_nodeids(walk: _GraveyardWalk) -> list[GraveyardEntry]:
    """Cached pytest node ids naming a test file that is gone."""
    out: list[GraveyardEntry] = []
    for cache in sorted(walk.nodeid_caches):
        try:
            ids = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        base = _relative_posix(cache.parents[3], walk.root)
        prefix = "" if base == "." else base + "/"
        missing = sorted({i.split("::")[0] for i in ids if isinstance(i, str)}
                         - {p[len(prefix):] for p in walk.sources if p.startswith(prefix)})
        for name in missing:
            out.append((cache, "caches node ids for %s, which no longer exists" % name))
    return out


# --- a local file the plugin also ships -------------------------------------------------------
# Contributing upstream is ASYNCHRONOUS for anyone without commit rights: the PR lands in a later
# session, so at the moment the twin appears there is nobody standing at the contribution to retire
# the local copy. Retiring at contribute time cannot close that window, and the duplicate then
# survives every routine pass because each existing check asks a question it still satisfies. A
# recurring dedup pass is what closes it.

def shipped_file_index(shipped_root: StrPath) -> dict[str, Path]:
    """{basename: path} for every .py a plugin ships - its hooks/ plus every skill's scripts/tools."""
    root = Path(shipped_root)
    index: dict[str, Path] = {}
    if not root.is_dir():
        return index
    for sub in ("hooks", "skills"):
        base = root / sub
        if not base.is_dir():
            continue
        for p in rglob_skipping_junctions(base, "*.py"):
            if "__pycache__" in p.parts or "tests" in p.parts:
                continue
            index.setdefault(p.name, p)
    return index


def duplicate_shipped_files(local_dirs: Iterable[StrPath], shipped_root: StrPath
                            ) -> list[tuple[str, str, Literal["identical", "drifted"]]]:
    """(local, shipped, status) per local .py whose basename the plugin also ships.

    status is "identical" (safe to retire) or "drifted" (NOT safe to retire yet). The distinction is
    load-bearing: a local copy can be drifted because it is AHEAD - a fix applied locally, or a wider
    scope - and deleting that to "dedup" destroys the improvement instead of sharing it. A drifted
    pair is a CONTRIBUTE signal first and a retire signal only afterwards.

    A RETIRED tombstone is skipped: it is the completed retirement, and reporting it would push a
    reader to delete the very thing that makes a stale caller fail loudly."""
    index = shipped_file_index(shipped_root)
    out: list[tuple[str, str, Literal["identical", "drifted"]]] = []
    if not index:
        return out
    for d in local_dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for p in sorted(rglob_skipping_junctions(d, "*.py")):
            if "__pycache__" in p.parts or p.name not in index:
                continue
            if is_retired_shim(p):
                continue
            twin = index[p.name]
            try:
                same = p.read_bytes() == twin.read_bytes()
            except OSError:
                continue
            out.append((str(p), str(twin), "identical" if same else "drifted"))
    return out
