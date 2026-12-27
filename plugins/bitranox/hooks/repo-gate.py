#!/usr/bin/env python3
"""Pre-commit / CI gate for the bitranox-skills marketplace repo.

Enforces the repo's mandatory invariants in two interchangeable modes that share one
set of checks:

  * Hook mode (default): PreToolUse(Bash|PowerShell). Reads the event JSON on stdin and acts ONLY
    when the command is a `git commit` or `gh pr create`. On a violation it exits 2 to
    block the commit and prints what to fix; otherwise exits 0. Every error path exits 0
    so a broken gate never wedges a turn.
  * CI mode (`--ci`): runs the same checks against the working tree, prints a summary,
    and exits 1 on any violation (0 otherwise). Meant for GitHub Actions as a reporting
    check.

Exit codes of the CLI modes (--ci, --pre-push, --mirrors, --mirror-of, --pytest-only,
--print-test-deps): 0 clean, 1 a finding, 2 the gate could not run - it crashed, ran outside the
repo, lacked CI's test dependencies, or pytest did not produce a test result (could not start,
collected nothing, a collection/usage/internal error). 2 wins over 1: a run that could not finish
is not a complete list of findings. Only hook mode keeps the never-wedge rule that a crash exits 0.

CRITICAL: this plugin is installed globally, so the Bash|PowerShell hook fires in EVERY repo the
user commits in. The gate first verifies it is actually inside the bitranox-skills repo
(plugins/bitranox/.claude-plugin/plugin.json with name "bitranox"). In any other repo it runs
none of the checks below; the one thing it does there is `gate_tool_repo_mirror`: if that repo
ships a skill mirrored into the marketplace and the pair has drifted, a commit is blocked (exit
2). A repo that ships no mirrored skill passes silently (exit 0); one whose twin cannot be
compared (no marketplace checkout) passes and says so through additionalContext.

Checks:
  1. tests-exist  - every skill/hook package that ships non-demo .py has a tests/ dir
                    with at least one test_*.py (demos/ and examples/ are exempt).
  2. pytest       - the test suite passes. --ci and --pre-push run all of it; a push seen by the
                    hook runs hooks/tests, unless a green --pre-push verdict of the same commit is
                    recorded; a commit runs the tests its changed files reach (`commit_suite`).
  3. json-valid   - plugin.json, marketplace.json, hooks.json, dispatch.json all parse.
  4. lf-endings   - no tracked *.py/*.sh/*.json/*.jsonl contains a CRLF.
  5. version-bump - HOOK MODE ONLY (maintainer pre-commit): if anything under plugins/
                    changed vs origin/master, plugin.json version must differ. Skipped in
                    CI: bumping is a merge/release decision, not a contributor's PR gate.
  6. skill-mirrors - HOOK MODE ONLY: a skill that also ships from its own tool repo must
                    match that twin apart from the documented divergences. Local only,
                    because the twins are sibling repos that a CI clone does not have.
                    The side being committed is read at its index (commit) or HEAD (push),
                    except that a commit taking files from disk itself (`-a`, `-i <paths>`,
                    `<paths>`) is read as git will build it (`CommitSelection`);
                    the other side at its published ref plus what it committed since, so
                    another session's half-done edit never blocks a commit. A commit that
                    matches the other side's uncommitted text EXACTLY passes with a notice to
                    commit that side next (a change made to both copies at once); a push
                    never does. Never fetches. In a tool repo, a push that sends only tags
                    is not checked (`pushes_only_tags`): a tag ships no SKILL.md, and the
                    release order pushes the tag before the twin may name its version. The
                    tag must already exist when the push is judged, so create it in an
                    earlier command; a name that resolves to nothing stays gated.
                    Run `repo-gate.py --mirrors` to audit every pair, changed or not, at the
                    newest text of both sides, with any ref last fetched over 7 days ago named.
  7. changelog    - BOTH MODES: the version plugin.json names must have a `## [version]`
                    CHANGELOG.md heading. Stated as an invariant rather than a diff, because a
                    diff against origin/master is inert in CI on a push (by then the bump IS
                    origin/master). Pairs with version-bump: that one makes a shipped change
                    carry a version, this one makes a version carry its entry.
  8. claude-plugin - --ci AND PRE-PUSH ONLY (the whole-suite moments): `claude plugin validate`
                    on the marketplace and the plugin, and `claude plugin test` for the mod's
                    TypeScript tests. Local in practice: where `claude` is not on PATH (a CI
                    runner) it is skipped with a printed reason (`check_claude_plugin`).
  9. skill-decisions - BOTH MODES: a skill's `.skillwriter/decisions.jsonl` holds its text. The
                    hook and the pre-push read each skill the change touches at what it ships
                    and refuse a live rule anchor gone from its Markdown, a ledger line present
                    at the fork point changed or removed, or a ledger that does not parse
                    (`check_skill_decisions`); CI checks every ledger in the checkout
                    (`check_all_skill_decisions`) and runs the per-change check at HEAD, which
                    on a pull request also judges the append-only half.

The collaborators the gate reaches beyond its arguments - the mirror pair table, the pytest run,
the claude check, the PATH lookup, the verdict environment and clock - arrive as one `GateParts`
bundle, so a caller can replace them.

Verdict reuse (`--pre-push` only): a green run on a clean tree records its verdict in the
worktree's git dir (`VERDICT_FILE`), and a later `--pre-push` whose key matches and whose verdict
is under `VERDICT_MAX_AGE` old prints so and exits 0 without running the checks. Gating by hand is
`bash githooks/pre-push < /dev/null`, the same mode and dependency set, so the push after it reuses
its verdict instead of running the ~12-minute suite a second time on one state.

Hook mode has a deadline: Claude Code gives a hook 600 s, and a hook past it does not stop the
command it was checking. `HOOK_DEADLINE_SECONDS` after the gate started, a suite still running is
ended with everything it started, and the commit or push is refused as not checked.

Decisions:
  - The key is HEAD, origin/master, `sys.version` with every installed distribution, `claude
    --version`, the denylist digest and each mirror twin's HEAD and published commit
    (`verdict_key`, `verdict_environment`); a change to any one re-runs the gate. Pinned by
    test_a_new_commit_runs_the_gate_again, test_a_moved_origin_master_runs_the_gate_again,
    test_a_changed_environment_runs_the_gate_again and the three test_the_real_environment_* tests.
  - A twin's uncommitted text is not in the key: a push compares the twin at what it published
    and committed (`published_files`). Pinned by
    test_the_real_environment_sees_a_new_commit_in_a_mirror_twin.
  - No verdict is recorded or reused unless `git status --porcelain --untracked-files=all` is empty:
    pytest and several checks read the working tree, and an untracked test file is collected.
    Pinned by test_a_dirty_tree_neither_records_nor_reuses_a_verdict.
  - A verdict is recorded only when the key and a clean tree still hold at the end of the run, so
    a commit made while the suite ran is never credited. Pinned by
    test_a_head_moved_during_the_run_records_no_verdict. The line that says so names each input
    that changed by its label (HEAD, origin/master, dists, a twin, the working tree) and never
    prints a value: "the commit, the tree or the environment" left the reader to find out which, and
    a twin repo another session pushed looked like a fault of the run. Pinned by the
    test_the_no_verdict_line_names_* tests.
  - No verdict when the suite would run under a uv environment resolved on the spot
    (`pytest_interpreter`): its package versions are not this interpreter's, so the key could not
    see them. Not pinned by a test: a fixture cannot lack the CI set while running pytest.
  - A verdict lives `VERDICT_MAX_AGE` (one hour) and not before its own write time: that bounds what
    the key cannot see (the shell environment, files outside the repo that tests read). Pinned by
    test_a_verdict_past_its_age_limit_runs_the_gate_again and
    test_a_verdict_dated_in_the_future_runs_the_gate_again.
  - A red or could-not-run result deletes the verdict; a missing or malformed file reads as none.
    Pinned by test_a_red_run_records_nothing_and_drops_the_old_verdict and
    test_a_corrupt_verdict_file_runs_the_gate_again.
  - `VERDICT_NO_REUSE_ENV` forces a run (and records its result). Pinned by
    test_the_kill_switch_runs_the_gate_again.
  - Rejected: reusing a `--ci` verdict for a push, or a pre-push verdict for `--ci`: `--ci` skips
    version-bump, ragged tables, skill review and mirrors. Pinned by
    test_ci_neither_records_nor_reuses_a_verdict.
  - Rejected: keying on `HEAD^{tree}` alone or on a `write-tree` of index plus untracked files: the
    first misses origin/master and the dependencies, the second credits a state no commit holds.
  - Rejected: recording a `--no-pytest` run: it did not run the suite. Pinned by
    test_a_run_without_pytest_records_no_verdict.
  - A suite that runs past the hook deadline refuses the command, naming the time and the by-hand
    gate; it never passes as "could not tell" (user decision 2026-12-14). hook_server.py refuses
    too, later, for a gate that hangs anywhere else. Pinned by
    test_a_suite_past_the_deadline_is_ended_and_refuses_the_commit.
  - A commit runs only the tests its changes reach, a push the whole suite (user decision
    2026-12-14; measured: hooks/tests alone takes 538 s of the 600 s a hook gets, while the median
    commit of a month reaches 77 s of it).
    Pinned by test_a_commit_runs_only_the_tests_its_change_reaches and
    test_a_push_in_hook_mode_runs_every_hook_test.
  - A push seen by the hook skips pytest when a `--pre-push` verdict for the same HEAD and
    origin/master is green, fresh and the tree clean, whatever interpreter wrote it: the git hook
    that follows still judges the full key, and without this a machine too slow for the deadline
    could never push from Claude Code. Every other check still runs. A push git runs no pre-push
    hook for (`--no-verify`, no core.hooksPath) gets no such credit. Pinned by
    test_a_push_in_hook_mode_accepts_the_green_pre_push_verdict,
    test_a_push_without_the_git_hook_runs_every_hook_test and
    test_a_verdict_of_another_commit_does_not_spare_a_push_the_suite.
  - Hook mode splits the suite over up to `HOOK_SHARDS` pytest processes: in one process all hook
    tests take 538 s, so a change that selects them all could never be committed within 540 s.
    Pinned by test_a_large_suite_is_split_over_several_processes.
  - Rejected: `onFailure: "block"` on the hooks.json entry. It would refuse every matched tool call
    in every repo whenever the server fails, not only an unchecked commit.
  - A walk over a skill dir never enters a Windows junction (`hc.rglob_skipping_junctions`):
    Path.rglob enters one, and one pointing at an ancestor repeats the tree or never ends.

Pure standard library; shells out to git and pytest via subprocess.
"""

import contextlib
import importlib.util
import json
import os
import re
import shlex
import time
import xml.etree.ElementTree as ET
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, TypeIs

_HOOKS_DIR = Path(__file__).resolve().parent
if str(_HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOKS_DIR))

from lazy_load import LazyPattern, lazy_module, lazy_re
import commit_suite  # noqa: E402
import harness_checks as hc  # noqa: E402
import mirrored_skills  # noqa: E402
import process_tree  # noqa: E402
import shell_text  # noqa: E402
import secret_patterns  # noqa: E402
import skill_decisions  # noqa: E402
import skill_frontmatter  # noqa: E402

if TYPE_CHECKING:
    import difflib
    import hashlib
    import shutil
    import subprocess
    import tempfile
    import tomllib
    import traceback
else:
    difflib = lazy_module("difflib")
    hashlib = lazy_module("hashlib")
    shutil = lazy_module("shutil")
    subprocess = lazy_module("subprocess")
    tempfile = lazy_module("tempfile")
    tomllib = lazy_module("tomllib")
    traceback = lazy_module("traceback")

# git commit / git push / gh pr create detection lives in `shell_text` now: a second hook asks the
# same question for its own reason (a commit is when work concludes, which is when the
# decision-review nudge fires), and two copies of this regex set would drift silently in both
# directions. Re-exported here because this module's own tests and callers name it.
is_gated_command = shell_text.is_gated_command


def _is_json_object(value: object) -> TypeIs[dict[str, Any]]:
    """True for a decoded JSON object; its keys are str by JSON's own grammar."""
    return isinstance(value, dict)


def _is_tuple(value: object) -> TypeIs[tuple[object, ...]]:
    return isinstance(value, tuple)


#: A path argument: a str or anything os.fspath turns into one.
type StrPath = str | os.PathLike[str]
#: A mapping decoded from JSON (a hook event, a manifest), whose values are checked where used.
type JsonObject = Mapping[str, Any]
#: An environment handed to a git child process; None inherits this process's.
type Env = Mapping[str, str] | None
#: A repo-relative path filter.
type PathFilter = Callable[[str], bool]
#: One regular file a listing names: (blob sha, repo-relative path).
type Blob = tuple[str, str]
#: subprocess.run, or a stand-in for it, run in text mode.
type Runner = Callable[..., subprocess.CompletedProcess[str]]


# The defaults below name these two instead of `shutil.which` and `subprocess.run`: reading the
# originals in a signature would import both modules while this file loads.
def _which(name: str) -> str | None:
    return shutil.which(name)


def _run(*args: Any, **options: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(*args, **options)


#: One markdown table row: (leading whitespace, blockquote prefix, the row text).
type TableRow = tuple[str, str, str]
#: A mirrored skill's comparable files: repo-relative posix path -> bytes.
type Files = dict[str, bytes]
#: Reads one side of a mirrored skill pair from its skill directory.
type FilesReader = Callable[[StrPath], Files]
#: (paths a checkout changed since a fork point, a reader of one such path's local bytes).
type LocalChanges = tuple[set[str], Callable[[str], bytes | None]]
#: (differing paths, sample diff lines of SKILL.md) between two readings of a mirrored pair.
type Differences = tuple[list[str], list[str]]
#: Receives one audit record per decision refusal.
type RefusalLog = Callable[[dict[str, str]], None]
#: (one checkout's refusal lines for a skill, the audit records those refusals gave).
type Refusal = tuple[list[str], list[dict[str, str]]]


def _git(root: StrPath, *args: str, env: Env = None) -> tuple[int, str, str]:
    try:
        out = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True,
                             encoding="utf-8", errors="replace", env=env)
        return out.returncode, out.stdout, out.stderr
    except Exception:  # noqa: BLE001
        return 1, "", ""


def _git_paths(root: StrPath, subcommand: str, *args: str, env: Env = None) -> tuple[int, list[str]]:
    """Enumerate paths from git NUL-separated, so no path is ever C-quoted.

    Without `-z`, git renders any non-ASCII path through `core.quotePath`: the caller receives the
    literal `"f\\303\\244hig.py"`, quotes included, which names no file on disk. Every read of it
    then raises, a fail-open skips that file, and the scan reports clean on a file it never read -
    the failure mode a scanner cannot notice about itself. `os.fsdecode` round-trips a name in any
    encoding the filesystem allows, which plain text-mode decoding does not.

    Returns (returncode, paths); a non-zero rc yields an empty list, and callers fail open on it
    exactly as before - being unable to enumerate is not evidence of a violation.
    """
    try:
        out = subprocess.run(["git", subcommand, "-z", *args], cwd=str(root), capture_output=True, env=env)
    except Exception:  # noqa: BLE001
        return 1, []
    if out.returncode != 0:
        return out.returncode, []
    return 0, [os.fsdecode(p) for p in out.stdout.split(b"\0") if p]


def repo_root(start: StrPath | None = None) -> Path | None:
    rc, out, _ = _git(Path(start) if start else Path.cwd(), "rev-parse", "--show-toplevel")
    if rc == 0 and out.strip():
        return Path(out.strip())
    return None


def hook_root(event: JsonObject) -> Path | None:
    """The repository a gated hook command lands in, or None; see `hook_landing`."""
    return hook_landing(event)[0]


def hook_landing(event: JsonObject) -> tuple[Path | None, bool]:
    """(the repository a gated hook command lands in or None, whether that was a FALLBACK guess).

    A hook runs where the SESSION sits, not where `cd <repo> && git commit` or `git -C <repo> push`
    lands. Measured 2026-09-27: commits made that way from a session parked in a stale main
    checkout were judged against that checkout, so five unbumped plugins/ commits passed and two
    later ones were blocked for a version they did not carry.

    Falls back to the session's own repository when the command does not move, or moves somewhere
    the text cannot name (`cd "$X"` with an `X` the command did not assign a literal) or that does
    not exist (a Windows path whose backslashes the tokenizer ate) - that is the old behaviour, so
    an unreadable command is no worse than before.
    A readable target outside any repository gives None: the git command fails there by itself,
    and there is nothing to judge.

    The second value is True exactly when the command moved somewhere the text could not name and
    the session's repository was judged instead, so a block can say so: measured 2026-10-19, such a
    fallback blocked a commit for a repository it was not touching, and the message gave no hint.
    """
    tool_input: JsonObject = event.get("tool_input") or {}
    command: str = tool_input.get("command") or ""
    base = os.path.normpath(event.get("cwd") or os.getcwd())
    target = shell_text.git_verb_dir(command, base, shell_text.GATED_GIT_VERBS,
                                     event.get("tool_name"))
    if target and os.path.normcase(target) == os.path.normcase(base):
        return repo_root(), False
    if not target or not os.path.isdir(target):
        return repo_root(), True
    return repo_root(target), False


def is_bitranox_skills(root: Path) -> bool:
    pj = root / "plugins" / "bitranox" / ".claude-plugin" / "plugin.json"
    if not pj.is_file():
        return False
    try:
        return json.loads(pj.read_text(encoding="utf-8")).get("name") == "bitranox"
    except Exception:  # noqa: BLE001
        return False


def _packages(root: Path) -> list[Path]:
    """The hooks dir plus each skill dir - the units that must carry tests."""
    base = root / "plugins" / "bitranox"
    pkgs = [base / "hooks"]
    skills = base / "skills"
    if skills.is_dir():
        pkgs += [d for d in sorted(skills.iterdir()) if d.is_dir()]
    return [p for p in pkgs if p.is_dir()]


def check_tests_exist(root: Path) -> list[str]:
    missing = [p.relative_to(root).as_posix() for p in hc.packages_missing_tests(_packages(root))]
    if missing:
        return ["These packages ship .py but have no tests/test_*.py:"] + [f"  {m}" for m in missing]
    return []


def check_json_valid(root: Path) -> list[str]:
    targets = [
        root / "plugins" / "bitranox" / ".claude-plugin" / "plugin.json",
        root / "plugins" / "bitranox" / ".mcp.json",
        root / ".claude-plugin" / "marketplace.json",
        root / "plugins" / "bitranox" / "hooks" / "hooks.json",
        root / "plugins" / "bitranox" / "hooks" / "dispatch.json",
    ]
    bad: list[str] = []
    for t in targets:
        if not t.is_file():
            continue
        try:
            json.loads(t.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            bad.append(f"  {t.relative_to(root).as_posix()}: {exc}")
    return ["Invalid JSON:"] + bad if bad else []


#: The file kinds `.gitattributes` pins to `eol=lf`, and so the ones the LF check reads.
_LF_SUFFIXES = (".py", ".sh", ".json", ".jsonl")
#: Index and tree modes of a regular file; a symlink's blob is its target and a gitlink has none.
_REGULAR_MODES = frozenset({"100644", "100755"})


def _lf_checked(rel: str) -> bool:
    return rel.endswith(_LF_SUFFIXES)


def _listed_blobs(root: StrPath, args: Sequence[str], env: Env = None,
                  keep: PathFilter = _lf_checked) -> tuple[int, list[Blob]]:
    """(rc, [(sha, path)]) of the regular files `ls-files -s` or `ls-tree -r` lists whose path
    ``keep`` accepts (default: the LF-checked suffixes)."""
    rc, rows = _git_paths(root, *args, env=env)
    found: list[Blob] = []
    for row in rows:
        meta, _, rel = row.partition("\t")
        fields = meta.split()
        if len(fields) == 3 and fields[0] in _REGULAR_MODES and keep(rel):
            found.append((fields[2] if args[0] == "ls-tree" else fields[1], rel))
    return rc, list(dict.fromkeys(found))     # an unmerged path is listed once per stage


def _shipped_blobs(root: Path, stage: Stage, keep: PathFilter = _lf_checked) -> tuple[int, list[Blob]]:
    """(rc, [(sha, path)]) of the blobs a commit or push at ``stage`` ships: HEAD's on a push, the
    index's on a commit, and the selection's on a commit that takes files from disk itself
    (`CommitSelection`; the index when git cannot build it, as `shipped_files` does). Only paths
    ``keep`` accepts are listed."""
    if not _is_commit(stage):
        return _listed_blobs(root, ("ls-tree", "-r", "HEAD"), keep=keep)
    if isinstance(stage, CommitSelection):
        with _selection_index(root, stage) as env:
            if env is not None:
                return _listed_blobs(root, ("ls-files", "-s"), env=env, keep=keep)
    return _listed_blobs(root, ("ls-files", "-s"), keep=keep)


def _read_blobs(root: StrPath, blobs: Sequence[Blob]) -> list[bytes] | None:
    """The bytes of each ``(sha, path)`` in ``blobs``, in order, read in ONE `git cat-file
    --batch`; None when git cannot read them all."""
    if not blobs:
        return []
    try:
        out = subprocess.run(["git", "cat-file", "--batch"], cwd=str(root), capture_output=True,
                             input="".join(sha + "\n" for sha, _ in blobs).encode("ascii"))
    except OSError:                          # no git to run
        return None
    if out.returncode != 0:
        return None
    data, at = out.stdout, 0
    contents: list[bytes] = []
    for _blob in blobs:
        end = data.find(b"\n", at)
        header = data[at:end].split()
        if end < 0 or len(header) != 3:
            return None                      # `<sha> missing`, or output this reader cannot follow
        size = int(header[2])
        contents.append(data[end + 1:end + 1 + size])
        at = end + 1 + size + 1
    return contents


def _blobs_with_crlf(root: StrPath, blobs: Sequence[Blob]) -> list[str] | None:
    """The paths among ``blobs`` whose blob holds a CRLF; None when git cannot read them."""
    contents = _read_blobs(root, blobs)
    if contents is None:
        return None
    return [rel for (_sha, rel), data in zip(blobs, contents, strict=True) if b"\r\n" in data]


def check_lf_endings(root: Path, stage: Stage | None = None) -> list[str]:
    """Refuse CRLF in a .py/.sh/.json BLOB the commit or push ships (``stage``, default the index).

    The blob, never the checkout ([620]): under Git for Windows' default core.autocrlf=true an LF
    blob is checked out with CRLF, so reading the working tree blocked every correct commit there,
    and it passed a staged CRLF blob whose checkout had been put back to LF."""
    rc, blobs = _shipped_blobs(root, STAGE_INDEX if stage is None else stage)
    crlf = _blobs_with_crlf(root, blobs) if rc == 0 else None
    if not crlf:
        return []  # clean, or cannot enumerate or read -> do not block
    return ["Files contain CRLF (must be LF):"] + [f"  {rel}" for rel in crlf]


# pytest handles a per-directory conftest.py specially, so every test dir legitimately has one.
_BENIGN_DUPLICATE_BASENAMES = frozenset({"conftest.py"})
# Same exemption the pytest run makes: these trees are documentation, not convention.
_VENDORED_DIRNAMES = frozenset({"demos", "examples"})


def _table_checker(root: Path) -> ModuleType | None:
    """The skill's own ragged-row detector, imported rather than re-implemented.

    A second copy of the fence-walking would drift from the one that ships, and then the gate would
    be enforcing a rule the tool does not apply.
    """
    tool = root / _SKILLS_DIR / "docs-md-table-formatting" / "reformat_tables.py"
    if not tool.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_gate_reformat_tables", tool)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_ragged_tables(root: Path) -> list[str]:
    """No shipped markdown may hold a table row whose cell count differs from its header.

    Maintainer-only, and enforced HERE rather than by changing the tool's default: making
    `reformat_tables.py` exit non-zero by default would turn every install's CI red on a document
    the tool was only ever asked to align. This repo opts in for itself, which is where the
    findings were - three on the first sweep, one of them a routing row that named no file.

    A row with MORE cells than its header loses the surplus when GFM renders it; a row with FEWER
    renders an empty cell. Both are reported, because both mean the table does not say what it
    reads as saying.
    """
    module = _table_checker(root)
    if module is None:
        return []  # tool missing -> cannot enumerate, do not block
    rc, paths = _git_paths(root, "ls-files", "*.md")
    if rc != 0:
        return []
    findings: list[str] = []
    for rel in paths:
        warnings: list[str] = []
        absolute = root / rel
        try:
            module.reformat_file(absolute, check_only=True, warnings=warnings)
        except (OSError, UnicodeDecodeError):
            continue
        # The tool echoes back the path it was handed, so report it the way git names it:
        # repo-relative, forward slashes. An absolute path drags the runner's home into the
        # message, and its separator is native - which is what made the Windows cell red while
        # the check itself was working.
        prefix = str(absolute)
        findings.extend(
            f"  {rel}{line[len(prefix):]}" if line.startswith(prefix) else f"  {line}"
            for line in warnings
        )
    return ["Ragged markdown table rows (cell count differs from the header):"] + findings \
        if findings else []


def check_duplicate_basenames(root: Path) -> list[str]:
    """Two shipped .py files must not share a basename.

    Python resolves an import to the FIRST match on sys.path, so with two same-named modules the
    one collected first wins for an entire run and the other directory's tests silently exercise a
    file nobody changed. Nothing announces it: both suites stay green, the shadowed file's real
    coverage is zero, and a fix in it reads as absent in the full run while passing in isolation.

    The pytest invocation here passes --import-mode=importlib, which lets such a pair be IMPORTED
    side by side - that keeps the run working but hides the collision rather than surfacing it,
    and it does nothing for any other tool or for a consumer importing these modules. Two real
    duplications shipped in this plugin before this check existed.
    """
    rc, paths = _git_paths(root, "ls-files", "*.py")
    if rc != 0:
        return []                                     # cannot enumerate -> do not block
    by_name: dict[str, list[str]] = {}
    for rel in paths:
        parts = Path(rel).parts
        if _VENDORED_DIRNAMES.intersection(parts):
            continue
        name = Path(rel).name
        if name in _BENIGN_DUPLICATE_BASENAMES:
            continue
        by_name.setdefault(name, []).append(rel)
    duplicates = {n: paths for n, paths in by_name.items() if len(paths) > 1}
    if not duplicates:
        return []
    lines = ["Two or more .py files share a basename - a whole-repo pytest run imports only the "
             "first, so the other directory's tests exercise the wrong file while both suites "
             "stay green. Ship the module once and import it, or rename:"]
    for name in sorted(duplicates):
        lines.append("  %s:" % name)
        for path in sorted(duplicates[name]):
            lines.append("    %s" % path)
    return lines


CHANGELOG_NAME = "CHANGELOG.md"


_PLUGIN_DIR = "plugins/bitranox"
_PLUGIN_JSON = _PLUGIN_DIR + "/.claude-plugin/plugin.json"


def _version_in(data: str | bytes) -> Any:
    """The `version` a plugin.json's bytes name, or None when they do not parse as one."""
    try:
        return json.loads(data).get("version")
    except Exception:  # noqa: BLE001
        return None


def _git_version(root: StrPath, commit: str) -> Any:
    """The plugin.json version at ``commit``, or None."""
    rc, blob, _ = _git(root, "show", f"{commit}:{_PLUGIN_JSON}")
    return None if rc else _version_in(blob)


def _shipped_plugin_change(root: Path, stage: Stage, base: str) -> tuple[list[str], Any] | None:
    """(plugins/ paths ``stage`` ships changed since ``base``, the plugin.json version it ships),
    or None when git cannot say. Only what the commit or push carries counts: an unstaged edit
    or an untracked file is no part of it (a `CommitSelection` is staged by git first)."""
    def diff_and_version(env: Env = None) -> tuple[list[str], Any] | None:
        if _is_commit(stage):
            rc, changed = _git_paths(root, "diff", "--cached", "--name-only", "--no-renames", base,
                                     "--", _PLUGIN_DIR, env=env)
        else:
            rc, changed = _git_paths(root, "diff", "--name-only", "--no-renames", base, "HEAD",
                                     "--", _PLUGIN_DIR)
        rc_v, blobs = _shipped_blobs(root, stage, keep=lambda rel: rel == _PLUGIN_JSON)
        contents = _read_blobs(root, blobs) if rc_v == 0 else None
        if rc or not contents:
            return None
        return changed, _version_in(contents[0])

    if isinstance(stage, CommitSelection):
        with _selection_index(root, stage) as env:
            if env is not None:
                return diff_and_version(env)
        stage = STAGE_INDEX
    return diff_and_version()


def _unstaged_bump_hint(root: StrPath, stage: Stage, staged_v: object) -> list[str]:
    """A line naming a bump that sits in the working tree but not in the index, else nothing.

    Only a plain index commit can leave it behind: a pathspec commit (`CommitSelection`) stages
    its paths itself, and a push reads HEAD, where an unstaged edit is no part of anything.
    """
    if stage != STAGE_INDEX:
        return []
    try:
        disk_v = _version_in((Path(root) / _PLUGIN_JSON).read_bytes())
    except OSError:
        return []
    if disk_v is None or disk_v == staged_v:
        return []
    return [f"The working tree's plugin.json already says {disk_v}: git add it (and "
            "pyproject.toml) so the commit carries the bump."]


def check_version_bumped(root: Path, stage: Stage | None = None) -> list[str]:
    """Does this change ship a plugin version an installed clone will see move?

    The marketplace updates by `git pull` and an install moves only when plugin.json's version
    does, so the question is asked of what ``stage`` ships (default the index; HEAD on a push):

    * TRIGGER - did it change anything under plugins/bitranox since the FORK POINT with
      origin/master? Not since origin's tip: in a checkout behind origin the tip's own later
      plugins/ changes are no part of this change, and diffing against the tip refused a commit
      for a bump it did not need ([99]).
    * BUMPED - is its version different from the fork point's? Compared with the tip only, an
      unbumped change in a behind checkout passed as soon as origin had moved the number.
    * NOT REUSED - is its version different from origin's tip? A number origin already published
      is one installs already have, so the change would never reach them.

    In a checkout that is not behind, fork point and tip are one commit and the last two collapse
    into one comparison. Earlier unpushed commits count (the diff and the version are taken across
    the whole unpushed range), so a commit stacked on an earlier bump rides it. Any reading git
    cannot answer skips rather than blocks.
    """
    stage = STAGE_INDEX if stage is None else stage
    base = _merge_base(root)
    if base is None:
        return []  # no origin/master to fork from -> skip, do not block
    shipped = _shipped_plugin_change(root, stage, base)
    if shipped is None:
        return []
    changed, new_v = shipped
    if not changed or new_v is None:
        return []
    base_v, tip_v = _git_version(root, base), _git_version(root, "origin/master")
    if new_v == base_v:
        which = "the staged plugin.json" if stage == STAGE_INDEX else "plugin.json"
        fails = [
            f"plugins/ changed but {which} version is still {new_v} (== the fork point with "
            "origin/master).",
            "Bump the version (the marketplace is append-only; updates ship via a version bump).",
        ]
        return fails + _unstaged_bump_hint(root, stage, new_v)
    if new_v == tip_v:
        return [
            f"plugin.json version {new_v} is the one origin/master already published - installs "
            "that have it will not see this change.",
            "Merge origin/master and bump from its version "
            "(uv run plugins/bitranox/hooks/bump_version.py --part patch ...).",
        ]
    return []


def changelog_documents(root: Path, version: str) -> bool | None:
    """Whether CHANGELOG.md carries a heading for `version`; None when there is no changelog.

    Two heading shapes ship in this file - the current `## [5.290.0]` and the older
    `## [5.207.0] - 2026-08-16` - so match the version INSIDE the brackets and allow a dated
    suffix. Looking for one literal string would pass every recent version and fail every
    historical one, which is the kind of check that reads as working because the cases you
    happen to test are all one shape.
    """
    try:
        text = (root / CHANGELOG_NAME).read_text(encoding="utf-8")
    except OSError:
        return None
    return bool(re.search(r"^## \[" + re.escape(version) + r"\]\s*(?:-.*)?$", text, re.M))


class VersionUnreadable(Exception):
    """pyproject.toml is present but its version could not be read, carrying the reason why.

    A reason rather than a bare None because the causes send a reader to different places: a
    missing key is an edit to make, and an unreadable file or invalid TOML is a file to repair.
    Reporting "no version could be read" for all of them sent someone looking for a missing key
    that was sitting right there.
    """


def pyproject_version(root: Path) -> Any:
    """The version declared in pyproject.toml.

    Returns None ONLY when there is no pyproject.toml at all, which means this checkout is not a
    Python distribution. Every other way of not getting a version raises VersionUnreadable,
    because "there is nothing to check" and "I could not check" are different answers and
    collapsing them into one None is what let this check pass on unreadable input.
    """
    pp = root / "pyproject.toml"
    if not pp.is_file():
        return None
    try:
        text = pp.read_text(encoding="utf-8")
    except OSError as exc:
        raise VersionUnreadable("pyproject.toml could not be read: %s" % exc)
    try:
        data = tomllib.loads(text)
    except Exception as exc:  # noqa: BLE001
        raise VersionUnreadable("pyproject.toml is not valid TOML: %s" % exc)
    version = data.get("project", {}).get("version")
    if version is None:
        raise VersionUnreadable("its [project] table declares no version key")
    return version


def check_version_sync(root: Path) -> list[str]:
    """pyproject.toml and plugin.json must name the SAME version.

    They are two copies because the build backend cannot read the plugin manifest, and the
    manifest is what the CLI reports at runtime. Left ungated they drift silently and the
    failure is invisible until a user runs it: measured the day this was written, a wheel
    built at 5.293.0 shipped a CLI whose --version answered 5.292.0, and every test passed,
    because nothing compared the two.

    Stated as an INVARIANT, for the reason check_changelog_current_version above is: every way
    of failing to learn a version is reported, because returning no failures is what this check
    says when the two versions AGREE, and a reader cannot tell that apart from never having
    read either file. The one legitimate skip is a checkout with no pyproject.toml, which is
    not a distribution and has no second version to disagree with.
    """
    if not (root / "pyproject.toml").is_file():
        return []  # not a Python distribution; there is no second version to disagree with
    try:
        declared = pyproject_version(root)
    except VersionUnreadable as exc:
        return [
            "pyproject.toml is present but its version could not be read: %s." % exc,
            "The wheel takes its version from that key, so passing here would report that",
            "the two versions agree having learned neither of them.",
        ]
    pj = root / "plugins" / "bitranox" / ".claude-plugin" / "plugin.json"
    try:
        manifest = json.loads(pj.read_text(encoding="utf-8")).get("version")
    except Exception:  # noqa: BLE001
        manifest = None
    if manifest is None:
        return [
            "plugin.json could not be read, or names no version: %s" % pj,
            "It is what the installed CLI reports at runtime, so an unreadable manifest is",
            "exactly the state that ships a tool misreporting its own version.",
        ]
    if declared == manifest:
        return []
    return [
        f"version drift: pyproject.toml says {declared}, plugin.json says {manifest}.",
        "They ship as one artifact - the wheel takes pyproject, the CLI reports the",
        "manifest - so a mismatch means the installed tool misreports its own version.",
    ]


def check_changelog_current_version(root: Path) -> list[str]:
    """The version plugin.json NAMES must have a CHANGELOG entry - whatever put it there.

    Deliberately not a diff: it asks nothing about what changed, so it cannot go quiet for want
    of something to compare against. The first form of this check did compare the working tree
    to origin/master, and measured 2026-08-31 with a control arm, that form is INERT in CI on a
    push to master - by the time CI runs, the commit that made the bump IS origin/master, the
    pair reads ('1.1.0', '1.1.0'), and a check that cannot see the bump reads exactly like one
    that looked and found nothing wrong.

    Stating the invariant instead makes it true everywhere the gate runs: the local pre-commit
    and pre-push hooks, CI on a push, and CI on a pull request, with no fetch-depth requirement.
    It also subsumes the diff form - a bump to an undocumented version fails this too - which is
    why there is one check here and not two reporting the same defect twice.
    """
    pj = root / "plugins" / "bitranox" / ".claude-plugin" / "plugin.json"
    try:
        version = json.loads(pj.read_text(encoding="utf-8")).get("version")
    except Exception:  # noqa: BLE001
        return []  # a manifest that will not parse is check_json_valid's verdict, not ours
    if not version:
        return []
    documented = changelog_documents(root, version)
    if documented is None:
        return [f"plugin.json names {version} but there is no {CHANGELOG_NAME} to record it."]
    if documented:
        return []
    return [
        f"plugin.json names {version}, which has no `## [{version}]` heading in {CHANGELOG_NAME}.",
        "Add the entry in THIS commit. A version reaches installs the moment it is pushed, and",
        "an entry deferred to later is reconstructed from a diff by whoever notices it missing.",
    ]


def check_skills_index(root: Path) -> list[str]:
    """Every skill NAME the meta-using-bitranox-skills orientation list mentions must be a real
    skill dir (a rename/removal cannot leave a dangling entry). The reverse direction is
    deliberately NOT enforced: the roster is category names + exemplars, and the injected
    available-skills list is the source of truth for completeness."""
    skills_dir = root / "plugins" / "bitranox" / "skills"
    index = skills_dir / "meta-using-bitranox-skills" / "SKILL.md"
    if not skills_dir.is_dir() or not index.is_file():
        return []
    try:
        text = index.read_text(encoding="utf-8")
    except OSError:
        return []
    # Collect backtick-quoted skill names from the bullet lines of the domains section.
    listed: set[str] = set()
    in_section = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_section = line.startswith("## Skills Span Every Domain")
            continue
        if in_section and line.lstrip().startswith("- "):
            listed.update(_BACKTICKED_NAME_RX.findall(line))
    dirs = {d.name for d in skills_dir.iterdir() if d.is_dir() and (d / "SKILL.md").is_file()}
    dirs.discard("meta-using-bitranox-skills")
    stale = sorted(listed - dirs)
    if stale:
        return ["meta-using-bitranox-skills lists non-existent skills (renamed/removed?): "
                + ", ".join(stale)]
    return []


#: a backtick-quoted skill name on a roster bullet line
_BACKTICKED_NAME_RX = lazy_re(r"`([a-z][a-z0-9-]+)`")
_CREDIT_RX = lazy_re(r"(?m)^>\s*Adapted from .+\(.+\)\.")
_NOTICE_HEADING_RX = lazy_re(r"(?m)^###\s+([a-z][a-z0-9-]+)\s*$")


def check_attribution(root: Path) -> list[str]:
    """Keep license-attribution credit lines and THIRD_PARTY_NOTICES.md entries in sync.

    A skill adapted from a third-party source carries a `> Adapted from <src> (<LICENSE>).`
    credit line at the top of its SKILL.md; the permissive licenses we accept require the
    notice to ship, so each such skill must also have a `### <name>` entry in
    plugins/bitranox/THIRD_PARTY_NOTICES.md - and no notice may dangle without a credit line.
    Deterministic guard for the attribution rule (CONTRIBUTING.md), so it cannot silently rot.
    """
    skills_dir = root / "plugins" / "bitranox" / "skills"
    notices = root / "plugins" / "bitranox" / "THIRD_PARTY_NOTICES.md"
    if not skills_dir.is_dir():
        return []
    credited: set[str] = set()
    for sk in sorted(skills_dir.iterdir()):
        md = sk / "SKILL.md"
        if sk.is_dir() and md.is_file():
            try:
                if _CREDIT_RX.search(md.read_text(encoding="utf-8")):
                    credited.add(sk.name)
            except OSError:
                continue
    noticed: set[str] = set()
    if notices.is_file():
        try:
            noticed = set(_NOTICE_HEADING_RX.findall(notices.read_text(encoding="utf-8")))
        except OSError:
            noticed = set()
    if not credited and not noticed:
        return []
    msgs: list[str] = []
    missing = sorted(credited - noticed)
    orphan = sorted(noticed - credited)
    if missing:
        msgs.append("Skills credit an upstream but have no THIRD_PARTY_NOTICES.md entry: "
                    + ", ".join(missing))
    if orphan:
        msgs.append("THIRD_PARTY_NOTICES.md entries with no matching '> Adapted from' credit line: "
                    + ", ".join(orphan))
    return msgs


def _load_taxonomy(root: Path) -> dict[str, Any] | None:
    tax = root / "plugins" / "bitranox" / "skill-taxonomy.json"
    try:
        data = json.loads(tax.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - missing/invalid registry: caller fail-opens
        return None
    # Valid JSON of the wrong shape (a list) is as invalid as a parse error; read as a dict it
    # crashed the whole gate on `.get`.
    return data if _is_json_object(data) else None


def check_skill_naming(root: Path) -> list[str]:
    """Every skill dir must use an approved category prefix from skill-taxonomy.json.

    Names are <category>-[<sub>-]<name>; the top-level <category> must be a key in the registry's
    'categories' (sub-prefixes stay free-form). Existing flat names in 'legacy' are grandfathered
    until a future retrofit. Fail-open if the registry is absent/invalid so a missing file never
    blocks commits. This is what forces the scheme on every NEW skill and makes opening a category a
    deliberate registry edit.
    """
    skills_dir = root / "plugins" / "bitranox" / "skills"
    tax = _load_taxonomy(root)
    if not skills_dir.is_dir() or not tax:
        return []
    categories: JsonObject = tax.get("categories") or {}
    cats: set[str] = set(categories.keys())
    legacy: set[str] = set(tax.get("legacy") or [])
    if not cats:
        return []
    bad: list[str] = []
    for d in sorted(skills_dir.iterdir()):
        if not (d.is_dir() and (d / "SKILL.md").is_file()):
            continue
        if d.name in legacy or d.name.split("-", 1)[0] in cats:
            continue
        bad.append(d.name)
    if bad:
        return [
            "Skills must use an approved category prefix (<category>-...) per skill-taxonomy.json, "
            "or be grandfathered in its 'legacy' list - these do not: " + ", ".join(bad),
            "  approved categories: " + ", ".join(sorted(cats)),
            "  to open a new category, add it to skill-taxonomy.json (see CONTRIBUTING.md).",
        ]
    return []


_SENSITIVE_NAME_RX = lazy_re(
    r"(^|/)(\.env(\.[^/]*)?|id_rsa|id_dsa|id_ecdsa|id_ed25519|.*\.pem|.*\.p12|.*\.pfx|"
    r"\.netrc|\.htpasswd|.*\.kdbx)$|credentials?\.(json|ya?ml|toml|txt)$",
    re.IGNORECASE,
)


def _denylist_terms(root: Path) -> list[str]:
    """Maintainer's private-infra terms, loaded from a LOCAL (gitignored / out-of-repo) file so
    the terms themselves are never published in this shipped hook. Absent on contributor/CI
    machines -> that part of the scan is simply skipped (the maintainer's pre-commit catches it)."""
    candidates = [root / ".security-denylist.local",
                  Path.home() / ".config" / "bitranox" / "security-denylist.txt"]
    for cand in candidates:
        try:
            if cand.is_file():
                return [ln.strip() for ln in cand.read_text(encoding="utf-8").splitlines()
                        if ln.strip() and not ln.lstrip().startswith("#")]
        except OSError:
            pass
    return []


#: the largest tracked file the secret scan reads; a bigger one is skipped unscanned
_SECRET_SCAN_CAP = 2_000_000


def _read_capped(path: StrPath, cap: int) -> bytes | None:
    """The bytes of `path`, or None when it cannot be read or holds more than `cap` bytes.

    The size is decided before the content is loaded: a skipped file must not cost its whole
    size in memory first, and reading cap + 1 bytes still catches a file that grew after the
    stat."""
    try:
        with open(path, "rb") as fh:
            if os.fstat(fh.fileno()).st_size > cap:
                return None
            raw = fh.read(cap + 1)
    except OSError:
        return None
    return None if len(raw) > cap else raw


_HUNK_START_RX = lazy_re(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class _DiffSection:
    """One file's part of a `git diff -U0`: its added lines, and whether git printed it as
    binary (no hunks, a `Binary files ... differ` line)."""

    added: tuple[tuple[int, str], ...]
    binary: bool


def _parse_sections(diff: str) -> list[_DiffSection]:
    """Split a `git diff -U0` into its file sections, in order. PURE.

    The path is NOT read from the `+++` header: an added line that itself begins `++ ` shows as
    `+++ ...`, and git quotes a path holding a quote or a control character, so a header-keyed
    parser moves lines to another file or drops them. A header line counts only between a `diff `
    line and the first `@@` of its section; inside a hunk a line starting `diff ` or `@@` cannot
    be content (content starts with `+`, `-`, a space or a backslash), so those two are the only
    way out of one. The caller pairs sections with paths from `--name-only -z`, which lists them
    in the same order."""
    sections: list[_DiffSection] = []
    added: list[tuple[int, str]] = []
    binary, in_header, lineno, started = False, True, 0, False
    for line in diff.split("\n"):
        if line.startswith("diff "):
            if started:
                sections.append(_DiffSection(tuple(added), binary))
            added, binary, in_header, lineno, started = [], False, True, 0, True
            continue
        hunk = _HUNK_START_RX.match(line)
        if hunk:
            in_header, lineno = False, int(hunk.group(1))
        elif in_header:
            binary = binary or line.startswith("Binary files ")
        elif line.startswith("+"):
            added.append((lineno, line[1:]))
            lineno += 1
    if started:
        sections.append(_DiffSection(tuple(added), binary))
    return sections


def _text_blob_lines(root: Path, spec: str, env: Env) -> list[tuple[int, str]]:
    """Every line of the blob ``spec`` (`:path` or `HEAD:path`), or [] when it is missing, binary
    (a NUL in its first 4096 bytes, as the whole-tree scan judges) or over the scan cap."""
    try:
        out = subprocess.run(["git", "cat-file", "blob", spec], cwd=str(root), capture_output=True,
                             env=env, check=False)
    except OSError:
        return []
    raw = out.stdout
    if out.returncode or len(raw) > _SECRET_SCAN_CAP or b"\x00" in raw[:4096]:
        return []
    return list(enumerate(raw.decode("utf-8", "replace").split("\n"), start=1))


def _added_since(root: Path, stage: Stage, base: str) -> list[tuple[str, int, str]] | None:
    """The lines ``stage`` adds since ``base`` (the index on a commit, HEAD on a push), or None
    when git cannot say. An unstaged edit is no part of a commit, so it is not read.

    `--no-textconv` and `--no-ext-diff` keep a repo's diff drivers from rewriting what is shown.
    A file a `binary` or `-diff` attribute prints as binary is read whole from the stage when its
    content is text, so an attribute cannot hide a line. None (which makes the caller scan the
    whole tree) when the sections and the path list disagree."""
    opts = ("--no-color", "--no-renames", "--no-ext-diff", "--no-textconv")
    which = ("--cached", base) if _is_commit(stage) else (base, "HEAD")
    # `:0:` names stage 0 explicitly: a bare `:` before a path like `1:x` reads it as stage 1.
    prefix = ":0:" if _is_commit(stage) else "HEAD:"

    def run(env: Env = None) -> list[tuple[str, int, str]] | None:
        rc, out, _ = _git(root, "diff", *opts, "-U0", *which, env=env)
        rc_n, paths = _git_paths(root, "diff", *opts, "--name-only", *which, env=env)
        if rc or rc_n:
            return None
        sections = _parse_sections(out)
        if len(sections) != len(paths):
            return None
        added: list[tuple[str, int, str]] = []
        for rel, section in zip(paths, sections, strict=True):
            lines = section.added
            if section.binary and not lines:
                lines = tuple(_text_blob_lines(root, prefix + rel, env))
            added += [(rel, n, text) for n, text in lines]
        return added

    if isinstance(stage, CommitSelection):
        with _selection_index(root, stage) as env:
            if env is not None:
                return run(env)
        stage = STAGE_INDEX
    return run()


def _denylist_findings(root: Path, deny: list[tuple[str, str]], stage: Stage) -> list[str] | None:
    """Denylisted terms in what this change ADDS, or None when there is no origin to diff from.

    Only added lines and, on a push, the messages of the pushed commits: a name already on origin
    is published for good, and judging the whole tree would block every commit over a line no
    change can take back (append-only skill ledgers hold some). A line that is rewritten still
    counts, so a published name goes when its line is next touched."""
    base = _merge_base(root)
    if base is None:
        return None
    added = _added_since(root, stage, base)
    if added is None:
        return None
    findings = [f"  {rel}:{n}: denylisted infra term '{orig}'"
                for rel, n, text in added for orig, term in deny if term in text.lower()]
    if not _is_commit(stage):
        rc, out, _ = _git(root, "log", "--format=%h%x00%B%x01", f"{base}..HEAD")
        for record in out.split("\x01") if rc == 0 else []:
            sha, _, message = record.strip("\n").partition("\x00")
            findings += [f"  commit message {sha}: denylisted infra term '{orig}'"
                         for orig, term in deny if term in message.lower()]
    return findings


def check_secrets(root: Path, stage: Stage | None = None) -> list[str]:
    """Block credentials, private keys, sensitive files, and (locally) denylisted infra terms.
    Runs on every commit and PR, so the credential class of leak can never land. The judgment
    class (generic vs real IPs/domains) is left to the documented human/agent security review.

    Credentials are looked for in the whole tracked tree; denylisted terms only in what ``stage``
    adds since the fork point with origin/master (the whole tree when there is no origin)."""
    rc, paths = _git_paths(root, "ls-files")
    if rc != 0:
        return []
    deny = [(t, t.lower()) for t in _denylist_terms(root)]
    added_findings = _denylist_findings(root, deny, STAGE_INDEX if stage is None else stage) if deny else []
    if added_findings is not None:
        whole_tree_deny: list[tuple[str, str]] = []
    else:
        whole_tree_deny, added_findings = deny, []
    findings: list[str] = list(added_findings)
    for rel in paths:
        if _SENSITIVE_NAME_RX.search(rel):
            findings.append(f"  {rel}: sensitive filename")
        raw = _read_capped(root / rel, _SECRET_SCAN_CAP)
        if raw is None or b"\x00" in raw[:4096]:
            continue  # unreadable, oversized or binary
        text = raw.decode("utf-8", "replace")
        # The credential formats and the real-key-block rule live in secret_patterns, shared
        # with recall and the classifier's egress redaction.
        for label in secret_patterns.find_secret_labels(text):
            findings.append(f"  {rel}: possible {label}")
        if next(secret_patterns.real_private_key_blocks(text), None):
            findings.append(f"  {rel}: embedded private key")
        low = text.lower()
        for orig, term in whole_tree_deny:
            if term in low:
                findings.append(f"  {rel}: denylisted infra term '{orig}'")
    if findings:
        return ["Potential secrets / private data (security gate) - remove or genericize:"] + sorted(set(findings))
    return []


# A test that exercises an optional backend fails on its ASSERTION when the backend is absent,
# not on the import - so a missing dependency reads as a code defect. Measured: no lxml in the
# interpreter running the gate turned a green tree into a convincing red one, and the reported
# failure named an XML entity assertion, pointing at code nobody had touched in months.
_PIP_TO_IMPORT = {"pyyaml": "yaml", "markdown-it-py": "markdown_it"}


def ci_test_dependencies(root: Path) -> list[str]:
    """The packages CI installs before pytest, read from the workflow so the two cannot drift."""
    try:
        text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    except OSError:
        return []  # no workflow, so no claim about CI parity to make
    names: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("pip install "):
            continue  # skips "python -m pip install --upgrade pip", which installs no test dep
        names += [tok for tok in stripped[len("pip install "):].split() if not tok.startswith("-")]
    return names


def module_installed(module: str) -> bool:
    """True if `module` can be found by the interpreter that will run pytest."""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False  # a missing PARENT raises here rather than returning None (ruamel.yaml)


#: The exit code of a CLI mode that could not run (see the module docstring). Named, not written
#: as a bare 2, because hook mode's 2 means something else - a refused call - and goes through
#: `shell_text.refuse`, which also tells the model that nothing in the refused call ran.
COULD_NOT_RUN = 2

#: Seconds after its start at which a hook-mode gate stops the suite and refuses the command. Below
#: hook_server.CHILD_TIMEOUT_SECONDS, so this refusal, which can name the suite, comes first.
HOOK_DEADLINE_SECONDS = 540.0

#: Pytest processes a hook-mode gate runs at once, and the fewest test files worth one more.
HOOK_SHARDS = 3
_SHARD_FILES = 8


class _CouldNotRun(str):
    """A failure line that means the check could not run, not that it found something.

    Every check returns plain message lines, and the CLI modes have to tell the two kinds apart:
    a gate that could not run exits 2, one that found a violation exits 1. Tagging the line keeps
    the one list every check already returns, so the hook-mode printer needs no change."""


def could_not_run(lines: Sequence[str]) -> list[str]:
    """Mark `lines` as a could-not-run failure (the first line carries the tag)."""
    if not lines:
        return []
    return [_CouldNotRun(lines[0]), *lines[1:]]


def is_could_not_run(lines: Iterable[str]) -> bool:
    """True when any line in `lines` was marked by `could_not_run`."""
    return any(isinstance(line, _CouldNotRun) for line in lines)


def check_test_dependencies(root: Path, is_installed: Callable[[str], bool] | None = None) -> list[str]:
    """Name a missing test dependency, rather than letting it surface as somebody's failed assert."""
    probe = is_installed or module_installed
    declared = ci_test_dependencies(root)
    missing = [n for n in declared if not probe(_PIP_TO_IMPORT.get(n.lower(), n))]
    if not missing:
        return []
    return could_not_run([
        "Test dependencies missing from %s - this gate cannot match CI without them:" % sys.executable,
        "  missing: " + " ".join(missing),
        "  install: pip install " + " ".join(missing),
        "  or run the gate with the full CI set:",
        "    uv run " + " ".join("--with " + n for n in declared)
        + " python plugins/bitranox/hooks/repo-gate.py --ci",
    ])


#: How long uv may take to provide the CI test set. A warm cache answers in about a second; a cold
#: one downloads a handful of wheels. Past this the gate refuses with the remedy rather than hold
#: the turn on a network that is not answering.
UV_RESOLVE_TIMEOUT = 120

# Runs INSIDE the interpreter that will run the suite, so the answer is that interpreter's own, not
# uv's exit code: prints OK when every module is importable, else MISSING and the names.
_PROBE_SCRIPT = (
    "import importlib.util, sys\n"
    "def ok(m):\n"
    "    try:\n"
    "        return importlib.util.find_spec(m) is not None\n"
    "    except (ImportError, ValueError):\n"
    "        return False\n"
    "miss = [m for m in sys.argv[1:] if not ok(m)]\n"
    "print('MISSING ' + ' '.join(miss) if miss else 'OK')\n"
)


class SuiteLauncher:
    """How the gate starts the interpreter that runs the suite: an argv prefix and its environment.

    ``env`` None inherits the gate's own. A uv launcher is a whole `uv run ... python` prefix, never
    the path of the interpreter uv built: uv deletes that ephemeral environment when it exits
    (measured on uv 0.13.0: the printed `builds-v0/.tmp*/bin/python` was gone a moment later)."""

    __slots__ = ("argv", "env")

    def __init__(self, argv: Iterable[str], env: Env = None) -> None:
        self.argv: list[str] = list(argv)
        self.env: Env = env

    def __repr__(self) -> str:
        return "SuiteLauncher(%r)" % (self.argv,)


def pytest_interpreter(root: Path, is_installed: Callable[[str], bool] | None = None,
                       which: Callable[[str], str | None] = _which,
                       run: Runner = _run) -> tuple[SuiteLauncher, list[str]]:
    """(`SuiteLauncher` for the suite, could-not-run lines) for the marketplace at ``root``.

    The python3 this gate starts on is the SESSION's choice: launched from inside another project's
    venv, it is that venv, which has none of this repo's test set. Measured 2026-10-24 and twice on
    2026-10-26: a sound bitranox-skills commit was refused "Test dependencies missing from
    <ipscout's venv>" right after the full uv-run gate had passed. So the set decides, not the
    session: the gate's own interpreter when it has the set, else `uv run --no-project --with <the
    CI set>` (the pre-push hook's route), else a refusal naming the missing packages and why uv
    could not help. ``which`` and ``run`` are the uv edge.
    """
    missing = check_test_dependencies(root, is_installed) if is_installed else check_test_dependencies(root)
    declared = ci_test_dependencies(root)
    own = SuiteLauncher([sys.executable])
    if not missing or not declared:
        return own, missing  # nothing declared means nothing uv could add
    uv = which("uv")
    if not uv:
        return own, missing + ["  uv: not found on PATH, so the gate could not provide the set itself"]
    launcher = _uv_launcher(uv, declared)
    why = _launcher_lacks(launcher, root, [_PIP_TO_IMPORT.get(n.lower(), n) for n in declared], run)
    if why:
        return own, missing + ["  uv could not provide the set: " + why]
    return launcher, []


def _uv_launcher(uv: str, declared: Sequence[str]) -> SuiteLauncher:
    """`uv run` with the CI set, as a `SuiteLauncher` whose environment has no VIRTUAL_ENV.

    --no-project: the marketplace's pyproject is not the test set, and syncing it would rewrite its
    .venv. VIRTUAL_ENV goes because uv takes an active venv as the base of the environment it
    builds, which would hand the suite the very project venv this route exists to avoid. The minor
    version is the gate's own, which run-python.sh has already held to the plugin's floor."""
    withs = [arg for name in declared for arg in ("--with", name)]
    argv = [uv, "run", "--no-project", "--quiet", "--python", "%d.%d" % sys.version_info[:2], *withs, "python"]
    return SuiteLauncher(argv, {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"})


def _launcher_lacks(launcher: SuiteLauncher, root: Path, modules: Sequence[str], run: Runner) -> str:
    """Why ``launcher`` cannot run the suite (a could-not line), or "" when it has every module."""
    try:
        out = run([*launcher.argv, "-c", _PROBE_SCRIPT, *modules], cwd=str(root), env=launcher.env,
                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                  timeout=UV_RESOLVE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "no answer within %d s" % UV_RESOLVE_TIMEOUT
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    if out.returncode != 0:
        tail = (out.stderr or "").strip().splitlines()
        return "exit %d%s" % (out.returncode, ": " + tail[-1].strip() if tail else "")
    lines = (out.stdout or "").strip().splitlines()
    answer = lines[-1].strip() if lines else ""
    if answer == "OK":
        return ""
    if answer.startswith("MISSING"):
        return "its interpreter still lacks " + answer[len("MISSING"):].strip()
    return "the probe gave no answer"


# A run that collects nothing exits 5 and used to be treated as success, so a broken glob, a
# renamed directory or a conftest import error reported "all checks passed" having run no tests
# at all. The count floor catches the partial version of the same failure, which never reaches
# zero and so is invisible to the exit code alone.
# How far the collected count may fall below the recorded baseline before the gate objects.
# Marking a few tests POSIX-only is normal and must not block; losing a whole skill's tests is
# not. Measured on COLLECTED tests, never on "passed": Windows and macOS legitimately skip the
# POSIX-only ones, so a floor on passed would move with the platform instead of with coverage.
PYTEST_SLACK = 0.02
BASELINE_FILE = "pytest_baseline.json"

#: pytest's closing count line ("2 failed, 1 passed in 0.1s", "1 error in 0.1s"). Matched on text
#: with ANSI escapes removed (`_without_ansi`): pytest colours a pipe too under FORCE_COLOR, which
#: the Claude Code harness exports, and the commit hook runs there.
_PYTEST_SUMMARY_RX = lazy_re(
    r"^\d+ (?:failed|passed|skipped|deselected|xfailed|xpassed|warnings?|errors?)\b.*", re.MULTILINE)
_ANSI_RX = lazy_re(r"\x1b\[[0-9;?]*[A-Za-z]")


def _without_ansi(text: str) -> str:
    """``text`` with its ANSI escape sequences removed."""
    return _ANSI_RX.sub("", text)


def expected_collected(root: StrPath) -> int:
    """The recorded size of the suite, or 0 when there is no baseline to compare against."""
    try:
        raw = (Path(root) / "plugins" / "bitranox" / "hooks" / BASELINE_FILE).read_text(encoding="utf-8")
        return int(json.loads(raw)["collected"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def pytest_argv(root: StrPath, paths: Iterable[StrPath], launcher: SuiteLauncher | None = None) -> list[str]:
    """The exact pytest command the gate runs, so CI can invoke it without duplicating flags.

    import-mode=importlib keys modules by full path rather than basename. check_duplicate_basenames
    is what actually FORBIDS a collision; this flag only stops a stray one from silently
    substituting a module during the run, and it also covers the benign per-directory conftest.py.
    examples/ and demos/ are documentation, not convention tests - exempt from tests-exist, so
    exempt from the run too. ``launcher`` is the `SuiteLauncher` that starts it (default: this
    interpreter).
    """
    return [
        *(launcher.argv if launcher else [sys.executable]), "-m", "pytest", "-q",
        "--import-mode=importlib", "-p", "no:cacheprovider",
        "--ignore-glob=*/examples/*", "--ignore-glob=*/demos/*",
        *[str(p) for p in paths],
    ]


def junit_total(path: StrPath) -> int | None:
    """Total tests recorded in a pytest junit report, or None if it cannot be read.

    The count comes from the report rather than from scraped stdout because --pytest-only
    streams pytest straight to the CI log (that is the point of it), so there is no captured
    text to parse.
    """
    try:
        root = ET.parse(str(path)).getroot()
    except (OSError, ET.ParseError):
        return None
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = 0
    for suite in suites:
        try:
            total += int(suite.get("tests", 0))
        except (TypeError, ValueError):
            return None
    return total


def floor_problems(report: StrPath, baseline: int) -> list[str]:
    """Fail closed: an unknown count is not evidence the suite ran."""
    if not baseline:
        return []  # no baseline recorded yet, so there is nothing to compare against
    total = junit_total(report)
    if total is None:
        return could_not_run([
            "Could not read the pytest junit report at %s - test count unverified." % report,
            "  An unknown count fails closed; it is not evidence the suite ran."])
    floor = int(baseline * (1.0 - PYTEST_SLACK))
    if total < floor:
        return ["pytest collected only %d tests; the recorded baseline is %d (floor %d)."
                % (total, baseline, floor),
                "  A partial collection never reaches zero, so the exit code cannot see it.",
                "  If the suite legitimately shrank, update 'collected' in plugins/bitranox/hooks/%s"
                " in the same change." % BASELINE_FILE]
    return []


#: How many failing tests a failed run lists one by one; the rest are counted, never dropped.
PYTEST_FAILURES_SHOWN = 60
#: The longest first error line shown per failure, in characters.
_FAILURE_LINE_MAX = 300


def _junit_node_id(case: ET.Element) -> str:
    """The pytest node id of a junit (xunit1) `testcase`, rebuilt from its file, classname and name."""
    file, classname, name = case.get("file") or "", case.get("classname") or "", case.get("name") or ""
    if not file:
        return "%s::%s" % (classname, name) if classname else name
    module = re.sub(r"\.py$", "", file.replace("\\", "/")).replace("/", ".")
    inner = classname[len(module) + 1:] if classname.startswith(module + ".") else ""
    return "::".join([file.replace("\\", "/"), *([inner.replace(".", "::")] if inner else []), name])


def _first_error_line(element: ET.Element) -> str:
    """The first `E ` line of a junit failure or error, else the first line of its message."""
    for line in (element.text or "").splitlines():
        if line.startswith("E ") and line[1:].strip():
            return line[1:].strip()[:_FAILURE_LINE_MAX]
    message = (element.get("message") or "").strip()
    return (message.splitlines()[0] if message else element.tag)[:_FAILURE_LINE_MAX]


def _junit_testcases(report: StrPath) -> Iterator[ET.Element]:
    """Yield each `testcase` element of a junit report as it is parsed, then drop it.

    A testcase is removed from its parent once yielded, so memory holds the element being read,
    not every testcase seen so far: `clear()` alone leaves each emptied element attached to its
    testsuite (about 90 bytes apiece, 17 MB at 200,000 cases). Raises OSError or ET.ParseError."""
    stack: list[ET.Element] = []
    for event, element in ET.iterparse(str(report), events=("start", "end")):
        if event == "start":
            stack.append(element)
            continue
        stack.pop()
        if element.tag == "testcase":
            yield element
            element.clear()
            if stack:
                stack[-1].remove(element)


def failure_report(report: StrPath, text: str = "") -> list[str]:
    """Lines naming every failed or errored test of a junit report, or [] when it cannot be read.

    The run's output tail used to be the whole report: measured 2026-11-17, a run with 69 failures
    in two directories showed 14 FAILED ids from one of them and no error text, so a second
    ten-minute run was needed to learn what else had failed. Every failing test is counted in a
    per-directory tally; the first `PYTEST_FAILURES_SHOWN` are listed with their first `E` line,
    labelled FAILED for a `<failure>` and ERROR for an `<error>` (setup, teardown, collection), and
    the rest counted. Streamed (`_junit_testcases`), so memory holds the listed lines and the
    tally, never the report: a growth-ratio test pins it.
    """
    shown: list[str] = []
    tally: dict[str, int] = {}
    counts = {"failure": 0, "error": 0}
    try:
        for case in _junit_testcases(report):
            bad = next((child for child in case if child.tag in ("failure", "error")), None)
            if bad is None:
                continue
            counts[bad.tag] += 1
            node = _junit_node_id(case)
            directory = node.split("::", 1)[0].rpartition("/")[0] or "."
            tally[directory] = tally.get(directory, 0) + 1
            if len(shown) < PYTEST_FAILURES_SHOWN:
                label = "FAILED" if bad.tag == "failure" else "ERROR"
                shown.append("  %s %s - %s" % (label, node, _first_error_line(bad)))
    except (OSError, ET.ParseError):
        return []
    total = counts["failure"] + counts["error"]
    if not total:
        return []
    summaries = [match.group(0) for match in _PYTEST_SUMMARY_RX.finditer(_without_ansi(text))]
    counted = ", ".join(part for part in (
        "%d failed" % counts["failure"] if counts["failure"] else "",
        "%d error%s" % (counts["error"], "" if counts["error"] == 1 else "s") if counts["error"] else "",
    ) if part)
    head = "pytest failed: %s" % (summaries[-1].strip() if summaries else counted)
    by_count = sorted(tally.items(), key=lambda item: (-item[1], item[0]))
    lines = [head, "  failures per directory: " + ", ".join("%s %d" % pair for pair in by_count)]
    lines += shown
    if total > len(shown):
        lines.append("  ... and %d more failure(s), counted in the per-directory tally above."
                     % (total - len(shown)))
    return lines


def _not_finished(root: Path, seconds: float) -> list[str]:
    return could_not_run([
        "pytest did not finish within %.0f s, so nothing was checked and the command is refused." % seconds,
        "  (Claude Code stops a hook at 600 s and would then run the command unchecked.)",
        "  Run the gate by hand, which has no time limit, in %s:" % root,
        "      bash githooks/pre-push < /dev/null",
        "  (more than ten minutes: run it in the background). A push within the hour reuses its green",
        "  verdict, if origin/master has not moved and the tree holds no uncommitted or untracked file.",
        "  A commit reads no verdict: retry it when the machine is less busy, with fewer files, or ask the",
        "  user to run it in a terminal, where this gate does not run. Send a commit and a push that are",
        "  one command as two."])


def check_pytest(root: Path, paths: Iterable[Path], baseline: int = 0,
                 launcher: SuiteLauncher | None = None, timeout: float | None = None) -> list[str]:
    """Run the suite over ``paths``; ``timeout`` seconds later end it and report it as not run."""
    target = [p for p in paths if p.exists()]
    if not target:
        return []  # hook mode pointed at a tests dir that is absent: the one legitimate empty case
    # On Windows a process that outlived the run can hold output.txt open; an error in this cleanup
    # would leave main as an exception, which passes the commit.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        report = Path(tmp) / "junit.xml"
        return _check_pytest_run(root, target, report, baseline, launcher, timeout)


def _check_pytest_run(root: Path, target: Sequence[Path], report: Path, baseline: int,
                      launcher: SuiteLauncher | None = None, timeout: float | None = None) -> list[str]:
    # Relative to the cwd below: a commit can name over 200 files, and Windows caps a command line.
    target = [p.relative_to(root) if p != root and p.is_relative_to(root) else p for p in target]
    # xunit1 adds each test's `file`, which `failure_report` needs to rebuild the node id.
    cmd = pytest_argv(root, target, launcher) + ["--junitxml=" + str(report),
                                                 "-o", "junit_family=xunit1"]
    output = report.with_name("output.txt")
    try:
        code = process_tree.run_bounded(cmd, cwd=str(root), env=launcher.env if launcher else None,
                                        output=output, timeout=timeout)
        # Decoded explicitly: the machine locale codec (cp1252 on a German Windows) corrupts any
        # non-ASCII test output.
        text = output.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return could_not_run([f"Could not run pytest: {exc}"])
    if code is None:
        return _not_finished(root, timeout or 0.0)
    if code == 5:
        return could_not_run([
            "pytest collected no tests - the suite did not run.",
            "  An empty run is a defect, not a pass: check the target paths and conftest imports."])
    if code != 0:
        tail = [f"  {ln}" for ln in text.strip().splitlines()[-15:]]
        if code == 1:
            # tests ran and some failed: a finding. Named from the junit report, every one of them.
            return failure_report(report, text) or ["pytest failed:"] + tail
        # 2 interrupted (a module that cannot be imported lands here), 3 internal error, 4 usage
        # error, negative a signal: pytest produced no test result to judge.
        return could_not_run(["pytest did not complete (exit %d):" % code] + tail)
    problems = floor_problems(report, baseline)
    if problems:
        return problems
    summary = _PYTEST_SUMMARY_RX.search(_without_ansi(text))
    if summary:  # the gate used to discard this, leaving CI with no evidence any test ran
        print("  pytest: " + summary.group(0).strip())
    return []


# ---- skill review artifact + CSO description lint (skill-usage enforcement) ---------------------

#: Where this plugin keeps its skills, relative to the repo root. Derived from once, so a
#: relocation cannot leave one check looking in the old place.
_SKILLS_DIR = "plugins/bitranox/skills"
_SKILL_MD_RX = lazy_re(r"^%s/([^/]+)/SKILL\.md$" % re.escape(_SKILLS_DIR))


def _merge_base(root: StrPath) -> str | None:
    """The commit HEAD forked from origin/master, or None when there is none to diff from.

    None covers more than a missing ref: an unborn HEAD, and a HEAD that shares no history with
    origin/master (unrelated histories, a shallow clone cut above the fork point), have no
    merge-base either. `_changed_vs_origin` then returns None and both checks reading it pass
    with nothing to judge, rather than guess a base that would list paths that are not ours.
    """
    rc, out, _ = _git(root, "merge-base", "HEAD", "origin/master")
    sha = out.strip()
    return sha if rc == 0 and sha else None


def _changed_vs_origin(root: StrPath) -> list[str] | None:
    """Worktree+index+untracked paths changed since HEAD forked from origin/master.

    The base is the merge-base, not origin's tip: diffed against the tip, a checkout that is
    behind lists every path origin gained since as its own change, and a check that reads those
    paths judges a peer's pushed work as this commit's.
    """
    base = _merge_base(root)
    if base is None:
        return None
    # `diff <base>` compares the WORKING TREE, so a staged change whose working copy was
    # reverted afterwards was missing - yet that staged text is exactly what the commit carries.
    # --no-renames: with git's default rename detection a move lists only its NEW path, so the
    # skill a ledger was moved out of would be no candidate and its removal would pass unjudged.
    _, changed = _git_paths(root, "diff", "--name-only", "--no-renames", base)
    _, staged = _git_paths(root, "diff", "--cached", "--name-only", "--no-renames", base)
    _, untracked = _git_paths(root, "ls-files", "--others", "--exclude-standard")
    return list(dict.fromkeys(changed + staged + untracked))


def _shipping_candidates(root: StrPath, stage: Stage) -> list[str] | None:
    """The paths a change at ``stage`` may ship a change to since the merge-base, or None.

    `_changed_vs_origin`, and on a push also the paths its commits change (`_pushed_changes`): a
    change committed and then reverted in both the index and the working copy is invisible to the
    merge-base diff, yet HEAD ships it. A commit needs no such half, even one whose command also
    pushes: what it carries is the index, and a path whose index text differs from the fork point
    is already in the merge-base diff, which lists both ends of a move (`--no-renames`). None
    when there is no merge-base to diff from. A superset:
    each check still reads what the stage ships before judging a path.
    """
    changed = _changed_vs_origin(root)
    if changed is None or _is_commit(stage):
        return changed
    rc, pushed = _pushed_changes(root)
    return changed if rc else list(dict.fromkeys(changed + pushed))


def _table_rows(lines: Sequence[str], tool: ModuleType) -> list[TableRow | None]:
    """Per line: (leading whitespace, blockquote prefix, row) for a markdown table row, else None.

    Decided the way the formatter decides it (`_reformat_lines`), with its own fence scanner, so a
    pipe line inside a non-markdown fence or an indented code block is literal text, not a row.
    The front matter is never a table: it is YAML the router reads, so a row-shaped line there is
    content whatever its padding.
    """
    front_end = -1
    if lines and lines[0].strip() == "---":
        front_end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), len(lines))
    rows: list[TableRow | None] = []
    in_table = False
    for index, (line, cls) in enumerate(zip(lines, tool.classify_lines(lines))):
        found: TableRow | None = None
        if index > front_end and cls.kind == tool.TEXT:
            bq_prefix, content = tool.strip_blockquote(line.strip())
            is_row = content.startswith("|") and "|" in content[1:]
            if is_row and not in_table:
                is_row = not tool.is_indented_code(lines, index, cls.floor, cls.base)
            if is_row:
                found = (line[: len(line) - len(line.lstrip(" \t"))], bq_prefix, content)
        in_table = found is not None
        rows.append(found)
    return rows


def _row_problem(number: int, old_row: TableRow | None, new_row: TableRow | None,
                 is_separator: bool, tool: ModuleType) -> str | None:
    """Why the changed line `number` is more than padding, or None when it is padding only."""
    if old_row is None or new_row is None:
        return "line %d is not a table row" % number
    if old_row[:2] != new_row[:2]:
        return "line %d: the row's indentation or blockquote prefix changed" % number
    old_cells, new_cells = tool.split_table_row(old_row[2]), tool.split_table_row(new_row[2])
    if not is_separator:
        return None if old_cells == new_cells else "line %d: a table cell changed" % number
    marks = [[tool.parse_separator_cell(c) for c in cells] for cells in (old_cells, new_cells)]
    if marks[0] == marks[1] and all(valid for _, _, valid in marks[0]):
        return None
    return "line %d: the alignment of a column changed" % number


def table_padding_problem(old: str, new: str, tool: ModuleType) -> str | None:
    """Return why `new` differs from `old` by more than table padding, or None when it does not.

    Table padding only means: the same line count, every changed line a table row on both sides
    with the same indentation and blockquote prefix, every cell equal after stripping, and every
    separator cell keeping its alignment markers. Whether `new` is canonical is the caller's
    question: it needs the file the formatter would rewrite, not two strings.
    """
    old_lines = [line.rstrip("\r") for line in old.split("\n")]
    new_lines = [line.rstrip("\r") for line in new.split("\n")]
    if len(old_lines) != len(new_lines):
        return "the line count changed (%d -> %d)" % (len(old_lines), len(new_lines))
    old_rows, new_rows = _table_rows(old_lines, tool), _table_rows(new_lines, tool)
    for index, (before, after) in enumerate(zip(old.split("\n"), new.split("\n"))):
        if before == after:
            continue
        # The second row of a table is its separator; any other row's cells are text a reader sees.
        is_separator = index > 0 and new_rows[index - 1] is not None and (
            index < 2 or new_rows[index - 2] is None)
        problem = _row_problem(index + 1, old_rows[index], new_rows[index], is_separator, tool)
        if problem:
            return problem
    return None


def _merge_base_text(root: StrPath, rel: str) -> str | None:
    """The text of `rel` at the merge-base as a checkout here would write it, or None.

    The fork point, not origin's tip: the candidate list is diffed from the merge-base, and in a
    checkout behind origin the tip can hold origin's own later edit of the same SKILL.md, which a
    re-pad of the fork point's text would then read as a changed line.
    """
    base = _merge_base(root)
    data = None if base is None else _checked_out_bytes(root, base, rel)
    return None if data is None else data.decode("utf-8", errors="replace")


def _would_reformat(tool: ModuleType, data: bytes) -> bool:
    """True when the formatter would rewrite the SKILL.md bytes ``data``.

    `reformat_file` is the only public check and it takes a path, so the bytes go through a scratch
    file: its private line-level helper skips the BOM and CR handling the path reader does, and a
    second copy of that handling would drift from the hook that rewrites the file.
    """
    with tempfile.TemporaryDirectory(prefix="repo-gate-repad-") as scratch:
        path = Path(scratch) / "SKILL.md"
        path.write_bytes(data)
        return tool.reformat_file(path, check_only=True)


def table_repad_problem(root: Path, rel: str, shipped: bytes | None,
                        read_original: Callable[[str], str | None] | None = None) -> str | None:
    """Why the changed SKILL.md `rel` is NOT a waivable table re-pad, or None when it is.

    The waiver exists because the reformat-md-tables hook rewrites every non-canonical
    table of a file it judges edited, so a skill's text can change in its padding alone. It is
    granted on a proof, never on a judgement: padding only against the merge-base text (see
    `table_padding_problem`, `_merge_base_text`), and canonical per the shipped formatter, so the
    hook will not rewrite it again. Both halves judge ``shipped``, the bytes the change carries
    (None when it carries no SKILL.md), never the file on disk, which may hold an edit nobody
    staged. ``read_original(rel)`` replaces the merge-base reader, so tests need no remote.
    """
    tool = _table_checker(root)
    if tool is None:
        return "the table formatter is not shipped here, so a re-pad cannot be proven"
    reader: Callable[[str], str | None] = read_original or (lambda path: _merge_base_text(root, path))
    old = reader(rel)
    if old is None:
        return "it has no version at its merge-base with origin/master to compare against"
    if shipped is None:
        return "this change deletes it"
    try:
        new = shipped.decode("utf-8")
    except UnicodeDecodeError:
        return "it is not valid UTF-8 as this change ships it"
    problem = table_padding_problem(old, new, tool)
    if problem:
        return problem
    try:
        if _would_reformat(tool, shipped):
            return "its tables are not in the canonical form reformat_tables writes"
    except OSError:
        return "the formatter could not check it"
    return None


#: An open GFM task-list item: a bullet or ordered marker, then `[ ]`, then a space or the line end.
_OPEN_TASK = lazy_re(r"^[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+\[ \](?:[ \t]|$)")
#: A fence opener (CommonMark: up to three spaces of indent, three or more backticks or tildes).
_FENCE = lazy_re(r"^ {0,3}(`{3,}|~{3,})(.*)$")


#: The checklist line stating what a skill change decided (D4): the ledger ids it recorded, or
#: `none - <reason>`. It may be indented and stand in a list item, ticked or not (`- Decisions:`,
#: `1. Decisions:`, `- [x] Decisions:`): a checklist is a list, and its author writes it as one.
#: Only non-capturing groups, so a match is the whole line; keep it that way.
DECISIONS_LINE_RX = lazy_re(
    r"^[ \t]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t]+(?:\[[xX]\][ \t]+)?)?"
    r"Decisions:[ \t]+(?:none[ \t]+-[ \t]+\S.*|"
    r"d-[0-9]{8}-[0-9a-f]{8}(?:,[ \t]*d-[0-9]{8}-[0-9a-f]{8})*)[ \t]*$",
    re.MULTILINE)
_DECISION_ID_RX = lazy_re(r"d-[0-9]{8}-[0-9a-f]{8}")


#: A fence opener at any indent: one nested in a list item stands at the item's own indent.
_FENCE_ANY_INDENT = lazy_re(r"^[ \t]*(`{3,}|~{3,})(.*)$")
#: A list item's marker and the whitespace after it; group 0's width is the item's content indent.
_LIST_MARKER = lazy_re(r"^[ \t]*(?:[-*+]|[0-9]{1,9}[.)])(?:[ \t]+|$)")


def _fence_step(fence: str | None, found: re.Match[str] | None) -> tuple[str | None, bool]:
    """The open fence after a line whose fence match is ``found``, and whether that line is part
    of a fence: (fence, hidden). ``fence`` is the opener's run, None outside a fence.

    A fence closes on a bare run of the same character at least as long as its opener; a
    backtick opener whose info string holds a backtick is a code span, not a fence.
    """
    if fence is not None:
        closes = found and found.group(1)[0] == fence[0] and len(found.group(1)) >= len(fence) \
            and not found.group(2).strip()
        return (None if closes else fence), True
    if found and not (found.group(1)[0] == "`" and "`" in found.group(2)):
        return found.group(1), True
    return None, False


def _unfenced_lines(text: str, fence_rx: LazyPattern[str] = _FENCE) -> Iterator[str]:
    """Yield the lines of `text` outside fenced code blocks, as a Markdown reader sees them.

    A fence never closed hides the rest of the file, as it does from a Markdown reader. By default
    an opener counts at up to three spaces of indent only, CommonMark's rule at the top level.
    """
    fence = None
    for line in text.splitlines():
        fence, hidden = _fence_step(fence, fence_rx.match(line))
        if not hidden:
            yield line


def _indent(line: str) -> int:
    """The width of ``line``'s leading whitespace, a tab counted as four columns."""
    wide = line.expandtabs(4)
    return len(wide) - len(wide.lstrip())


def _statement_lines(text: str) -> Iterator[str]:
    """Yield the lines of `text` a Markdown reader shows as prose: outside every code block.

    Stricter than `_unfenced_lines`, which `has_open_checkbox` keeps because hiding a line there
    hides an open box: here a hidden line can only fail to satisfy the Decisions rule. A fence
    opens at any indent (one nested in a list item stands past three spaces), and a line indented
    four columns past the enclosing list item's content (past column 0 outside a list) is an
    indented code block when no paragraph runs on into it. Nested items keep a stack of content
    indents; a list marker, or a line after a blank one, indented less than an item's content
    leaves that item (any other line runs on lazily as a paragraph continuation).
    """
    items: list[int] = []                          # content indents
    paragraph = False                              # a paragraph is open
    for line in _unfenced_lines(text, _FENCE_ANY_INDENT):
        if not line.strip():
            paragraph = False
            continue
        indent = _indent(line)
        if not paragraph and indent >= (items[-1] if items else 0) + 4:
            continue                               # an indented code block line
        marker = _LIST_MARKER.match(line)
        while items and (marker or not paragraph) and indent < items[-1]:
            items.pop()
        if marker:
            items.append(_content_indent(marker.group(0)))
        paragraph = True
        yield line


def _content_indent(marker: str) -> int:
    """The content indent of a list item whose marker and following whitespace are ``marker``;
    a marker ending the line puts the content one column past it."""
    width = len(marker.expandtabs(4))
    return width if marker[-1:] in (" ", "\t") else width + 1


def has_open_checkbox(text: str) -> bool:
    """True when `text` has an unticked task-list item outside a fenced code block.

    A bare substring test for `[ ]` refused a fully ticked checklist whose line QUOTED an open-item
    template, so only a box that is itself a list item counts: one inside a code span, in prose or
    in a fenced example is text about a box, not an open one (`_unfenced_lines`).
    """
    return any(_OPEN_TASK.match(line) for line in _unfenced_lines(text))


def _shipped_review_files(root: Path, name: str, arts: Iterable[str], stage: Stage) -> dict[str, bytes]:
    """The SKILL.md, the ledger and the co-changed checklists ``arts`` of skill ``name``, as
    ``stage`` ships them.

    Read the way the decision check reads a skill (`shipped_files`): a SKILL.md edit, a checklist
    line or ticked box written to disk but never staged, a ledger entry likewise, and an untracked
    checklist are not in what this commit carries. Maps the path relative to the skill dir to its
    bytes; a file the stage does not ship is absent. Only these files are read, not the whole skill.
    """
    prefix = "%s/%s/" % (_SKILLS_DIR, name)
    wanted = {"SKILL.md", skill_decisions.LEDGER_REL} | {a[len(prefix):] for a in arts}
    return shipped_files(root / _SKILLS_DIR / name, stage, ignore=lambda rel: rel not in wanted)


def _shipped_skill_md(root: Path, name: str, stage: Stage) -> bytes | None:
    """The bytes of skill ``name``'s SKILL.md as ``stage`` ships it, or None when it ships none."""
    return _shipped_review_files(root, name, (), stage).get("SKILL.md")


def _skill_mds_shipping_a_change(root: Path, changed: Iterable[str], stage: Stage) -> list[str]:
    """``changed`` without the SKILL.md paths whose bytes, as ``stage`` ships them, equal the
    merge-base's.

    `_changed_vs_origin` unions the working tree, so it lists a SKILL.md that only a peer's unstaged
    edit touched; judged as this commit's change, that edit refused an unrelated commit. A SKILL.md
    the stage ships unchanged from the fork point is dropped here; one changed by an earlier
    unpushed commit stays, since what ships still differs. One absent from what ships but present
    at the fork point (a staged deletion) differs too and stays. Every other path is kept.
    """
    base = _merge_base(root)
    if base is None:
        return list(changed)
    kept: list[str] = []
    for path in changed:
        match = _SKILL_MD_RX.match(path)
        if match and (_shipped_skill_md(root, match.group(1), stage)
                      == _checked_out_bytes(root, base, path)):
            continue
        kept.append(path)
    return kept


def _ids_missing_from(ledger: bytes, named: Iterable[str]) -> set[str]:
    """The ids of ``named`` no entry of the ledger bytes carries, read one line at a time.

    Nothing is missing from a ledger that does not parse: `check_skill_decisions` refuses that
    ledger by its line, and an id cannot honestly be called absent from text nobody could read.
    """
    missing = set(named)
    try:
        for entry in skill_decisions.parse_entries(_ledger_lines(ledger)):
            missing.discard(entry.id)
            if not missing:
                break
    except skill_decisions.LedgerError:
        return set()
    return missing


def _decisions_line_failures(name: str, texts: Iterable[str], ledger: bytes, *,
                             unreadable: bool = False) -> list[str]:
    """Why the shipped co-changed checklist ``texts`` of skill ``name`` do not state what it
    decided.

    One of them must hold a `DECISIONS_LINE_RX` line outside any code block (`_statement_lines`:
    a fenced or indented one quotes the format, as a fenced box quotes a box), and every id those
    lines name must be in the shipped
    ``ledger`` bytes. Both sides are read at one stage (`_shipped_review_files`). With an
    ``unreadable`` checklist among them, a missing line is not reported: that checklist may hold
    it, and its own refusal already blocks the change.
    """
    lines = [line for text in texts for line in _statement_lines(text)
             if DECISIONS_LINE_RX.match(line)]
    if not lines and unreadable:
        return []
    if not lines:
        return ["skills/%s: the co-changed checklist has no 'Decisions:' line in the "
                "required form. Name the ledger ids this change added "
                "('Decisions: d-YYYYMMDD-xxxxxxxx, ...') or "
                "say why it decided nothing ('Decisions: none - <reason>'), at the line start or "
                "after a list marker and an optional ticked box ('- [x] Decisions: ...'), outside "
                "a code fence or an indented code block." % name]
    named = set(_DECISION_ID_RX.findall("\n".join(lines)))
    if not named:
        return []
    missing = sorted(_ids_missing_from(ledger, named))
    if not missing:
        return []
    return ["skills/%s: 'Decisions:' names %s, not in the skill's ledger as this change ships it "
            "(%s/%s/%s). Record the entry (python3 plugins/bitranox/hooks/skill_decisions.py add "
            "--from-file <entries.json>) and stage the ledger with this change, or correct the id."
            % (name, ", ".join(missing), _SKILLS_DIR, name, skill_decisions.LEDGER_REL)]


def skill_review_failures(root: Path, changed: Sequence[str],
                          read_original: Callable[[str], str | None] | None = None,
                          stage: Stage | None = None) -> list[str]:
    """A changed SKILL.md needs a co-changed, fully-checked .skillwriter/checklist-*.md - the
    skill-writer procedure's committed receipt. Prose discipline gets cherry-picked; a required
    artifact does not. One of those checklists also says what the change decided
    (`_decisions_line_failures`). The checklists and the ledger are read as ``stage`` ships them
    (default the index), never from the working tree, so a checklist that is not staged is none.
    Every SKILL.md in ``changed`` is judged as changed: `check_skill_review` first drops the ones
    the stage ships unchanged (`_skill_mds_shipping_a_change`).

    One mechanical exception, waived only on proof: a change that re-pads tables and nothing else
    (`table_repad_problem`), judged on the SKILL.md the stage ships. `read_original(rel)` returns
    the merge-base text, or None; it defaults to reading git and is a parameter so tests need
    no remote."""
    stage = STAGE_INDEX if stage is None else stage
    fails: list[str] = []
    names = sorted({m.group(1) for p in changed for m in [_SKILL_MD_RX.match(p)] if m})
    for name in names:
        prefix = "%s/%s/.skillwriter/" % (_SKILLS_DIR, name)
        arts = [p for p in changed if p.startswith(prefix) and p.endswith(".md")]
        shipped = _shipped_review_files(root, name, arts, stage)
        skill_prefix = "%s/%s/" % (_SKILLS_DIR, name)
        # A checklist the stage does not ship (untracked, unstaged-deleted) is no receipt of it.
        kept = [a for a in arts if a[len(skill_prefix):] in shipped]
        if not kept:
            not_a_repad = table_repad_problem(root, "%s/%s/SKILL.md" % (_SKILLS_DIR, name),
                                              shipped.get("SKILL.md"), read_original)
            if not_a_repad is None:
                continue
            unshipped = (" (%s is not in what this change ships: stage it)" % ", ".join(arts)
                         if arts else "")
            fails.append("skills/%s/SKILL.md changed without an updated .skillwriter/checklist-*.md "
                         "in the same change%s - run bitranox:meta-skill-writer and commit its "
                         "checklist artifact. (Not a table re-pad, which needs none: %s.)"
                         % (name, unshipped, not_a_repad))
            continue
        texts, problems = _shipped_checklist_texts(kept, shipped, skill_prefix)
        fails += problems
        fails += _decisions_line_failures(name, texts, shipped.get(skill_decisions.LEDGER_REL, b""),
                                          unreadable=len(texts) < len(kept))
    return fails


def _shipped_checklist_texts(arts: Iterable[str], shipped: Mapping[str, bytes],
                             skill_prefix: str) -> tuple[list[str], list[str]]:
    """(the decoded texts of the shipped checklists ``arts``, the refusals reading them gave).

    A checklist is decoded strictly, as the ledger is: a non-UTF-8 one is refused by name rather
    than read with a replacement character, and an open checkbox in one is refused too.
    """
    texts: list[str] = []
    problems: list[str] = []
    for a in arts:
        try:
            text = shipped[a[len(skill_prefix):]].decode("utf-8")
        except UnicodeDecodeError as exc:
            problems.append("%s is not valid UTF-8 as this change ships it (byte %d) - re-save it "
                            "as UTF-8 and stage it." % (a, exc.start))
            continue
        if has_open_checkbox(text):
            problems.append("%s has unchecked boxes - finish the skill-writer checklist before "
                            "committing." % a)
        texts.append(text)
    return texts, problems


def check_skill_review(root: Path, stage: Stage | None = None) -> list[str]:
    """`skill_review_failures` for every SKILL.md whose text, as ``stage`` ships it, is changed."""
    stage = STAGE_INDEX if stage is None else stage
    changed = _shipping_candidates(root, stage)
    if changed is None:
        return []
    shipping = _skill_mds_shipping_a_change(root, changed, stage)
    return skill_review_failures(root, shipping, stage=stage)


def _shipped_description(root: Path, name: str, stage: Stage) -> str | None:
    """The `description:` of skill ``name``'s SKILL.md as ``stage`` ships it, or None.

    Decoded as `skill_frontmatter.read_text` decodes a file, then read by the same field reader, so
    the lint sees the string the router and the catalog are built from."""
    data = _shipped_skill_md(root, name, stage)
    if data is None:
        return None
    text = data.decode("utf-8-sig", errors="replace")
    return skill_frontmatter.field(skill_frontmatter.frontmatter_block(text), "description")


def cso_failures(root: Path, changed: Iterable[str], stage: Stage | None = None) -> list[str]:
    """A changed skill description must be a single-line plain YAML scalar, trigger-first
    ('Use when ...'), and yield distinctive keywords - that is what makes it router-derivable
    and findable (the CSO rules). Block scalars (`>-`/`|`) and quoted scalars leak their
    style markers into the derived catalog and trigger map.

    The description is read as ``stage`` ships the SKILL.md (default the index), never from the
    working tree; a skill whose SKILL.md the stage does not ship has none to lint."""
    stage = STAGE_INDEX if stage is None else stage
    fails: list[str] = []
    for p in changed:
        m = _SKILL_MD_RX.match(p)
        if not m:
            continue
        desc = _shipped_description(root, m.group(1), stage)
        if desc is None:
            continue
        fails.extend(hc.cso_failures_for("skills/%s" % m.group(1), desc))
    return fails


def _shipped_skill_mds(root: Path, stage: Stage) -> dict[str, bytes] | None:
    """{skill name: SKILL.md bytes} for every skill dir's SKILL.md that ``stage`` ships, or None
    when git cannot list or read them (not a repository, no commit for a push to read)."""
    rc, blobs = _shipped_blobs(root, stage, keep=lambda rel: bool(_SKILL_MD_RX.match(rel)))
    if rc:
        return None
    contents = _read_blobs(root, blobs)
    if contents is None:
        return None
    # Every listed path matched when ``keep`` selected it; the match is taken again for its name.
    return {m.group(1): data for (_sha, rel), data in zip(blobs, contents, strict=True)
            if (m := _SKILL_MD_RX.match(rel))}


def frontmatter_failures(root: Path, stage: Stage | None = None) -> list[str]:
    """EVERY shipped SKILL.md must have front matter a parser accepts, and only ONE of them.

    `cso_failures` above cannot reach this: it lints the description that `frontmatter_description`
    already recovered, and that reader is a regex over the first `---` split, so it recovers a
    value from a block no YAML parser would accept and from a file carrying a second block. Those
    checks lived only in `frontmatter_problems`, whose sole caller audits LOCAL unshipped skills -
    so the marketplace's own commits were never gated by them.

    Unlike its neighbours this sweeps the WHOLE skills dir rather than the changed paths. Changed-
    only would rebuild the blind spot the check exists to close: the descriptions that prompted it
    survived because nothing ever swept the full set, and a defect can arrive in an untouched file
    through a merge, a mirror sync, or an edit made outside the hook. The sweep costs milliseconds
    over 81 files.

    Each SKILL.md is read as ``stage`` ships it (default the index), never from the working tree:
    a peer's unstaged description edit, or a skill dir nobody added yet, is not in this commit and
    must not refuse it. The shipped bytes are written to a scratch skills dir so the checks, which
    read a path, run unchanged. Where git cannot say what ships, the working tree is swept."""
    shipped = _shipped_skill_mds(root, STAGE_INDEX if stage is None else stage)
    if shipped is None:
        return hc.frontmatter_problems(root / _SKILLS_DIR)
    with tempfile.TemporaryDirectory(prefix="repo-gate-frontmatter-") as scratch:
        for name, data in shipped.items():
            skill = Path(scratch) / name
            skill.mkdir()
            (skill / "SKILL.md").write_bytes(data)
        return hc.frontmatter_problems(scratch)


def check_frontmatter(root: Path, stage: Stage | None = None) -> list[str]:
    return frontmatter_failures(root, stage=stage)


def _toolbox_nudge_module(root: Path) -> ModuleType | None:
    """The shipped `toolbox-nudge.py`, loaded from its path (the filename is hyphenated).

    Loaded rather than restated: the rules and the exemptions are the hook's own data, so the gate
    cannot drift from the thing it checks. Returns None on a tree with no such hook, so the check
    degrades to silence rather than to a false failure."""
    hook = root / "plugins" / "bitranox" / "hooks" / "toolbox-nudge.py"
    if not hook.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_gate_toolbox_nudge", hook)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def toolbox_rule_coverage_failures(root: Path, nudge: ModuleType | None = None) -> list[str]:
    """Every shipped toolbox tool must have a nudge rule, or a RECORDED reason it has none.

    Like `frontmatter_failures` this sweeps the WHOLE scripts dir rather than the changed paths,
    and for the same reason: `check_cso` next door lints changed files only, so a tool added in one
    commit is never looked at again. That is exactly how five tools shipped with no trigger while
    every gate stayed green - and the PreToolUse nudge, not the prompt router, is the channel that
    does the work here (measured over 2,090 transcripts: 917 firings against the router's 3).

    A STALE exemption fails too: it names a tool nobody ships any more, so it quietly stops meaning
    anything, which is the same silent rot one level up.

    ``nudge`` is the loaded `toolbox-nudge.py` to read the rules from; by default the one shipped
    under ``root`` (`_toolbox_nudge_module`).
    """
    if nudge is None:
        nudge = _toolbox_nudge_module(root)
    if nudge is None:
        return []
    scripts_dir = root / _SKILLS_DIR / "compuse-toolbox" / "scripts"
    shipped = {p.stem for p in sorted(scripts_dir.glob("*.py")) if not p.stem.startswith("_")}
    ruled: set[str] = nudge.ruled_tools()
    exempt = nudge.NO_COMMAND_SHAPE
    fails: list[str] = []
    for tool in sorted(shipped - ruled - set(exempt)):
        fails.append(
            "skills/compuse-toolbox/scripts/%s.py ships with no PreToolUse nudge rule and no "
            "recorded reason. Add a rule to toolbox-nudge.py - price it over the real corpus with "
            "scripts/guard_replay.py and adjudicate the firings - or add an entry to "
            "NO_COMMAND_SHAPE saying why no command shape identifies this chore." % tool)
    for tool in sorted(set(exempt) - shipped):
        fails.append(
            "toolbox-nudge.py NO_COMMAND_SHAPE exempts '%s', which no longer ships under "
            "skills/compuse-toolbox/scripts - drop the entry, or point it at the tool's new "
            "name." % tool)
    # An exemption is the lazy path out of writing a rule, so it has to cost something: the entry
    # must say what was TRIED, not only why the author was not keen. A gate satisfied by an
    # opinion is advice, which is the failure this whole check exists to avoid one level up.
    for tool in sorted(exempt):
        entry = exempt[tool]
        if not (_is_tuple(entry) and len(entry) == 2 and all(
                isinstance(part, str) and part.strip() for part in entry)):
            fails.append(
                "toolbox-nudge.py NO_COMMAND_SHAPE['%s'] must be a (reason, evidence) pair with "
                "both parts non-empty. `evidence` states what was actually tried - the candidate "
                "pattern and what it measured over the real corpus, or why no command shape can "
                "exist for this chore." % tool)
    return fails


def check_toolbox_rule_coverage(root: Path) -> list[str]:
    return toolbox_rule_coverage_failures(root)


def check_cso(root: Path, stage: Stage | None = None) -> list[str]:
    """`cso_failures` for every SKILL.md whose text, as ``stage`` ships it, is changed."""
    stage = STAGE_INDEX if stage is None else stage
    changed = _shipping_candidates(root, stage)
    if changed is None:
        return []
    return cso_failures(root, _skill_mds_shipping_a_change(root, changed, stage), stage=stage)



#: Skills that ship from BOTH this marketplace and their own tool repo, mapped to the twin's
#: path under the shared `public/` tree. The table lives in `mirrored_skills`, which the
#: skill-edit guard reads too (to hand a twin's edit the marketplace copy's decision ledger).
MIRRORED_SKILLS = mirrored_skills.MIRRORED_SKILLS

#: The self-install note only the tool repo's copy carries: there it is true and useful,
#: here it would tell a reader to add a marketplace they are already inside. Matched
#: against a whole blockquote rather than one line, because it wraps over several and a
#: line-at-a-time rule leaves the continuation behind and reports it as drift.
_SELF_INSTALL_RX = lazy_re(r"/plugin marketplace add|/plugin install", re.I)
#: a trailing parenthetical on an H1, the per-repo part of a mirrored skill's title
_H1_PAREN_RX = lazy_re(r"(?<!\s)\s*\([^()]*\)\s*$")


def _public_tree(root: StrPath) -> Path | None:
    """Return the shared `public/` tree holding the tool repos, or None off this machine."""

    for parent in Path(root).resolve().parents:
        if parent.name == "public":
            return parent
    return None


def _marketplace_public(root: StrPath) -> Path | None:
    """The `public/` tree a marketplace checkout at `root` compares its twins in, or None.

    A linked worktree may sit outside the tree (a scratch directory), and then its own parents
    hold no `public/`; the main checkout it belongs to does. Without this, a commit from such a
    worktree compared nothing and passed, whatever the twin said.
    """
    return _public_tree(root) or _public_tree(_checkouts(root)[1])


def normalise_mirror(text: str) -> str:
    """Return the comparable body of a mirrored SKILL.md.

    Three divergences are by convention, not drift, so they are erased rather than
    reported: the `name:` field (each copy uses its own repo's skill name), a trailing
    `(<name>)` on the H1, and the tool repo's self-install blockquote. Everything else is
    content, and content that differs between the copies is drift by definition.

    The H1 rule is wider than its purpose: a trailing parenthetical with no nested
    parentheses is erased on EVERY line starting with `# ` (a `# ` comment in a code block
    included), whatever it holds. The text before it is compared verbatim, so an H1 renamed
    to the skill's own name is drift.
    """

    source = text.splitlines()
    lines: list[str] = []
    index = 0
    while index < len(source):
        line = source[index]
        if line.startswith("> "):
            end = index
            while end < len(source) and source[end].startswith(">"):
                end += 1
            block = source[index:end]
            index = end
            if not _SELF_INSTALL_RX.search("\n".join(block)):
                lines.extend(block)
            continue
        index += 1
        if line.startswith("name:"):
            lines.append("name: <per-repo>")
        elif line.startswith("# "):
            lines.append(_H1_PAREN_RX.sub(" (<per-repo>)", line))
        else:
            lines.append(line)
    # A dropped blockquote leaves a blank line behind on the side that carried it.
    joined = "\n".join(lines)
    while "\n\n\n" in joined:
        joined = joined.replace("\n\n\n", "\n\n")
    return joined.strip() + "\n"


# Neither side ships these to the other: `.skillwriter` is the marketplace's own commit receipt and
# the rest are build or tool output. One of these appearing in a twin would otherwise block every
# commit touching that skill, for a file no reader ever sees.
MIRROR_IGNORED_DIRS = {".skillwriter", "__pycache__", ".pytest_cache", ".git", ".ruff_cache"}


#: The refs naming a repository's PUBLISHED text, most specific first: the remote's own default
#: branch, then the two names a default branch has in this tree.
_PUBLISHED_REFS = ("origin/HEAD", "origin/master", "origin/main")


def _mirror_ignored(rel: str) -> bool:
    return bool(MIRROR_IGNORED_DIRS & set(rel.split("/")))


def _working_tree_files(skill_dir: StrPath, *, ignore: PathFilter = _mirror_ignored) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for path in sorted(hc.rglob_skipping_junctions(skill_dir, "*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir).as_posix()
        if not ignore(rel):
            found[rel] = path.read_bytes()
    return found


def _published_commit(directory: StrPath) -> str | None:
    for ref in _PUBLISHED_REFS:
        rc, out, _ = _git(directory, "rev-parse", "--verify", "-q", ref + "^{commit}")
        if rc == 0 and out.strip():
            return out.strip()
    return None


def _checked_out_bytes(directory: StrPath, commit: str, rel: str, env: Env = None) -> bytes | None:
    """A file of ``commit`` exactly as a checkout here would write it (eol and filters applied).

    ``commit`` "" names the INDEX (``:./rel``), which is what the next commit will carry; with
    ``env`` naming a ``GIT_INDEX_FILE``, that index."""
    # One git process per file, not one `cat-file --batch --filters` for all of them: fed its
    # "<object> <path>" lines, the batch writes each file filtered but heads it with the
    # UNFILTERED blob size (git 2.53.0: an eol=crlf file of 8 bytes came back as 10 under a
    # "blob 8" header), so the stream cannot be split wherever a filter changes the length -
    # exactly the Windows autocrlf case this reader exists for.
    try:
        out = subprocess.run(["git", "cat-file", "--filters", "%s:./%s" % (commit, rel)],
                             cwd=str(directory), capture_output=True, env=env)
    except Exception:  # noqa: BLE001
        return None
    return out.stdout if out.returncode == 0 else None


#: What the commit and push gates read of the side being committed: the index on a commit, HEAD
#: on a push (or `gh pr create`, which publishes HEAD). A commit that takes files from disk itself
#: is a `CommitSelection` instead.
STAGE_INDEX, STAGE_HEAD = "index", "HEAD"


@dataclass(frozen=True, slots=True)
class AddStep:
    """One plain `git add` that runs in the same command before its commit: the directory it runs
    in and its operands, replayed by `_stage_selection` exactly as written."""

    where: str
    operands: tuple[str, ...]


class CommitSelection:
    """A `git commit` whose shipped files the index read before the command does not show.

    Such a commit stages files only when the command runs, so the index a PreToolUse gate reads
    beforehand is not what it ships. Measured 2026-10-24: `git commit -F msg -- <paths>` with no
    `git add` was refused as DRIFT quoting the old SKILL.md while the files on disk were in sync;
    measured 2026-11-21: `git add <files> && git commit` passed with an unbumped plugin version,
    because the index read before the add held none of the change. Git defines the selection, and
    `_selection_index` has git build it:

    * ``all`` (`-a`): the index, with every tracked file re-staged from disk.
    * ``only`` (`<paths>`, `-o`): HEAD, with the named paths staged from disk, so a change staged
      elsewhere is NOT in this commit.
    * ``include`` (`-i <paths>`): the index, with the named files re-staged from disk.
    * ``index`` (a plain commit after `git add` statements): the index as those adds leave it.

    ``where`` is the directory the commit runs in, which the pathspecs are relative to.
    ``staged_first`` are the plain `git add` statements before the commit, replayed on a copy of
    the index first (an ``only`` commit ignores them: it starts from HEAD).

    Not seen by any PreToolUse reading, this one or the index: a `pre-commit` hook that edits and
    stages files, a script that stages files itself, and environment the command's git gets but
    this hook does not (a `GIT_*` variable or `GIT_CONFIG_*` injected into the shell from outside
    the command text).
    """

    __slots__ = ("mode", "pathspecs", "staged_first", "where")

    def __init__(self, mode: str, pathspecs: Iterable[str] = (), where: StrPath | None = None,
                 staged_first: Iterable[AddStep] = ()) -> None:
        self.mode = mode
        self.pathspecs: tuple[str, ...] = tuple(pathspecs)
        self.where = where
        self.staged_first: tuple[AddStep, ...] = tuple(staged_first)

    def __repr__(self) -> str:
        return "CommitSelection(%r, %r, %r, %r)" % (self.mode, self.pathspecs, self.where,
                                                    self.staged_first)


#: What a gated command ships from the side being committed: `STAGE_INDEX`, `STAGE_HEAD`, or a
#: commit that takes its own files (`CommitSelection`).
type Stage = str | CommitSelection


def _is_commit(stage: Stage | None) -> bool:
    """True for any stage a COMMIT ships (the index, or a `CommitSelection`), False for a push."""
    return stage == STAGE_INDEX or isinstance(stage, CommitSelection)


def _selection_top(skill_dir: StrPath, selection: CommitSelection) -> str | None:
    """The repository top both the skill and the commit live in, or None if they differ or git fails."""
    if selection.where is None:
        return None                          # no directory to ask git in: it cannot say either
    rc_top, here_top, _ = _git(skill_dir, "rev-parse", "--show-toplevel")
    rc_where, where_top, _ = _git(selection.where, "rev-parse", "--show-toplevel")
    if rc_top or rc_where or os.path.normcase(here_top.strip()) != os.path.normcase(where_top.strip()):
        return None
    return here_top.strip()


def _stage_selection(selection: CommitSelection, top: str, real_index: str, temp_index: str,
                     env: Mapping[str, str]) -> bool:
    """Build in ``temp_index`` what ``selection`` commits, with git's own staging; False if git fails.

    The same plumbing the commit runs: `add -u` re-stages tracked files for `-a` and `-i`, and a
    `<paths>` commit starts from HEAD and updates every path the pathspecs match in the index or
    HEAD (so a path `git rm` removed is removed here too). A partial commit keeps HEAD's blob for a
    skip-worktree entry (sparse checkout), which a HEAD-built index cannot know, so any such match
    gives False and the index reading."""
    where = selection.where
    if where is None:
        return False                         # `_selection_top` already refused it
    if selection.mode == "only":
        rc_m, named = _git_paths(where, "ls-files", "--full-name", "--with-tree=HEAD", "--",
                                 *selection.pathspecs)
        rc_t, tagged = _git_paths(where, "ls-files", "-t", "--full-name", "--", *selection.pathspecs)
        if rc_m or rc_t or any(row.startswith("S ") for row in tagged):
            return False
        if _git(top, "read-tree", "HEAD", env=env)[0]:
            return False
        return not named or _git(top, "update-index", "--add", "--remove", "--", *named, env=env)[0] == 0
    if not os.path.isfile(real_index):
        return False
    # copy2, not copyfile: git trusts an entry's stat data only while the index file's own mtime
    # is newer than the entry ("racy git"). A copy stamped now makes a same-size edit from the
    # second of the last commit look clean to a whole-second build (macOS git), so the add and
    # -a below would not stage it.
    shutil.copy2(real_index, temp_index)
    if not _replay_adds(selection.staged_first, top, env):
        return False
    if selection.mode == "index":
        return True
    specs = ("--", ":/") if selection.mode == "all" else ("--", *selection.pathspecs)
    return _git(where, "add", "-u", *specs, env=env)[0] == 0


def _replay_adds(adds: Sequence[AddStep], top: str, env: Mapping[str, str]) -> bool:
    """Run each `git add` of the command into the temp index ``env`` names; False if one fails.

    An add whose directory lies in another repository stages nothing here and is skipped. One that
    fails (a missing path, an ignored file) stops the real command at that add too, so the reading
    falls back rather than guessing what a half-run command ships."""
    for step in adds:
        rc, step_top, _ = _git(step.where, "rev-parse", "--show-toplevel")
        if rc:
            return False
        if os.path.normcase(step_top.strip()) != os.path.normcase(top):
            continue
        if _git(step.where, "add", *step.operands, env=env)[0]:
            return False
    return True


@contextlib.contextmanager
def _selection_index(directory: StrPath, selection: CommitSelection) -> Iterator[dict[str, str] | None]:
    """Yield the git environment whose index holds what ``selection`` commits, or None.

    Git builds the selection itself, in a throwaway index (`GIT_INDEX_FILE`), and callers read it
    back from there. Reproducing git's add logic by hand was tried first and, over three adversarial
    review rounds on 2026-10-24, kept missing rules git applies: the stat cache (a stat-clean entry
    keeps its STAGED blob under `-a`), the safer-CRLF rule (a CRLF blob already in the index is not
    converted), symlinks and paths behind a symlinked directory, clean filters, and assume-unchanged
    entries. Staging writes the same blobs the commit itself will write; it runs with an empty
    `core.hooksPath`, so no user hook fires during the check, and with `core.splitIndex=false`, so
    no shared-index file is left in the real git dir. None when git cannot say what it takes."""
    top = _selection_top(directory, selection)
    rc, real_index, _ = _git(directory, "rev-parse", "--path-format=absolute", "--git-path", "index")
    if top is None or rc:
        yield None
        return
    with tempfile.TemporaryDirectory(prefix="repo-gate-index-") as scratch:
        temp_index, no_hooks = os.path.join(scratch, "index"), os.path.join(scratch, "no-hooks")
        os.mkdir(no_hooks)
        env = _with_git_config({**os.environ, "GIT_INDEX_FILE": temp_index},
                               (("core.hooksPath", no_hooks), ("core.splitIndex", "false")))
        yield env if _stage_selection(selection, top, real_index.strip(), temp_index, env) else None


def _with_git_config(env: dict[str, str], pairs: Sequence[tuple[str, str]]) -> dict[str, str]:
    """``env`` with ``pairs`` appended to the ``GIT_CONFIG_COUNT`` entries it already carries.

    The replay must see the config the real commit will see. A caller's environment can carry its
    own entries (a test pinning core.autocrlf, a launcher trusting a share with safe.directory), and
    setting the count to just our pairs dropped them: on Git for Windows the replay then fell back
    to the system core.autocrlf=true and reported LF for a commit that ships CRLF. A count git
    would reject anyway is treated as none, so the replay still runs.
    """
    raw = env.get("GIT_CONFIG_COUNT", "0")
    start = int(raw) if raw.isascii() and raw.isdigit() else 0
    out = dict(env)
    for offset, (key, value) in enumerate(pairs):
        out["GIT_CONFIG_KEY_%d" % (start + offset)] = key
        out["GIT_CONFIG_VALUE_%d" % (start + offset)] = value
    out["GIT_CONFIG_COUNT"] = str(start + len(pairs))
    return out


def _git_anchor(skill_dir: Path) -> tuple[Path, str]:
    """(an existing directory to run git in, ``skill_dir`` as a pathspec relative to it).

    The skill dir itself with pathspec ".", or, for a dir gone from disk, its nearest existing
    ancestor: `rm -rf` without `git rm` deletes nothing the index or HEAD ships, and git cannot
    run in a directory that does not exist, so a reader anchored there would see nothing at all.
    """
    here = skill_dir
    while not here.is_dir() and here.parent != here:
        here = here.parent
    return here, skill_dir.relative_to(here).as_posix()


def _under(sub: str, path: str) -> str | None:
    """``path`` (relative to the git anchor) relative to the skill dir ``sub``, or None if
    outside it."""
    if sub == ".":
        return path
    return path[len(sub) + 1:] if path.startswith(sub + "/") else None


def _selected_files(skill_dir: StrPath, selection: CommitSelection, *,
                    ignore: PathFilter = _mirror_ignored) -> dict[str, bytes] | None:
    """`shipped_files` for a `CommitSelection`, or None when git cannot say what it takes."""
    here, sub = _git_anchor(Path(skill_dir))
    with _selection_index(here, selection) as env:
        if env is None:
            return None
        rc_l, listed = _git_paths(here, "ls-files", "--", sub, env=env)
        if rc_l:
            return None
        found: dict[str, bytes] = {}
        for path in dict.fromkeys(listed):
            rel = _under(sub, path)
            if rel is None or ignore(rel):
                continue
            data = _checked_out_bytes(here, "", path, env=env)
            if data is None:
                return None
            found[rel] = data
        return dict(sorted(found.items()))


def shipped_files(skill_dir: StrPath, stage: Stage, *, ignore: PathFilter = _mirror_ignored) -> Files:
    """Map every comparable file of a mirrored skill to the bytes a commit or push SHIPS.

    The side being committed is judged by what its commit carries, never by its working tree: an
    unstaged edit is not part of a commit, and a staged one is not part of a push until it is
    committed (#111). ``stage`` is ``STAGE_INDEX``, ``STAGE_HEAD`` or a `CommitSelection`, the one
    kind of commit that DOES take files from the working tree; when git cannot say what that
    selection takes, the index is read, as for a plain commit. Without git, or with nothing to list
    (no commit yet), the working tree is all there is, and that is what is compared. A skill dir
    gone from disk is still read at ``stage`` (`_git_anchor`): only what the stage lists counts.

    ``ignore(rel)`` names the files left out; the default is the mirror comparison's set, and the
    decision check passes a narrower one because its ledger lives under `.skillwriter/`.
    """
    skill_dir = Path(skill_dir)
    if isinstance(stage, CommitSelection):
        selected = _selected_files(skill_dir, stage, ignore=ignore)
        if selected is not None:
            return selected
        stage = STAGE_INDEX
    here, sub = _git_anchor(skill_dir)
    if stage == STAGE_INDEX:
        commit, (rc, listed) = "", _git_paths(here, "ls-files", "--", sub)
    else:
        commit, (rc, listed) = "HEAD", _git_paths(here, "ls-tree", "-r", "--name-only", "HEAD",
                                                  "--", sub)
    if rc:
        return _working_tree_files(skill_dir, ignore=ignore)
    found: Files = {}
    for path in dict.fromkeys(listed):           # an unmerged path is listed once per stage
        rel = _under(sub, path)
        if rel is None or ignore(rel):
            continue
        data = _checked_out_bytes(here, commit, path)
        if data is None:
            return _working_tree_files(skill_dir, ignore=ignore)
        found[rel] = data
    return dict(sorted(found.items()))


def _on_published(skill_dir: StrPath, local_since: Callable[[str], LocalChanges | None],
                  fallback: Callable[[], Files], ignore: PathFilter = _mirror_ignored) -> Files:
    """The published ref's files, each one the checkout changed since forking replaced by its local copy.

    ``local_since(base)`` returns ``(paths, read)`` - the paths changed here since the fork point
    ``base`` and a reader giving a path's local bytes, or None for a path that is gone - or None
    when it cannot tell. Every failure to read git hands over to ``fallback()``. ``ignore(rel)``
    names the files left out, as in `shipped_files`.
    """
    skill_dir = Path(skill_dir)
    published = _published_commit(skill_dir)
    if published is None:
        return fallback()
    rc, base, _ = _git(skill_dir, "merge-base", "HEAD", published)
    base = base.strip()
    rc_up, upstream = _git_paths(skill_dir, "ls-tree", "-r", "--name-only", published, "--", ".")
    local = local_since(base) if rc == 0 and base else None
    if rc_up or local is None:
        return fallback()
    paths, read = local
    found: Files = {}
    for rel in upstream:
        if rel in paths or ignore(rel):
            continue
        data = _checked_out_bytes(skill_dir, published, rel)
        if data is None:
            return fallback()
        found[rel] = data
    for rel in paths:
        data = None if ignore(rel) else read(rel)
        if data is not None:
            found[rel] = data
    return dict(sorted(found.items()))


def _changed_since(skill_dir: StrPath, base: str, *upto: str) -> tuple[int, list[str]]:
    # --no-renames: with rename detection on, a moved file lists only its NEW name, and the old one
    # would be read back from the published ref as a file that still exists.
    return _git_paths(skill_dir, "diff", "--name-only", "--relative", "--no-renames", base, *upto, "--", ".")


def mirror_files(skill_dir: StrPath) -> Files:
    """Map every comparable file of a mirrored skill to its NEWEST bytes, by relative posix path.

    The reading of the AUDITS (`--mirrors`, `--mirror-of`); the commit and push gates read
    `shipped_files` and `published_files` instead.

    A checkout is not the newest text of anything it has not edited. Measured 2026-10-02: the main
    marketplace checkout sat 16 commits behind origin under another session's uncommitted work, and
    a tool repo whose skill matched origin/master exactly was blocked as DRIFT with no bypass. The
    same staleness hides real drift too, when a stale checkout agrees with a stale twin.

    So a file edited here - uncommitted, untracked, or committed since this checkout forked from
    the published ref - is read from disk, because that is the change in progress; every other
    file is read from the published ref, because that is what installs get. A checkout level with
    or ahead of origin therefore reads exactly as its working tree. Without git, a published ref or
    a fork point, the working tree is all there is, and that is what is compared.
    """

    skill_dir = Path(skill_dir)

    def local_since(base: str) -> LocalChanges | None:
        rc_ed, edited = _changed_since(skill_dir, base)
        rc_un, untracked = _git_paths(skill_dir, "ls-files", "--others", "--exclude-standard", "--", ".")
        if rc_ed or rc_un:
            return None
        return set(edited) | set(untracked), lambda rel: (
            (skill_dir / rel).read_bytes() if (skill_dir / rel).is_file() else None)

    return _on_published(skill_dir, local_since, lambda: _working_tree_files(skill_dir))


def published_files(skill_dir: StrPath, *, ignore: PathFilter = _mirror_ignored) -> Files:
    """Map every comparable file of a mirrored skill to what its repo has PUBLISHED or COMMITTED.

    The reading of the side a commit or push is NOT being made in: its published ref, with every
    file it committed since forking from that ref read from HEAD. Its uncommitted and untracked
    files are ignored - they belong to another session's work in progress, which neither commit
    ships. Measured as #84: a tool-repo commit was blocked as DRIFT by a marketplace edit nobody
    had committed. With no published ref this is HEAD; without git, the working tree. ``ignore``
    as in `shipped_files`: the twin decision check reads the ledger, which the default leaves out.
    """

    skill_dir = Path(skill_dir)

    def local_since(base: str) -> LocalChanges | None:
        rc_ed, edited = _changed_since(skill_dir, base, "HEAD")
        if rc_ed:
            return None
        return set(edited), lambda rel: _checked_out_bytes(skill_dir, "HEAD", rel)

    return _on_published(skill_dir, local_since,
                         lambda: shipped_files(skill_dir, STAGE_HEAD, ignore=ignore),
                         ignore=ignore)


#: A published ref last fetched longer ago than this is named beside the comparison that read it.
STALE_REF_DAYS = 7


def _clone_time(common: StrPath) -> float | None:
    """The clone's own timestamp from the first entry of `logs/HEAD`, or None."""
    try:
        first = (Path(common) / "logs" / "HEAD").read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
        who, message = first.split("\t", 1)
        return float(who.split()[-2]) if message.startswith("clone:") else None
    except (OSError, ValueError, IndexError):
        return None


def ref_age_days(directory: StrPath, now: float | None = None) -> float | None:
    """Days since the repository holding `directory` last fetched its remote, or None if unknown.

    FETCH_HEAD is rewritten by every fetch and pull, a no-op one included, so its mtime is the last
    fetch. It is per-worktree: a fetch run from a linked worktree writes `worktrees/<name>/FETCH_HEAD`
    and leaves the common one alone, so the newest of all of them is the answer. A clone writes no
    FETCH_HEAD; its `logs/HEAD` clone entry dates the refs instead. Probed on git 2.x, 2026-10-05.
    """
    rc, out, _ = _git(directory, "rev-parse", "--git-common-dir")
    if rc or not out.strip():
        return None
    common = Path(out.strip())
    if not common.is_absolute():
        common = Path(directory) / common
    stamps: list[float] = []
    for candidate in [common / "FETCH_HEAD", *sorted((common / "worktrees").glob("*/FETCH_HEAD"))]:
        try:
            stamps.append(candidate.stat().st_mtime)
        except OSError:
            continue
    if not stamps:
        stamps = [stamp for stamp in [_clone_time(common)] if stamp is not None]
    if not stamps:
        return None
    return max(0.0, ((time.time() if now is None else now) - max(stamps)) / 86400)


def stale_ref_notes(directories: Iterable[StrPath]) -> list[str]:
    """One line per directory whose published ref was last fetched over STALE_REF_DAYS ago.

    Read-only by design: the gates never fetch (a network call inside a commit hook), so the most
    they can do is say how old the text they compared against is."""
    notes: list[str] = []
    for directory in directories:
        age = ref_age_days(directory)
        if age is not None and age > STALE_REF_DAYS:
            notes.append("note: the published ref of %s was last fetched %.1f days ago - it may be "
                         "behind its origin; refresh it with a fetch in that repo and compare again."
                         % (directory, age))
    return notes


def _mirror_readers(committing: str | None,
                    stage: Stage) -> tuple[FilesReader, FilesReader, tuple[str, ...]]:
    """(marketplace reader, twin reader, sides whose published ref is read) for one comparison."""
    if committing is None:
        return mirror_files, mirror_files, ("marketplace", "twin")

    def shipped(skill_dir: StrPath) -> Files:
        return shipped_files(skill_dir, stage)

    if committing == "marketplace":
        return shipped, published_files, ("twin",)
    return published_files, shipped, ("marketplace",)


def _mirror_differences(mine_files: Mapping[str, bytes],
                        their_files: Mapping[str, bytes]) -> tuple[list[str], list[str]]:
    """(differing paths, sample diff lines of SKILL.md) between the marketplace and twin readings."""
    differing: list[str] = []
    sample: list[str] = []
    for rel in sorted(set(mine_files) | set(their_files)):
        mine, theirs = mine_files.get(rel), their_files.get(rel)
        if mine is None:
            differing.append("%s (only in the twin)" % rel)
        elif theirs is None:
            differing.append("%s (only in the marketplace)" % rel)
        elif rel == "SKILL.md":
            a = normalise_mirror(theirs.decode("utf-8"))
            b = normalise_mirror(mine.decode("utf-8"))
            if a != b:
                differing.append(rel)
                diff = difflib.unified_diff(a.splitlines(), b.splitlines(), "twin", "marketplace",
                                            lineterm="", n=0)
                sample = [line for line in diff
                          if line[:1] in "+-" and line[:3] not in ("---", "+++")]
        elif mine != theirs:
            differing.append(rel)
    return differing, sample


def _matches_uncommitted_other_side(committing: str | None, here_dir: Path, twin_dir: Path,
                                    mine_files: Files, their_files: Files) -> bool:
    """True when the side being committed matches the OTHER side's uncommitted text exactly.

    A change made to both copies of a mirrored skill could otherwise commit on neither side first:
    each commit reads the other side at what it committed, and neither has (user decision
    2026-10-12, [200]). The other side is re-read at its newest text, the audits' reading."""
    if committing == "marketplace":
        their_files = mirror_files(twin_dir)
    else:
        mine_files = mirror_files(here_dir)
    return bool(mine_files and their_files) and not _mirror_differences(mine_files, their_files)[0]


def _fixed_on_disk(committing: str | None, here_dir: Path, twin_dir: Path, mine_files: Files,
                   their_files: Files) -> bool:
    """True when the committing side's WORKING TREE already matches the other side's reading.

    A commit is judged on what it takes (the index, or its `CommitSelection`), so a fix that sits
    unstaged still drifts there - but the remedy is to stage it, not to regenerate text that is
    already right ([920])."""
    if committing == "marketplace":
        disk, other = _working_tree_files(here_dir), their_files
        return bool(disk) and not _mirror_differences(disk, other)[0]
    disk = _working_tree_files(twin_dir)
    return bool(disk) and not _mirror_differences(mine_files, disk)[0]


#: The phrase every `_unstaged_message` carries, so the tool-repo gate can label that refusal.
_UNSTAGED_MARK = "is modified but not staged"


def _unstaged_message(name: str, skill_dir: Path, differing: Sequence[str], stage: Stage) -> str:
    """The refusal for a commit whose mirror fix is on disk but not in what the commit takes."""
    named = isinstance(stage, CommitSelection) and stage.mode in ("only", "include")
    remedy = ("name it among the commit's paths too - this commit takes only the paths it names"
              if named else "git add it, then commit again")
    return ("skills/%s: %s %s in %s - the file on disk already matches its twin, but what this "
            "commit takes does not. Nothing needs regenerating: %s."
            % (name, ", ".join(differing[:6]), _UNSTAGED_MARK, skill_dir, remedy))


def mirror_failures(root: StrPath, names: Iterable[str], committing: str | None = None,
                    stage: Stage = STAGE_INDEX, notices: list[str] | None = None,
                    twins: Mapping[str, StrPath] | None = None,
                    mirrors: Mapping[str, str] | None = None,
                    log: RefusalLog | None = None) -> list[str]:
    """Return a failure per mirrored skill in ``names`` whose twin has drifted.

    A mirrored skill is a DIRECTORY. Several pairs ship `references/` and `scripts/` beside their
    `SKILL.md`, and comparing only `SKILL.md` let three changed reference and script files sit
    unreported while this check printed "in sync" - an absence claim that is wrong is worse than
    no check, because it is the answer the reader hoped for.

    `SKILL.md` is compared through `normalise_mirror`, which erases the three by-convention
    divergences. Every other file must match byte for byte: nothing about them is per-repo.

    How each side is read depends on who asks. ``committing`` None is an AUDIT: both sides at
    their newest text (`mirror_files`). A GATE names the side being committed ("marketplace" or
    "twin"): that side is read at what it ships (`shipped_files` at ``stage``, the index or HEAD)
    and the other at what it published or committed (`published_files`), so neither another
    session's uncommitted edit nor this repo's unstaged one decides a commit. A side with nothing
    to compare - not checked out, or nothing committed - is skipped, as the audit reports.

    A drift message names every side read from a published ref that was last fetched over
    STALE_REF_DAYS ago (`stale_ref_notes`): stale text is the likeliest false drift, and the
    gates never fetch.

    A COMMIT (a gate at ``STAGE_INDEX``) that drifts only from the other side's COMMITTED text but
    matches its uncommitted text exactly is a coordinated change to both copies, and passes: the
    pair is reported in ``notices`` instead, naming the repo to commit next. Only a caller that
    passes a ``notices`` list gets that reading, so the pass can never arrive without its notice.
    A push still reads the other side at what it committed, so the pair cannot be published
    until both sides are.

    ``twins`` maps a skill name to the twin directory to read instead of its main-checkout path, for
    a tool repo worked in from a linked worktree (`_tool_repo_twins`). ``mirrors`` is the pair table,
    `MIRRORED_SKILLS` unless a caller passes another.

    A gate committing the twin also judges the twin's shipped text against the marketplace copy's
    decision ledger (`_twin_decision_failures`), whether or not the pair drifted; ``log``, when
    given, receives an audit record per such refusal.
    """

    public = _marketplace_public(root)
    if public is None:
        return []
    mirrors = MIRRORED_SKILLS if mirrors is None else mirrors
    read_here, read_twin, from_published = _mirror_readers(committing, stage)
    # An audit (committing None) already reads both sides at their newest text: never lenient.
    lenient = committing is not None and _is_commit(stage) and notices is not None
    fails: list[str] = []
    for name in sorted(names):
        relative = mirrors.get(name)
        if relative is None:
            continue
        here_dir = Path(root) / "plugins" / "bitranox" / "skills" / name
        twin_dir = Path((twins or {}).get(name) or public / relative)
        if not (here_dir / "SKILL.md").exists() or not (twin_dir / "SKILL.md").exists():
            # The tool repo is not checked out on this machine, so there is nothing to
            # compare against. Silence is right: the audit mode reports the skip.
            continue
        mine_files, their_files = read_here(here_dir), read_twin(twin_dir)
        if not mine_files or not their_files:
            continue  # nothing committed on one side yet: no text either commit could ship
        if committing == "twin":
            # Before the drift test: a twin in sync with an uncommitted marketplace edit passes it.
            fails += _twin_decision_failures(name, here_dir, their_files, log)
        differing, sample = _mirror_differences(mine_files, their_files)
        if not differing:
            continue
        if committing == "marketplace":
            held = _twin_held_in_tool_worktree(name, twin_dir, mine_files, lenient, notices)
        elif committing is None and twins is None:
            # `--mirrors` only: `--mirror-of` (``twins`` given) asks about ONE checkout's text.
            held = _twin_in_sync_in_tool_worktree(name, twin_dir, mine_files, notices)
        else:
            held = False
        if held:
            continue
        # ``lenient`` is only ever True with ``notices`` given; the test states it for the reader.
        if lenient and notices is not None and _matches_uncommitted_other_side(
                committing, here_dir, twin_dir, mine_files, their_files):
            other = twin_dir if committing == "marketplace" else here_dir
            notices.append(
                "skills/%s matches its twin only through uncommitted text at %s, so this commit is "
                "allowed; commit that side next - a push from either repo is refused until both "
                "sides are committed." % (name, other))
            continue
        detail = "\n      ".join(sample[:6]) if sample else "\n      ".join(differing[:6])
        if _is_commit(stage) and committing is not None and _fixed_on_disk(
                committing, here_dir, twin_dir, mine_files, their_files):
            fails.append(_unstaged_message(name, here_dir if committing == "marketplace" else twin_dir,
                                           differing, stage) + " First lines:\n      " + detail)
            continue
        dirs = {"marketplace": here_dir, "twin": twin_dir}
        notes = stale_ref_notes([dirs[side] for side in from_published])
        between = "\n    %s\n    " % "\n    ".join(notes) if notes else " "
        shown, against = differing, ""
        if committing == "marketplace" or (committing is None and twins is None):
            # An audit reads every checkout at its newest text, the way it read the twin itself.
            closest = _closest_twin_checkout(twin_dir, mine_files, (differing, sample),
                                             lenient or committing is None)
            if closest is not None:
                # Header and lines from ONE reading, so the lines never name a file the header omits.
                where, kind, (shown, near_sample) = closest
                against = "; against its closest checkout %s, at its %s text" % (where, kind)
                detail = ("\n      ".join(near_sample[:6]) if near_sample
                          else "\n      ".join(shown[:6]))
        fails.append(
            "skills/%s has drifted from its twin at %s (%d differing file(s)%s: %s). Regenerate the "
            "stale side from the other, re-apply only the three divergences (the `name:` line, a "
            "trailing `(<name>)` on the H1 - the H1 text before it must match - and the "
            "self-install blockquote), and bump that repo's plugin.json.%sFirst lines:\n      %s"
            % (name, relative, len(shown), against, ", ".join(shown[:6]), between, detail)
        )
    return fails


def _difference_size(differences: Differences) -> tuple[int, int]:
    """How far apart two readings are: (differing files, changed SKILL.md lines), smaller is closer."""
    differing, sample = differences
    return len(differing), len(sample)


def _closest_twin_checkout(twin_dir: Path, mine_files: Files, published: Differences,
                           lenient: bool) -> tuple[Path, str, Differences] | None:
    """(checkout, reading, differences) of the tool-repo checkout CLOSER to the marketplace text
    than the twin's published reading ``published``, or None when none is.

    A drift message's "First lines" diff against the published twin shows the change both sides
    made when the twin edit sits in a linked worktree of the tool repo, and hides the residue that
    actually blocks. Measured 2026-11-17 shipping 11.10.2: the twin's gate reformatted a code
    example in a worktree, and three refusals showed the shared edit, never the blank line and the
    comment spacing that differed. Every checkout of the twin counts: the one at ``twin_dir`` (whose
    committed text ``published`` already is) and every other one `_tool_worktrees` names, each at
    its committed text and, on a commit (``lenient``), at its uncommitted text too - the readings a
    commit accepts (`_twin_held_in_tool_worktree`, `_matches_uncommitted_other_side`)."""
    best: tuple[Path, str, Differences] | None = None
    best_size = _difference_size(published)
    candidates: list[tuple[Path, Files | None]] = [(twin_dir, None)]
    candidates += [(other, published_files(other)) for other in _tool_worktrees(twin_dir)]
    for other, committed in candidates:
        readings: list[tuple[str, Files]] = [] if committed is None else [("committed", committed)]
        if lenient:
            readings.append(("uncommitted", mirror_files(other)))
        for kind, files in readings:
            if not files:
                continue
            differences = _mirror_differences(mine_files, files)
            if _difference_size(differences) < best_size:
                best, best_size = (other, kind, differences), _difference_size(differences)
    return best


def _tool_worktrees(twin_dir: Path) -> list[Path]:
    """The same twin directory in every OTHER checkout of the tool repo holding it: its main
    checkout and each linked worktree, as `git worktree list` names them, that carries the skill."""
    top, main = _checkouts(twin_dir)
    try:
        relative = Path(twin_dir).resolve().relative_to(top)
    except ValueError:
        return []
    rc, out, _ = _git(main, "worktree", "list", "--porcelain", "-z")
    if rc:
        return []
    found: list[Path] = []
    for field in out.split("\0"):
        if not field.startswith("worktree "):
            continue
        path = Path(field[len("worktree "):]).resolve()
        if path != top and (path / relative / "SKILL.md").exists():
            found.append(path / relative)
    return found


def _twin_held_in_tool_worktree(name: str, twin_dir: Path, mine_files: Files, lenient: bool,
                                notices: list[str] | None) -> bool:
    """True when another checkout of the tool repo holds the twin text the marketplace ships.

    The mirror of what a tool-repo commit already accepts from marketplace worktrees: the twin
    edit is often committed in a linked worktree of the tool repo, because its main checkout is
    another session's working tree. Read only the main checkout, the marketplace commit was refused
    as drift while the tool repo's push waited for the marketplace to publish, and the one route
    that passed wrote the twin into that other session's tree (measured 2026-10-26). A worktree's
    COMMITTED text counts for a commit and a push; its uncommitted text for a commit only (``lenient``),
    the same rule the main checkout follows. Each pass is reported in ``notices`` when given.
    """
    for other in _tool_worktrees(twin_dir):
        if not _mirror_differences(mine_files, published_files(other))[0]:
            if notices is not None:
                notices.append("skills/%s matches its twin as committed in the tool repo's "
                               "checkout at %s; publish that branch to the tool repo once this "
                               "marketplace change is published." % (name, other))
            return True
        if lenient and not _mirror_differences(mine_files, mirror_files(other))[0]:
            if notices is not None:
                notices.append("skills/%s matches its twin only through uncommitted text at %s, "
                               "so this commit is allowed; commit that side next - a push from "
                               "either repo is refused until both sides are committed."
                               % (name, other))
            return True
    return False


def _twin_in_sync_in_tool_worktree(name: str, twin_dir: Path, mine_files: Files,
                                   notices: list[str] | None) -> bool:
    """True when an AUDIT finds the marketplace text in another checkout of the tool repo.

    The audit's counterpart of `_twin_held_in_tool_worktree`: one change made in fresh worktrees
    on both sides read DRIFT for every pair, because the audit read only the tool repo's main
    checkout, and each pair had to be diffed by hand (measured 2026-11-27). Every other checkout is
    read at its newest text, as the audit reads the twin itself; a match is named in ``notices``."""
    for other in _tool_worktrees(twin_dir):
        if not _mirror_differences(mine_files, mirror_files(other))[0]:
            if notices is not None:
                notices.append("skills/%s matches its twin in the tool repo's checkout at %s; "
                               "the tool repo's main checkout still differs until that change "
                               "lands there." % (name, other))
            return True
    return False


#: Any file of a skill: a mirrored skill is a directory, so a change to its `references/` or
#: `scripts/` touches it as surely as one to its SKILL.md.
_SKILL_FILE_RX = lazy_re(r"^%s/([^/]+)/" % re.escape(_SKILLS_DIR))


def _index_changes(root: StrPath, env: Env = None) -> tuple[int, list[str]]:
    """Paths the index (``env``'s, else the real one) changes against HEAD; all of it before a first commit."""
    if _git(root, "rev-parse", "--verify", "-q", "HEAD")[0]:
        return _git_paths(root, "ls-files", env=env)
    return _git_paths(root, "diff", "--cached", "--name-only", "--no-renames", "HEAD", env=env)


def _pushed_changes(root: StrPath, published: str | None = "origin/master") -> tuple[int, list[str]]:
    """(rc, paths) the commits since ``published`` change; rc non-zero when there is no such ref."""
    if not published or _git(root, "rev-parse", "--verify", "-q", published)[0]:
        return 1, []
    return _git_paths(root, "diff", "--name-only", "--no-renames", published + "...HEAD")


def _commit_changes(root: StrPath, stage: Stage) -> tuple[int, list[str]]:
    """(rc, paths) a COMMIT at ``stage`` changes against HEAD: its staged index, or its selection.

    When git cannot build a `CommitSelection`, the working tree's changes count too: the commit
    may take any of them, and a path counted that it does not take only means a check that was
    not needed, never a drift let through."""
    if not isinstance(stage, CommitSelection):
        return _index_changes(root)
    with _selection_index(root, stage) as env:
        if env is not None:
            return _index_changes(root, env)
    rc_i, staged = _index_changes(root)
    rc_w, unstaged = _git_paths(root, "diff", "--name-only", "--no-renames", "HEAD")
    return rc_i or rc_w, staged + unstaged


def check_skill_mirrors(root: Path, stage: Stage = STAGE_INDEX, notices: list[str] | None = None,
                        publishes: bool = False, mirrors: Mapping[str, str] | None = None) -> list[str]:
    """Gate the mirrored twin of every skill this change ships a change to.

    Scoped to what the change SHIPS, like the review and description checks:
    pre-existing drift in a skill this commit does not change must not block it ([740]: an
    unrelated commit was refused over an unstaged skill edit, and over a peer's unpushed commit),
    and the maintainer has ``--mirrors`` for the full sweep. A commit counts the files its own
    selection changes against HEAD (`_commit_changes`); a push the files its commits change since
    origin/master. A commit whose command also ``publishes`` (`command_publishes`) counts both,
    since the push sends the unpushed commits under it as well.

    The marketplace is the side being committed, read at ``stage`` (the index on a commit, HEAD
    on a push); the twin at what its repo committed, or on a commit with ``notices`` given, at a
    matching uncommitted text (`mirror_failures`).
    """

    rc, changed = _shipped_changes(root, stage, publishes)
    if rc:
        return []
    mirrors = MIRRORED_SKILLS if mirrors is None else mirrors
    touched = {m.group(1) for m in (_SKILL_FILE_RX.match(p) for p in changed) if m}
    return mirror_failures(root, touched & set(mirrors), committing="marketplace", stage=stage,
                           notices=notices, mirrors=mirrors)


def _shipped_changes(root: StrPath, stage: Stage, publishes: bool,
                     published: str | None = "origin/master") -> tuple[int, list[str]]:
    """(rc, repo-relative paths) a gated command at ``stage`` ships; rc non-zero when git cannot say.

    A commit counts the files its own selection changes against HEAD (`_commit_changes`); a push
    the files its commits change since ``published``; a commit whose command also ``publishes``
    both, since the push sends the unpushed commits under it as well."""
    changed: list[str] = []
    if _is_commit(stage):
        rc, changed = _commit_changes(root, stage)
        if rc:
            return rc, []
    if publishes or not _is_commit(stage):
        rc, pushed = _pushed_changes(root, published)
        if rc:
            return rc, []
        changed += pushed
    return 0, changed


# ---- the skill decision ledger (`skill_decisions`): a recorded decision holds the skill text ----

#: What the decision check skips when it reads a skill: caches only. The mirror reader skips
#: `.skillwriter/` too, but the ledger lives there.
_DECISION_IGNORED = frozenset({"__pycache__", ".pytest_cache", ".git", ".ruff_cache"})


def _decision_ignored(rel: str) -> bool:
    return bool(_DECISION_IGNORED & set(rel.split("/")))


def _log_decision_refusal(record: Mapping[str, str]) -> None:
    """Append one refusal to the machine-local audit log; a log that cannot be written is
    skipped."""
    try:
        # Imported here as an optional sink: a broken audit module must not break the gate.
        from self_improve_signals import audit_dir  # noqa: PLC0415 - optional sink
        path = audit_dir() / "skill-decision-gate.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
    except Exception:  # noqa: BLE001 - the log serves a later review; it must never block or crash
        pass


def _ledger_lines(data: bytes) -> Iterator[bytes]:
    """Yield the lines of the ledger bytes ``data``, each with its b"\\n", splitting on b"\\n" only.

    The reading `skill_decisions.file_lines` gives a file on disk: bytes, so `parse_entries`
    decodes each line strictly and refuses a non-UTF-8 one by its line number, and a b"\\n" split,
    because str.splitlines also cuts a JSON string at a raw U+2028 and a lenient decode reads a
    non-UTF-8 byte as U+FFFD. A generator, so no second copy of the ledger is held as a list.
    """
    start = 0
    while start < len(data):
        end = data.find(b"\n", start)
        end = len(data) if end < 0 else end + 1
        yield data[start:end]
        start = end


def _append_only_problem(root: StrPath, ledger_rel: str, shipped: bytes, base: str | None,
                         fork_rel: str | None = None) -> str | None:
    """Why ``shipped`` is not the fork point's ledger plus appended lines, or None when it is.

    ``fork_rel`` is where the fork point kept this ledger when its skill was renamed since
    (`_renamed_skills`); by default the ledger's own path."""
    before = _checked_out_bytes(root, base, fork_rel or ledger_rel) if base else None
    if not before:
        return None
    moved = " (moved from %s)" % fork_rel if fork_rel and fork_rel != ledger_rel else ""
    after = _ledger_lines(shipped)
    for number, old in enumerate(_ledger_lines(before), 1):
        new = next(after, None)
        # The line ending is no part of an entry: a last line the fork point left without its b"\n"
        # gets one when the next entry is appended.
        if new is None or new.rstrip(b"\r\n") != old.rstrip(b"\r\n"):
            return ("%s%s is append-only; line %d, present at the fork point, was changed or "
                    "removed. Withdraw an entry with a new void entry instead."
                    % (ledger_rel, moved, number))
    return None


def _stage_renames(root: StrPath, stage: Stage, base: str) -> list[tuple[str, str]]:
    """(old, new) for every path ``stage`` ships moved since ``base``, as git's `-M` pairs them.

    The index on a commit (a `CommitSelection` through its throwaway index, the plain index when
    git cannot build that), HEAD on a push. [] when git cannot say."""
    args = ("diff", "--name-status", "-M")
    if not _is_commit(stage):
        rc, out = _git_paths(root, *args, base, "HEAD")
    else:
        selecting = isinstance(stage, CommitSelection)
        with (_selection_index(root, stage) if selecting else contextlib.nullcontext()) as env:
            rc, out = _git_paths(root, *args, "--cached", base, env=env)
    pairs: list[tuple[str, str]] = []
    at = 0
    while not rc and at < len(out):
        status = out[at][:1]
        if status == "R" and at + 2 < len(out):
            pairs.append((out[at + 1], out[at + 2]))
        at += 3 if status in ("R", "C") else 2
    return pairs


def _renamed_skills(root: StrPath, stage: Stage, base: str | None,
                    names: Sequence[str]) -> dict[str, str]:
    """{new name: old name} for each skill of ``names`` new since ``base`` that a rename made.

    A skill counts as renamed when git pairs its SKILL.md or its ledger (`_stage_renames`) with
    the same file of another skill's dir. Any other file does not count: git pairs an identical
    helper (a copied `scripts/tests/conftest.py`) just as readily, and a deleted skill plus an
    unrelated new one holding that copy read as a rename, judged against a ledger it never had. A
    rename git cannot pair, SKILL.md rewritten past its similarity threshold, reads as a deletion
    plus a new skill, as it does to git. Only asked when a skill of ``names`` has no SKILL.md at
    the fork point, so an edit to existing skills pays one `ls-tree` and no diff.
    """
    if base is None or not names:
        return {}
    mds = {name: "%s/%s/SKILL.md" % (_SKILLS_DIR, name) for name in names}
    _, at_base = _git_paths(root, "ls-tree", "-r", "--name-only", base, "--", *mds.values())
    new = {name for name, md in mds.items() if md not in at_base}
    identity = ("SKILL.md", skill_decisions.LEDGER_REL)
    found: dict[str, str] = {}
    for old, moved in _stage_renames(root, stage, base) if new else ():
        a, b = _SKILL_FILE_RX.match(old), _SKILL_FILE_RX.match(moved)
        if a and b and b.group(1) in new and a.group(1) != b.group(1) \
                and old[a.end():] == moved[b.end():] and old[a.end():] in identity:
            found.setdefault(b.group(1), a.group(1))
    return found


def _decision_message(name: str, finding: skill_decisions.Finding, ledger_rel: str,
                      where: str = "staged with this change") -> str:
    """One refusal line for ``finding``; ``where`` says where the superseding entry must land."""
    if finding.anchor:
        return ("skills/%s: %s\n  The rule's earlier decision is recorded with a reason. If the "
                "change is meant, record why: python3 plugins/bitranox/hooks/skill_decisions.py "
                "add --from-file <entries.json> with an entry whose supersedes names %s, %s."
                % (name, finding.render(), finding.entry_id, where))
    if not finding.entry_id:
        # check_ledger turns a LedgerError into this one finding: the ledger does not parse, so
        # none of its entries was judged.
        return "skills/%s: %s %s; no entry of it can be checked until it parses." % (
            name, ledger_rel, finding.problem)
    return "skills/%s: %s: %s" % (name, ledger_rel, finding.render())


def _judge_skill(root: StrPath, name: str, files: Mapping[str, bytes], base: str | None,
                 log: RefusalLog, fork_name: str | None = None) -> list[str]:
    """The refusals for skill ``name`` as its ``files`` ship; each one is also handed to ``log``.

    ``fork_name`` is the name the skill had at the fork point when a rename made it
    (`_renamed_skills`): the append-only half reads that skill's ledger there."""
    if "SKILL.md" not in files:
        return []                                   # the skill is deleted: its ledger goes with it
    ledger_rel = "%s/%s/%s" % (_SKILLS_DIR, name, skill_decisions.LEDGER_REL)
    fork_rel = "%s/%s/%s" % (_SKILLS_DIR, fork_name or name, skill_decisions.LEDGER_REL)
    ledger = files.get(skill_decisions.LEDGER_REL, b"")
    refusals: list[tuple[str, str, str]] = []       # (entry id, problem, message)
    breach = _append_only_problem(root, ledger_rel, ledger, base, fork_rel)
    if breach:
        refusals.append(("", breach, "skills/%s: %s" % (name, breach)))
    findings = skill_decisions.check_ledger(lambda: _ledger_lines(ledger),
                                            skill_decisions.corpus_text(files))
    for finding in findings:
        refusals.append((finding.entry_id, _finding_problem(finding),
                         _decision_message(name, finding, ledger_rel)))
    for entry_id, problem, _message in refusals:
        log(_refusal_record(name, entry_id, problem))
    return [message for _entry_id, _problem, message in refusals]


def _finding_problem(finding: skill_decisions.Finding) -> str:
    """The audit record's ``problem`` for ``finding``: its problem, then the anchor it lost."""
    return finding.problem + (" %r" % finding.anchor if finding.anchor else "")


def _refusal_record(name: str, entry_id: str, problem: str) -> dict[str, str]:
    """One audit log record for a decision refusal of skill ``name``."""
    return {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "skill": name,
            "entry_id": entry_id, "problem": problem}


#: Every twin decision refusal names this, so the tool-repo gate can label it
#: (`gate_tool_repo_mirror`).
_MARKETPLACE_LEDGER = "the marketplace ledger"


def _twin_decision_failures(name: str, here_dir: Path, twin_files: Mapping[str, bytes],
                            log: RefusalLog | None = None) -> list[str]:
    """The refusals the marketplace skill ``here_dir``'s ledger gives the twin text ``twin_files``.

    The twin is the same skill under its own repo's name, so a decision recorded in the marketplace
    binds its text too; the mirror check alone passes a drop the marketplace holds uncommitted. The
    ledger is read as that check reads the marketplace side (`published_files`): what it published
    or committed, never an uncommitted entry. SKILL.md goes through `normalise_mirror` first, so an
    anchor kept only in text the convention erases (an H1 parenthetical, the `name:` line, the
    self-install blockquote) is gone. No append-only half: a tool-repo change cannot edit the
    ledger.

    The ledger comes from a published ref, so a refusal names that ref when it was last fetched
    over STALE_REF_DAYS ago, as a drift message does (`stale_ref_notes`). ``log``, when given,
    receives one audit record per refusal (`_refusal_record`); the caller decides which reading
    counts, since a gate reads several checkouts and reports one.
    """
    rel = skill_decisions.LEDGER_REL
    ledger = published_files(here_dir, ignore=lambda path: path != rel).get(rel)
    if not ledger or "SKILL.md" not in twin_files:
        return []
    files = dict(twin_files)
    text = files["SKILL.md"].decode("utf-8", errors="replace")
    files["SKILL.md"] = normalise_mirror(text).encode("utf-8")
    shown = "%s %s" % (_MARKETPLACE_LEDGER, here_dir / rel)
    where = "committed to %s, in that checkout, before this change" % shown
    findings = skill_decisions.check_ledger(lambda: _ledger_lines(ledger),
                                            skill_decisions.corpus_text(files))
    notes = "".join("\n  " + note for note in stale_ref_notes([here_dir])) if findings else ""
    if log:
        for finding in findings:
            log(_refusal_record(name, finding.entry_id, _finding_problem(finding)))
    return [_decision_message(name, finding, shown, where) + notes for finding in findings]


def _skills_with_a_ledger(root: Path, names: Iterable[str], base: str | None) -> list[str]:
    """The skills among ``names`` whose ledger exists anywhere a gated command could read it.

    On disk (a commit taking files itself), in the index (a commit), at HEAD (a push) or at the
    fork point (the append-only check). A skill with no ledger in any of them has nothing to judge,
    and skipping it spares reading every file of every skill a large change touches.
    """
    rels = {name: "%s/%s/%s" % (_SKILLS_DIR, name, skill_decisions.LEDGER_REL) for name in names}
    if not rels:
        return []
    found: set[str] = set()
    trees = ["HEAD"] + ([base] if base else [])
    for args in [("ls-files",)] + [("ls-tree", "-r", "--name-only", tree) for tree in trees]:
        _, listed = _git_paths(root, *args, "--", *rels.values())
        found.update(listed)
    return [name for name, rel in rels.items() if rel in found or (root / rel).is_file()]


def check_skill_decisions(root: Path, stage: Stage = STAGE_INDEX, *,
                          log: RefusalLog | None = None) -> list[str]:
    """Refuse a commit or push whose SHIPPED text of a touched skill breaks its decision ledger.

    A refusal is a live rule anchor gone from the skill's Markdown, a ledger line present at the
    fork point changed or removed (the ledger is append-only), or a ledger that does not parse.
    Only the skills this change touches since the merge-base are read, and each at what the
    commit or push ships (`shipped_files` at ``stage``), so another skill's half-done working copy
    never blocks an unrelated commit. The whole shipped skill dir is held at once, the ledger
    included: the same per-skill bound the mirror check already has. ``log`` receives one
    ``{"time", "skill", "entry_id", "problem"}`` record per refusal (default: the audit log,
    `_log_decision_refusal`).

    The candidates are `_shipping_candidates`, as for the review and description checks: a push
    also counts the paths its commits change, so a change committed and then reverted in both the
    index and the working copy is still judged. Whether a skill is deleted is read from what ships
    (no SKILL.md in it), never from the disk. A rename carries the ledger: a skill renamed since
    the fork point (`_renamed_skills`) is judged against its old name's ledger there, or the old
    name would read as deleted and the new one as having no ledger to append to.
    """
    changed = _shipping_candidates(root, stage)
    if not changed:
        return []
    base = _merge_base(root)
    log = log or _log_decision_refusal
    names = sorted({m.group(1) for m in (_SKILL_FILE_RX.match(p) for p in changed) if m})
    renamed = _renamed_skills(root, stage, base, names)
    judged = set(_skills_with_a_ledger(root, names, base)) | set(renamed)
    fails: list[str] = []
    for name in (n for n in names if n in judged):
        files = shipped_files(root / _SKILLS_DIR / name, stage, ignore=_decision_ignored)
        fails += _judge_skill(root, name, files, base, log, renamed.get(name))
    return fails


def check_all_skill_decisions(root: Path) -> list[str]:
    """The CI sweep: every ledger on disk against its skill's files as checked out on disk.

    Both are read from the working tree (`file_lines`, `corpus_from_dir`), not from the index or
    HEAD: in CI that is a clean checkout of the pushed commit, so the two agree there.

    No append-only check here: that half needs a fork point, which `check_skill_decisions` reads.
    `run_checks` runs both in CI; on a push the merge-base is HEAD, so only a pull request (and
    the hook and pre-push gate) gives that half something to diff.
    """
    fails: list[str] = []
    for path in sorted((root / _SKILLS_DIR).glob("*/" + skill_decisions.LEDGER_REL)):
        skill_dir = path.parent.parent
        findings = skill_decisions.check_ledger(lambda p=path: skill_decisions.file_lines(p),
                                                skill_decisions.corpus_from_dir(skill_dir))
        fails += [_decision_message(skill_dir.name, finding, path.relative_to(root).as_posix())
                  for finding in findings]
    return fails


def command_publishes(command: str, tool_name: str | None = None) -> bool:
    """True when a statement in ``command`` is a `git push` or a `gh pr create`.

    Segmented and anchored like `shell_text.is_gated_command`, heredoc bodies dropped, so a push
    named as DATA does not count."""
    stripped = shell_text.strip_heredoc_bodies(command or "")
    for _at, seg in shell_text.iter_segments(stripped, tool_name):
        seg = seg.strip().lstrip("(").strip()
        if (shell_text.is_git_verb(seg, {"push"}, tool_name or "Bash")
                or shell_text.PR_RE.match(seg)):
            return True
    return False


def mirror_stage(command: str, tool_name: str | None = None, cwd: str | None = None) -> Stage:
    """What a gated command ships of the repo it runs in: the index for a commit, else HEAD.

    A command that commits anywhere commits the index first, and any push after it in the same
    command pushes that commit, so one `git commit` statement decides. A push or `gh pr create`
    alone publishes HEAD. Segmented exactly like `shell_text.is_gated_command`, heredoc bodies
    dropped, so a commit named as DATA does not count.

    A commit that takes files from the working tree itself (`-a`, a pathspec, `-i`), or that plain
    `git add` statements before it change, gives a `CommitSelection` instead; its pathspecs resolve
    from the directory the commit runs in, which `cwd` (where the session sits) leads to. Anything
    the text cannot settle gives the index; where that index would not be what the commit ships,
    `chained_commit_refusal` refuses the command instead."""
    stripped = shell_text.strip_heredoc_bodies(command or "")
    for _at, seg in shell_text.iter_segments(stripped, tool_name):
        seg = seg.strip().lstrip("(").strip()
        if shell_text.is_git_verb(seg, {"commit"}, tool_name or "Bash"):
            return _commit_selection(seg, command, tool_name or "Bash", cwd) or STAGE_INDEX
    return STAGE_HEAD


#: `git commit` options whose VALUE is the next token when it is not attached.
_COMMIT_VALUE_OPTS = frozenset({
    "-m", "--message", "-F", "--file", "-C", "--reuse-message", "-c", "--reedit-message",
    "-t", "--template", "--author", "--date", "--trailer", "--cleanup", "--fixup", "--squash"})
#: `git commit` options that take no value, or only an ATTACHED one (`-uno`, `--gpg-sign=<key>`).
_COMMIT_FLAG_OPTS = frozenset({
    "-a", "--all", "-o", "--only", "-i", "--include", "-q", "--quiet", "-v", "--verbose",
    "-s", "--signoff", "--no-signoff", "-n", "--no-verify", "--verify", "-e", "--edit",
    "--no-edit", "--amend", "--no-post-rewrite", "--allow-empty", "--allow-empty-message",
    "--reset-author", "--dry-run", "--short", "--branch", "--porcelain", "--long", "-z", "--null",
    "--status", "--no-status", "-u", "--untracked-files", "-S", "--gpg-sign", "--no-gpg-sign"})
_COMMIT_SHORT_VALUE = frozenset("mFCct")
_COMMIT_SHORT_ATTACHED = frozenset("uS")               # optional value, attached only
_COMMIT_SHORT_FLAGS = frozenset("aoiqvsnez")


#: Characters that let the shell rewrite or cut a word (globs, braces, comments, redirects, pipes,
#: expansions, history, escapes). A statement holding any of them anywhere - even inside a quoted
#: message - is read on the index: after tokenizing, a quoted `'*.md'` (git's own glob) and an
#: unquoted `*.md` (expanded by the shell first) look the same.
_SHELL_REWRITES = frozenset("*?[]{}#<>|&;$`\\~!@")


def _commit_selection(segment: str, command: str, tool: str, cwd: str | None) -> CommitSelection | None:
    """The `CommitSelection` of one `git commit` statement, or None for the plain index commit.

    Only the plainest shape is read, because every other one was shown to make the reading differ
    from what git commits (adversarial review, 2026-10-24): a Bash statement `git [-C <dir>] commit
    <options> [--] <paths>` with no leading assignment or launcher, no other global option (`git
    --icase-pathspecs` and `GIT_*_PATHSPECS=` change pathspec matching), no character the shell
    rewrites (`_SHELL_REWRITES`), and the only `git commit` in the command (a second one commits
    the index). Before it, `_commit_prelude` allows `cd <absolute dir>`, plain `git add`
    statements (replayed as ``staged_first``) and git statements that change neither index nor
    files; a commit taking files from disk also allows nothing else. Also None for
    `-p`/`--interactive`, `--pathspec-from-file`, an option this reader does not know, `-a` with
    paths (git refuses it), a `..` in a `-C` or `cd` path, or no readable directory.

    None is the index reading, which is LAXER than the truth wherever a statement before the
    commit changes what it ships: `chained_commit_refusal` refuses exactly those commands, so the
    hook never judges them on the index."""
    if tool != "Bash":
        return None
    resolved = _assignments_resolved(command)
    prelude = _commit_prelude(command, tool, cwd)
    if prelude is None or prelude.refusal is not None or _commit_count(resolved, tool) != 1:
        return None
    # The prelude's copy of the statement carries the command's literal variables expanded.
    segment = _without_output_redirections(prelude.commit or segment)
    rewrites = any(c in _SHELL_REWRITES for c in segment)
    if rewrites and not prelude.adds:
        return None
    try:
        tokens = shell_text.split_for_tool(segment, tool)
    except ValueError:
        return None
    operands = _plain_commit_operands(tokens)
    parsed = None if operands is None else _parse_commit_operands(operands)
    if parsed is None:
        return None
    flags, pathspecs = parsed
    where = _commit_dir(resolved, cwd, tool)
    if where is None or ("a" in flags and pathspecs):
        return None
    if not ("a" in flags or pathspecs):
        # A quoted message may hold a character the shell rewrites; with no pathspec and no `-a`
        # this commit takes the index whatever the message says.
        return CommitSelection("index", (), where, prelude.adds) if prelude.adds else None
    if rewrites or not prelude.only_cd_and_add:
        return None
    if "a" in flags:
        return CommitSelection("all", (), where, prelude.adds)
    return CommitSelection("include" if "i" in flags else "only", pathspecs, where, prelude.adds)


# An OUTPUT redirection on the commit statement (`> log`, `>> $S/log`, `2>&1`, `&> log`): it moves
# git's messages, never what git commits. Matched on the statement with quoted text masked, so a
# `>` inside a quoted message is left alone (and still sends the statement to the index reading).
_OUTPUT_REDIRECTION = lazy_re(r"(?<!\S)(?:\d*>&\d+-?|(?:\d*|&)>>?[ \t]*[^\s;&|<>()]+)")


def _without_output_redirections(segment: str) -> str:
    """``segment`` with its output redirections cut out, so they neither read as pathspecs nor
    send it to the index reading. Measured 2026-10-29: `git commit -q -F msg <paths> > log 2>&1`
    was judged on the index, which still held the OLD SKILL.md the commit was about to replace,
    and refused as DRIFT a commit whose `git add` + plain form passed. An input redirection stays."""
    masked = shell_text.mask_data_regions(segment, tool_name="Bash")
    spans = [m.span() for m in _OUTPUT_REDIRECTION.finditer(masked)]
    for start, end in reversed(spans):
        segment = segment[:start] + segment[end:]
    return segment


_ASSIGNMENT_WORD = lazy_re(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)\Z", re.DOTALL)
_CD_VARIABLE = lazy_re(r"\A\s*cd\s+(?:\$([A-Za-z_]\w*)|\$\{([A-Za-z_]\w*)\}|\"\$([A-Za-z_]\w*)\""
                       r"|\"\$\{([A-Za-z_]\w*)\}\")\s*\Z")


def _assignments_resolved(command: str) -> str:
    """``command`` with plain literal assignments before its commit folded into the `cd` that reads them.

    `B=/abs; cd $B && git commit ...` names its directory as surely as `cd /abs && ...`, and is the
    common shape. Only a statement that is ONE `NAME=value` word with no character the shell
    rewrites, NAME not `GIT_*` (a `GIT_*` shell variable is not exported, but reading one as
    harmless is the kind of guess the plain reading refuses), is folded; anything else is kept as
    written, so `_commit_prelude` still counts it as a statement it cannot read past."""
    pieces: list[tuple[str, str]] = []
    known: dict[str, str] = {}
    previous, commit_seen = 0, False
    text = shell_text.strip_heredoc_bodies(command or "")
    for at, segment in shell_text.iter_segments(text, "Bash"):
        separator, previous = text[previous:at], at + len(segment)
        if not commit_seen and shell_text.is_git_verb(segment.strip().lstrip("(").strip(),
                                                      {"commit"}, "Bash"):
            commit_seen = True
        if not commit_seen:
            literal = _literal_assignment(segment)
            if literal is not None:
                known[literal[0]] = literal[1]
                continue
            used = _CD_VARIABLE.match(segment)
            name = next((g for g in used.groups() if g), None) if used else None
            if name in known:
                segment = " cd " + shlex.quote(known[name])
        pieces.append((separator if pieces else "", segment))
    return "".join(separator + segment for separator, segment in pieces)


def _literal_assignment(segment: str) -> tuple[str, str] | None:
    """(NAME, value) when ``segment`` is one plain `NAME=value` word, else None."""
    if any(c in _SHELL_REWRITES for c in segment):
        return None
    try:
        tokens = shell_text.split_for_tool(segment, "Bash")
    except ValueError:
        return None
    match = _ASSIGNMENT_WORD.match(tokens[0]) if len(tokens) == 1 else None
    if match is None or match.group(1).upper().startswith("GIT_"):
        return None
    return match.group(1), match.group(2)


def _commit_count(command: str, tool: str) -> int:
    """How many `git commit` statements ``command`` holds, heredoc bodies dropped."""
    return sum(1 for _at, seg in shell_text.iter_segments(
        shell_text.strip_heredoc_bodies(command or ""), tool)
        if shell_text.is_git_verb(seg.strip().lstrip("(").strip(), {"commit"}, tool))


#: git verbs that change the index or the files a later commit takes. Before a commit, every one
#: but a plain `git add` (which the gate replays) gives a refusal.
_INDEX_CHANGING_VERBS = frozenset({
    "add", "rm", "mv", "restore", "reset", "update-index", "apply", "checkout", "switch", "stash",
    "read-tree", "merge", "pull", "rebase", "cherry-pick", "revert", "am", "clean",
    "checkout-index", "sparse-checkout"})
#: `git add` options the replay reproduces as written: none asks a question, opens an editor or
#: reads a pathspec file. `--chmod=` is accepted by its prefix.
_ADD_FLAG_OPTS = frozenset({
    "-A", "--all", "--no-all", "-u", "--update", "-f", "--force", "-N", "--intent-to-add", "-v",
    "--verbose", "-n", "--dry-run", "--ignore-removal", "--no-ignore-removal", "--renormalize",
    "--ignore-errors", "--ignore-missing", "--sparse"})
_ADD_SHORT_FLAGS = frozenset("AufNvn")


@dataclass(frozen=True, slots=True)
class Prelude:
    """What runs before a command's first `git commit`, as far as what the commit ships goes.

    ``adds`` are the plain `git add` statements, in order. ``only_cd_and_add`` is False once any
    statement but `cd <absolute dir>`, a plain add or a git statement that changes neither index
    nor files ran (`make test`, `sed -i`). ``first_other`` is the first such statement.
    ``refusal`` is set when the gate cannot replay what runs before the commit. ``commit`` is the
    commit statement itself, with the same literal variables expanded."""

    adds: tuple[AddStep, ...]
    only_cd_and_add: bool
    first_other: str
    refusal: str | None
    commit: str = ""


def _prelude_refusal(statement: str, why: str) -> str:
    """The refusal for ``statement`` before a commit, naming the route that works."""
    return ("repo-gate: this command runs `%s` before its `git commit`, and %s. The gate reads what "
            "a commit ships before any statement of the command runs, so it cannot see what that "
            "statement changes: run `%s` in its own call first, then commit."
            % (statement, why, statement))


def _commit_prelude(command: str, tool: str, cwd: str | None) -> Prelude | None:
    """Read the statements before ``command``'s first `git commit`; None when it has none.

    The hook reads the disk BEFORE any statement runs, so a statement ahead of the commit that
    writes a file (`git restore`, `cp`, `sed -i`, a formatter) or changes how git matches a pathspec
    (`export GIT_ICASE_PATHSPECS=1`) makes the reading differ from what git commits. Measured by
    adversarial review, 2026-10-24. A plain `git add` is replayed instead (`_plain_add`), since
    git can stage it again in a throwaway index; any other statement that changes the index, and
    any statement at all before an add, is a refusal. Statements after the commit run after it
    and do not matter. None for a non-Bash tool or an unknown cwd: no reading, no refusal."""
    if tool != "Bash" or cwd is None:
        return None
    text = shell_text.strip_heredoc_bodies(command or "")
    # A command with no commit has no prelude. Without this check a `git merge --ff-only` after a
    # `git push` (gated because it pushes) was refused as running "before its `git commit`".
    if _commit_count(command or "", tool) == 0:      # it strips the heredoc bodies itself
        return None
    here, adds, first_other = cwd, [], ""
    known: dict[str, str] = {}
    for _at, raw in shell_text.iter_segments(text, tool):
        whole = _expand_known(raw.strip(), known)
        literal = _literal_assignment(whole)         # `S=$P/skills` once P is known
        if literal is not None:
            known[literal[0]] = literal[1]
            continue
        seg = whole.lstrip("(").strip()
        if not seg:
            continue
        if shell_text.is_git_verb(seg, {"commit"}, tool):
            return Prelude(tuple(adds), not first_other, first_other, None, seg)
        if _is_plain_cd(whole):
            landing = shell_text.resolve_path(shell_text.split_for_tool(whole, tool)[1], here, tool)
            if landing is not None:
                here = os.path.normpath(landing)
                continue
            first_other = first_other or seg         # a Git Bash mount: where it lands is unknown
            continue
        if shell_text.is_git_verb(seg, {"add"}, tool):
            refusal = _add_refusal(seg, here, first_other, adds)
            if refusal is not None:
                return Prelude(tuple(adds), False, first_other or seg, refusal)
            continue
        if shell_text.is_git_verb(seg, _INDEX_CHANGING_VERBS, tool):
            why = "that changes the index or the files the commit takes"
            return Prelude(tuple(adds), False, seg, _prelude_refusal(seg, why))
        if not _is_git_statement(seg) and not _is_read_only(whole, here):
            first_other = first_other or seg
    return None


#: Programs that write no file themselves; their output redirections are judged separately.
#: Measured over a week of real bitranox-skills commits: before this list, 47 of 65 refusals came
#: from such statements (a `printf` writing the commit message to a temp file, a `grep` check).
_READ_ONLY_PROGRAMS = frozenset({
    "grep", "egrep", "fgrep", "wc", "head", "tail", "cat", "echo", "printf", "test", "[", "true",
    "false", "ls", "pwd", "date", "sort", "uniq", "cut", "tr", "diff", "cmp", "stat",
    "mkdir"})                                        # git tracks no directory, only files


def _is_read_only(segment: str, here: str) -> bool:
    """True when ``segment`` runs a `_READ_ONLY_PROGRAMS` program with no expansion, and every
    output redirection targets /dev/null or a path (resolved from ``here``) outside the
    repository ``here`` lies in. A `$`, a backquote or a `(` outside quotes can expand into anything, so it is not."""
    masked = shell_text.mask_data_regions(segment, tool_name="Bash")
    if any(c in masked for c in "$`("):
        return False
    try:
        tokens = shell_text.split_for_tool(_without_output_redirections(segment), "Bash")
    except ValueError:
        return False
    while tokens and (prefix := _ASSIGNMENT_WORD.match(tokens[0])) is not None:
        if prefix.group(1).upper().startswith("GIT_"):
            return False                             # changes what git reads or matches
        tokens = tokens[1:]                          # `LC_ALL=C grep ...`: the program is grep
    if not tokens or shell_text.basename_for_tool(tokens[0], "Bash") not in _READ_ONLY_PROGRAMS:
        return False
    top: str | None = None
    for match in _OUTPUT_REDIRECTION.finditer(masked):
        text = segment[match.start():match.end()].strip()
        if re.fullmatch(r"\d*>&\d+-?", text):
            continue                                 # `2>&1` moves a stream, writes no file
        try:
            target = shlex.split(re.sub(r"\A(?:\d*|&)>>?[ \t]*", "", text))[0]
        except (ValueError, IndexError):
            return False
        if target == "/dev/null":
            continue
        landing = shell_text.resolve_path(target, here, "Bash")
        if landing is None:
            return False                             # a Git Bash mount whose landing is unknown
        if top is None:
            rc, out, _ = _git(here, "rev-parse", "--show-toplevel")
            top = "" if rc else os.path.normcase(out.strip())
        if top and os.path.normcase(os.path.normpath(landing)).startswith(top + os.sep):
            return False
    return True


_VARIABLE_REF = lazy_re(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))")


def _expand_known(segment: str, known: dict[str, str]) -> str:
    """``segment`` with each `$NAME` / `${NAME}` of a ``known`` literal replaced by its value.

    The values come from plain `NAME=value` statements earlier in the command
    (`_literal_assignment`: no character the shell rewrites, never `GIT_*`), so textual
    replacement splits words exactly as the shell's expansion does. A reference inside single
    quotes is left alone, as the shell leaves it. A name the segment also uses as a bare word
    (`read H`, `for H in`) is forgotten first: its value from then on is not the literal one."""
    try:
        words = set(shell_text.split_for_tool(segment, "Bash"))
    except ValueError:
        words = set()
    for name in words & known.keys():
        del known[name]
    out, quote, at = [], "", 0
    while at < len(segment):
        char = segment[at]
        if char in "'\"" and quote in ("", char) and not (quote == '"' and char == "'"):
            quote = "" if quote == char else char
        elif char == "$" and quote != "'":
            match = _VARIABLE_REF.match(segment, at)
            name = match and (match.group(1) or match.group(2))
            if match and name in known:
                out.append(known[name])
                at = match.end()
                continue
        out.append(char)
        at += 1
    return "".join(out)


def _add_refusal(segment: str, here: str, first_other: str, adds: list[AddStep]) -> str | None:
    """Append ``segment``'s `AddStep` to ``adds``; the refusal when the gate cannot replay it."""
    if first_other:
        why = "that can change the files the `git add` after it stages"
        return _prelude_refusal(first_other, why)
    step = _plain_add(segment, here)
    if step is None:
        why = ("the gate cannot replay that `git add` (an interactive option, a pathspec file, an "
               "option it does not know, or a character the shell rewrites)")
        return _prelude_refusal(segment, why)
    adds.append(step)
    return None


def _is_git_statement(segment: str) -> bool:
    """True when ``segment`` runs git itself (`git status`, `git -C d log`)."""
    try:
        tokens = shell_text.split_for_tool(segment, "Bash")
    except ValueError:
        return False
    return bool(tokens) and shell_text.basename_for_tool(tokens[0], "Bash") == "git"


def _plain_add(segment: str, here: str) -> AddStep | None:
    """The `AddStep` of a `git [-C <dir>]... add <options> [--] <paths>` statement run from
    ``here``, or None for any shape the replay would not reproduce: a character the shell rewrites
    (an unquoted glob is expanded by the shell, a quoted one by git), a leading assignment or
    launcher, a `..` in a `-C` path, or an option outside `_ADD_FLAG_OPTS`."""
    segment = _without_output_redirections(segment)
    if any(c in _SHELL_REWRITES for c in segment):
        return None
    try:
        tokens = shell_text.split_for_tool(segment, "Bash")
    except ValueError:
        return None
    if not tokens or shell_text.basename_for_tool(tokens[0], "Bash") != "git":
        return None
    at, where = 1, here
    while at + 1 < len(tokens) and tokens[at] == "-C":
        if _climbs(tokens[at + 1]):
            return None
        landing = shell_text.resolve_path(tokens[at + 1], where, "Bash")
        if landing is None:
            return None
        where = os.path.normpath(landing)
        at += 2
    if at >= len(tokens) or tokens[at] != "add":
        return None
    operands = tuple(str(t) for t in tokens[at + 1:])
    return AddStep(where, operands) if _add_options_known(operands) else None


def _add_options_known(operands: Sequence[str]) -> bool:
    """True when every option before `--` among ``operands`` is one the replay reproduces."""
    for token in operands:
        if token == "--":
            return True
        if token.startswith("--"):
            if token not in _ADD_FLAG_OPTS and not token.startswith("--chmod="):
                return False
        elif token.startswith("-") and token != "-":
            if not all(letter in _ADD_SHORT_FLAGS for letter in token[1:]):
                return False
    return True


def chained_commit_refusal(command: str, tool: str | None, cwd: str | None) -> str | None:
    """Why the hook must refuse ``command`` instead of judging its commit, or None.

    The hook judges a commit before any statement of its command runs. A plain `git add` before
    the commit is replayed (`CommitSelection.staged_first`); a refusal is the answer when the
    gate cannot know what the commit will ship: a git statement before it that changes the index
    (`git rm`, `git restore --staged`, an interactive add), any statement before a `git add`, any
    statement but a cd or a plain add before a commit that takes files from disk (`-a`, paths),
    and a commit after a `git add` whose own statement the gate cannot read. A plain commit after
    a statement that is not git (`make test && git commit`) still takes the index and is judged on
    it."""
    tool = tool or "Bash"
    prelude = _commit_prelude(command, tool, cwd)
    if prelude is None:
        return None
    if prelude.refusal is not None:
        return prelude.refusal
    segment = prelude.commit
    if prelude.adds and _commit_selection(segment, command, tool, cwd) is None:
        why = "the gate cannot read this commit's statement well enough to replay the add before it"
        return _prelude_refusal(_shown(prelude.adds), why)
    if not prelude.only_cd_and_add and _commit_takes_from_disk(segment):
        why = "that can change the files this commit takes from disk"
        return _prelude_refusal(prelude.first_other, why)
    return None


def _shown(adds: Sequence[AddStep]) -> str:
    """The `git add` statements of ``adds`` as one line, for a refusal."""
    return " && ".join("git add " + shlex.join(step.operands) for step in adds)


def _commit_takes_from_disk(segment: str) -> bool:
    """True when the commit statement ``segment`` names paths or `-a` (as far as its words show)."""
    try:
        tokens = shell_text.split_for_tool(_without_output_redirections(segment), "Bash")
    except ValueError:
        return False
    operands = _plain_commit_operands(tokens)
    parsed = None if operands is None else _parse_commit_operands(operands)
    return parsed is not None and ("a" in parsed[0] or bool(parsed[1]))


def _is_plain_cd(segment: str) -> bool:
    """`cd <absolute path>` with no shell rewriting and no `..`, so the text names where it lands."""
    if any(c in _SHELL_REWRITES for c in segment):
        return False
    try:
        tokens = shell_text.split_for_tool(segment, "Bash")
    except ValueError:
        return False
    return (len(tokens) == 2 and tokens[0] == "cd" and shell_text.is_rooted(tokens[1])
            and not _climbs(tokens[1]))


def _climbs(path: str) -> bool:
    """True for a path with a `..` component: git chdir()s physically, so `-C link/..` lands in the
    parent of the link's TARGET while the text names the link's parent."""
    return ".." in path.replace("\\", "/").split("/")


def _plain_commit_operands(tokens: Sequence[str]) -> Sequence[str] | None:
    """The operands of `git [-C <dir>]... commit ...`, or None for any other prefix."""
    if not tokens or shell_text.basename_for_tool(tokens[0], "Bash") != "git":
        return None
    at = 1
    while at + 1 < len(tokens) and tokens[at] == "-C":
        if _climbs(tokens[at + 1]):
            return None
        at += 2
    if at >= len(tokens) or tokens[at] != "commit":
        return None
    return tokens[at + 1:]


def _commit_dir(command: str, cwd: str | None, tool: str) -> str | None:
    if cwd is None:
        return None
    return shell_text.git_verb_dir(command, cwd, {"commit"}, tool)


def _parse_commit_operands(operands: Sequence[str]) -> tuple[set[str], list[str]] | None:
    """({'a', 'i', ...} selection flags seen, pathspecs) of `git commit`'s operands, or None if unknowable."""
    flags: set[str] = set()
    pathspecs: list[str] = []
    at = 0
    while at < len(operands):
        token = operands[at]
        at += 1
        if token == "--":
            pathspecs.extend(operands[at:])
            break
        if not token.startswith("-") or token == "-":
            pathspecs.append(token)
            continue
        if token.startswith("--"):
            name, attached = token.partition("=")[0], "=" in token
            if name in ("--all", "--include", "--only"):
                flags.add(name[2])
            elif name in _COMMIT_VALUE_OPTS:
                at += 0 if attached else 1
            elif name not in _COMMIT_FLAG_OPTS:
                return None                          # -p's long forms, --pathspec-from-file, unknown
            continue
        skip = _parse_short_cluster(token[1:], flags)
        if skip is None:
            return None
        at += skip
    return flags, pathspecs


def _parse_short_cluster(cluster: str, flags: set[str]) -> int | None:
    """Read one `-abc` cluster into ``flags``; the count of following tokens it consumes, or None."""
    for index, letter in enumerate(cluster):
        rest = cluster[index + 1:]
        if letter in _COMMIT_SHORT_VALUE:
            return 0 if rest else 1
        if letter in _COMMIT_SHORT_ATTACHED:
            return 0
        if letter not in _COMMIT_SHORT_FLAGS:
            return None                              # -p, or a letter this reader does not know
        flags.add(letter)
    return 0


#: `git push` options that take their VALUE as the next token.
_PUSH_VALUE_OPTS = frozenset({"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
#: `git push` options that send branches whatever the refspecs say.
_PUSH_BRANCH_OPTS = frozenset({"--all", "--branches", "--mirror", "--follow-tags"})


def _is_tag_ref(repo: StrPath, name: str) -> bool:
    """True when `name` resolves in `repo` as a tag and NOT as a branch (ambiguous is not a tag)."""
    if name.startswith("refs/tags/"):
        return True
    if not name or name.startswith("refs/"):
        return False

    def exists(ref: str) -> bool:
        return subprocess.run(["git", "-C", str(repo), "show-ref", "--verify", "--quiet", ref],
                              capture_output=True).returncode == 0
    return exists("refs/tags/" + name) and not exists("refs/heads/" + name)


def _push_sends_only_tags(operands: Sequence[str], repo: StrPath) -> bool:
    """True when one `git push` statement's operands can send nothing but tags.

    The shell's redirections are dropped first: `2>&1` or `> push.log` is not a refspec ([880])."""
    operands = shell_text.drop_redirections(operands)
    positional: list[str] = []
    tags_flag, i = False, 0
    while i < len(operands):
        tok = operands[i]
        if tok in _PUSH_VALUE_OPTS:
            i += 2
            continue
        if tok in _PUSH_BRANCH_OPTS:
            return False
        if tok == "--tags":
            tags_flag = True
        elif not tok.startswith("-"):
            positional.append(tok)
        i += 1
    refspecs = positional[1:]                     # the first positional is the remote
    if not refspecs:
        return tags_flag                          # a bare push sends the current branch
    for spec in refspecs:
        src, _, dst = spec.lstrip("+").partition(":")
        if dst and not _is_tag_ref(repo, dst):
            return False
        if src and not _is_tag_ref(repo, src):
            return False
    return True


def pushes_only_tags(command: str, repo: StrPath, tool_name: str | None = None) -> bool:
    """True when every gated statement in `command` is a `git push` that can send only tags.

    A tag ships no SKILL.md to installers - a marketplace serves its default branch - so the
    mirror gate has nothing to protect on such a push. Gating it anyway deadlocks a tool repo's
    release: its SKILL.md floors may not name a version PyPI does not serve yet, the tag push is
    what publishes that version, and the twin cannot be synced before it.

    Fails closed: a commit or `gh pr create` anywhere, a refspec that names a branch, resolves to
    nothing, or is both a tag and a branch, and any push option that sends branches, all answer
    False, so the ordinary gate still runs. A name is resolved in `repo`, the repository the
    command lands in; a name the tokenizer mangled resolves to nothing and therefore stays gated.
    """
    found_push = False
    stripped = shell_text.strip_heredoc_bodies(command or "")
    for _at, seg in shell_text.iter_segments(stripped, tool_name):
        seg = seg.strip().lstrip("(").strip()
        if (shell_text.PR_RE.match(seg)
                or shell_text.is_git_verb(seg, {"commit"}, tool_name or "Bash")):
            return False
        operands = shell_text.git_verb_operands(shell_text.argv_for_match(seg, tool_name or "Bash"),
                                                    {"push"}, tool_name or "Bash")
        if operands is None:
            continue
        if not _push_sends_only_tags(operands, repo):
            return False
        found_push = True
    return found_push


def _marketplace_checkout(public: Path) -> Path:
    """The marketplace checkout a mirror is compared against: the one being run from, if any.

    Measured 2026-09-27: run from a worktree on origin/master while the main checkout sat 194
    commits behind, --mirror-of compared the twin against the MAIN checkout and reported DRIFT whose
    '-' lines were the new text, while --mirrors from the same worktree said in sync. The main
    checkout under `public/KI/` stays the answer for a caller not standing in a marketplace checkout
    at all, such as a tool repo's release pipeline. A checkout outside `public` is not preferred:
    the twin lives in that tree, so the comparison must too.
    """
    here = repo_root()
    if here is not None and is_bitranox_skills(here) and here.resolve().is_relative_to(public.resolve()):
        return here
    return public / "KI" / "bitranox-skills"


def _other_marketplace_checkouts(marketplace: StrPath) -> list[Path]:
    """Every other checkout of the marketplace repository at `marketplace`: its main checkout and
    each linked worktree, as `git worktree list` names them, that holds the skills tree.

    A tool-repo commit is judged against these too (`gate_tool_repo_mirror`): the marketplace side
    of a coordinated edit is often made in a linked worktree, and reading only the checkout the
    session stands in, or the main one, refused the tool-repo commit while the worktree's push was
    refused for the tool repo not having committed - neither side could move. Measured 2026-10-20.
    """
    _top, main = _checkouts(marketplace)
    rc, out, _ = _git(main, "worktree", "list", "--porcelain", "-z")
    if rc:
        return []
    seen = {Path(marketplace).resolve()}
    found: list[Path] = []
    for field in out.split("\0"):
        if not field.startswith("worktree "):
            continue
        path = Path(field[len("worktree "):]).resolve()
        if path not in seen and (path / "plugins" / "bitranox" / "skills").is_dir():
            seen.add(path)
            found.append(path)
    return found


def _checkouts(directory: StrPath) -> tuple[Path, Path]:
    """(top level of the worktree holding `directory`, main checkout of its repository).

    A linked worktree (`git worktree add`, such as `.claude/worktrees/<name>`) is the same repository
    as its main checkout at another path. Its common git dir is `<main>/.git`; a bare repository or
    a separate git dir has no such parent, and then the worktree is its own answer. Outside git,
    `directory` is both.
    """
    directory = Path(directory).resolve()
    rc, out, _ = _git(directory, "rev-parse", "--show-toplevel", "--git-common-dir")
    lines = out.splitlines()
    if rc or len(lines) != 2:
        return directory, directory
    top, common = Path(lines[0]).resolve(), Path(lines[1])
    if not common.is_absolute():
        common = directory / common  # git prints a relative common dir relative to the cwd
    common = common.resolve()
    return top, (common.parent if common.name == ".git" else top)


def _tool_repo_twins(tool_repo: StrPath,
                     mirrors: Mapping[str, str] | None = None) -> tuple[Path | None, dict[str, Path]]:
    """(public tree, {skill name: twin dir as checked out here}) for the tool repo at `tool_repo`.

    MIRRORED_SKILLS names a twin by its path in the MAIN checkout, so ownership is decided there, and
    the twin is then read at the same place in the worktree being worked in: committed from a linked
    worktree, that worktree's text is what ships. Measured 2026-10-12: keyed on the worktree's own
    path, a commit in `.claude/worktrees/<name>` owned no mirrored skill, so the commit gate was
    silent and `--mirror-of` passed while the pair had drifted. `tool_repo` below its top level
    keeps only the twins beneath it, as before. The tree is found from the main checkout, so a
    worktree placed outside `public/` still finds it. (None, {}) when there is no tree. ``mirrors``
    is the pair table, `MIRRORED_SKILLS` unless a caller passes another.
    """
    here = Path(tool_repo).resolve()
    top, main = _checkouts(here)
    public = _public_tree(main / "x")  # _public_tree looks at parents, so descend one
    if public is None:
        return None, {}
    scope = main / here.relative_to(top) if here.is_relative_to(top) else main
    twins: dict[str, Path] = {}
    for name, rel in (MIRRORED_SKILLS if mirrors is None else mirrors).items():
        twin = (public / rel).resolve()
        if twin.is_relative_to(scope):
            twins[name] = top / twin.relative_to(main)
    return public, twins


def audit_mirror_of(tool_repo: StrPath, mirrors: Mapping[str, str] | None = None) -> int:
    """Print the state of the mirrored pair belonging to one tool repo.

    The counterpart to ``--mirrors`` for the other side of the mirror: a release pipeline
    running inside a tool repo asks only about ITS pair, because another repo's drift is
    not a reason to block this release. Returns 1 if that pair has drifted, else 0, and
    says so and returns 0 when there is nothing to compare - the repo ships no mirrored
    skill, or this machine has no marketplace checkout - so it is safe to run everywhere.
    """

    mirrors = MIRRORED_SKILLS if mirrors is None else mirrors
    tool = Path(tool_repo).resolve()
    public, twins = _tool_repo_twins(tool, mirrors)
    if public is None:
        print("mirror check: no public/ tree above %s - nothing to compare" % tool)
        return 0
    marketplace = _marketplace_checkout(public)
    if not (marketplace / "plugins" / "bitranox" / "skills").is_dir():
        print("mirror check: no bitranox-skills checkout at %s - nothing to compare" % marketplace)
        return 0
    mine = sorted(twins)
    if not mine:
        print("mirror check: %s ships no skill mirrored in bitranox-skills" % tool.name)
        return 0
    fails = mirror_failures(marketplace, set(mine), twins=twins, mirrors=mirrors)
    for name in mine:
        print("%-8s%-34s %s" % ("DRIFT" if any(name in f for f in fails) else "in sync", name, mirrors[name]))
    for note in stale_ref_notes([marketplace, tool]):
        print(note)
    for failure in fails:
        print("\n" + failure)
    return 1 if fails else 0


def audit_mirrors(root: Path, mirrors: Mapping[str, str] | None = None) -> int:
    """Print the state of every mirrored pair. Returns the number of findings.

    A finding is a drifted pair or a twin MIRRORED_SKILLS does not list: unlisted, that pair is
    never compared by any gate, so it is as much a defect as drift and counts toward the exit."""

    mirrors = MIRRORED_SKILLS if mirrors is None else mirrors
    public = _marketplace_public(root)
    if public is None:
        print("no public/ tree above %s - nothing to compare" % root)
        return 0
    drifted = 0
    for note in stale_ref_notes([root]):
        print(note)
    for name in sorted(mirrors):
        relative = mirrors[name]
        twin = public / relative / "SKILL.md"
        if not twin.exists():
            print("SKIP    %-34s twin not checked out: %s" % (name, relative))
            continue
        notices: list[str] = []
        fails = mirror_failures(root, {name}, notices=notices, mirrors=mirrors)
        if fails:
            drifted += 1
            print("DRIFT   %-34s %s" % (name, relative))
            closest = re.search(r"; against its closest checkout (.+?), at its \w+ text", fails[0])
            if closest:
                print("        closest checkout: " + closest.group(1))
            print("        " + fails[0].split("First lines:\n")[-1].strip()[:400])
        else:
            print("in sync %-34s %s" % (name, relative))
            for note in notices:
                print("        " + note)
        for note in stale_ref_notes([twin.parent]):
            print("        " + note)
    unlisted = unlisted_mirrors(root, public, mirrors)
    for pair in unlisted:
        print("UNLISTED %-33s %s" % pair)
    print("\n%d of %d mirrored pairs have drifted." % (drifted, len(mirrors)))
    if unlisted:
        print("%d twin%s not listed in MIRRORED_SKILLS - add %s so the gates compare %s."
              % (len(unlisted), " is" if len(unlisted) == 1 else "s are",
                 "it" if len(unlisted) == 1 else "them", "it" if len(unlisted) == 1 else "them"))
    return drifted + len(unlisted)


def _description(path: Path) -> str:
    """Return a SKILL.md's description collapsed to one line, "" when it has none.

    The same reader as the CSO lint and the builders (`hc.frontmatter_description`), so a twin is
    matched on the description those ship rather than on a looser first-line guess."""
    return hc.frontmatter_description(path) or ""


def _in_main_checkout(path: Path, public: Path) -> Path | None:
    """`path` mapped into the main checkout when it lies in a linked worktree, else None.

    A peer's `git worktree add` beside a listed tool repo carries the same skill, and is the
    same twin checked out a second time, not an unlisted one. A linked worktree's root holds a
    `.git` FILE reading `gitdir: <main>/.git/worktrees/<name>` (relative to that root under
    worktree.useRelativePaths); a clone holds a `.git` directory and stays its own repo.
    """
    for root in [path, *path.parents]:
        if root == public or public not in root.parents:
            return None
        marker = root / ".git"
        if marker.is_dir():
            return None
        if not marker.is_file():
            continue
        try:
            text = marker.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if not text.startswith("gitdir:"):
            return None
        gitdir = (root / text[len("gitdir:"):].strip()).resolve()
        if gitdir.parent.name != "worktrees" or gitdir.parent.parent.name != ".git":
            return None
        return (gitdir.parent.parent.parent / path.relative_to(root)).resolve()
    return None


def unlisted_mirrors(root: StrPath, public: Path,
                     mirrors: Mapping[str, str] | None = None) -> list[tuple[str, str]]:
    """Return (marketplace skill, repo path) pairs that look mirrored but are not listed.

    A skill and its twin keep the same description by convention, so an exact match on
    that line is a reliable tell. The manifest is hand-maintained and a missing entry is
    invisible - it simply stops checking that pair - which is how
    coding-python-layered-config went unchecked until a scan found it.
    """
    listed = {(public / rel).resolve() for rel in (MIRRORED_SKILLS if mirrors is None else mirrors).values()}
    catalog: dict[str, str] = {}
    for skill in sorted((Path(root) / "plugins" / "bitranox" / "skills").glob("*/SKILL.md")):
        description = _description(skill)
        if description:
            catalog.setdefault(description, skill.parent.name)

    found: list[tuple[str, str]] = []
    for pattern in ("*/*/skills/*/SKILL.md", "*/*/*/skills/*/SKILL.md"):
        for twin in sorted(public.glob(pattern)):
            if "bitranox-skills" in twin.parts:
                continue
            if twin.parent.resolve() in listed or _in_main_checkout(twin.parent, public) in listed:
                continue
            name = catalog.get(_description(twin))
            if name:
                found.append((name, twin.parent.relative_to(public).as_posix()))
    return found


#: How long one `claude plugin` step may take. Each measured under a second on 2026-10-29; past this
#: the step is reported as could-not-run rather than holding the push.
CLAUDE_PLUGIN_TIMEOUT = 180

#: The `claude plugin` steps the TypeScript side needs, in order: CI has no `claude` binary, so
#: nothing else runs the mod's own tests (`hooks/mods/register.test.ts`) or the manifest validator.
_CLAUDE_PLUGIN_STEPS = (
    ("validate the marketplace manifest", ("plugin", "validate", ".")),
    ("validate the plugin", ("plugin", "validate", "plugins/bitranox")),
    ("run the mod tests (claude plugin test)", ("plugin", "test", "plugins/bitranox")),
)


def check_claude_plugin(root: Path, which: Callable[[str], str | None] = _which,
                        run: Runner = _run) -> list[str]:
    """Run `claude plugin validate` and the mod's `claude plugin test`, where `claude` is installed.

    Local only in practice: a CI runner has no `claude`, so there the check is skipped and SAYS so
    on stdout - a quiet pass would read as validated. ``which`` and ``run`` are the PATH and process
    edges. Exit 1 of a step is a finding (a validation error, a failed test); any other failure to
    get an answer is could-not-run (`could_not_run`), because it found nothing either way.
    """
    claude = which("claude")
    if not claude:
        print("  claude plugin: skipped - no `claude` on PATH, so neither the manifests were validated "
              "nor register.test.ts run")
        return []
    failures: list[str] = []
    for label, args in _CLAUDE_PLUGIN_STEPS:
        try:
            out = run([claude, *args], cwd=str(root), capture_output=True, text=True, encoding="utf-8",
                      errors="replace", timeout=CLAUDE_PLUGIN_TIMEOUT)
        except subprocess.TimeoutExpired:
            failures += could_not_run(["claude plugin: could not %s - no answer within %d s"
                                       % (label, CLAUDE_PLUGIN_TIMEOUT)])
            continue
        except (OSError, subprocess.SubprocessError) as exc:
            failures += could_not_run(["claude plugin: could not %s: %s" % (label, exc)])
            continue
        if out.returncode == 0:
            continue
        tail = ["  " + line for line in ((out.stdout or "") + (out.stderr or "")).strip().splitlines()[-15:]]
        head = "claude plugin: %s failed (exit %d):" % (label, out.returncode)
        failures += [head, *tail] if out.returncode == 1 else could_not_run([head, *tail])
    return failures


# --- verdict reuse: a green pre-push run is not repeated for the same state (module docstring) ---

#: The file a green `--pre-push` verdict is kept in, inside the worktree's own git dir: never
#: tracked, and a linked worktree's verdict never answers for the main checkout.
VERDICT_FILE = "repo-gate-verdict.json"
#: Seconds a verdict stays reusable. It bounds drift in what the key cannot see (the shell
#: environment, files outside the repo that tests read), so it is short.
VERDICT_MAX_AGE = 3600
#: Set to a non-empty value to run the gate even when a matching verdict exists.
VERDICT_NO_REUSE_ENV = "REPO_GATE_NO_REUSE"
#: How long `claude --version` may take before the key records it as unreadable.
_CLAUDE_VERSION_TIMEOUT = 30

VerdictKey = list[list[str]]


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _claude_version(which: Callable[[str], str | None]) -> str:
    claude = which("claude")
    if not claude:
        return "absent"
    try:
        out = subprocess.run([claude, "--version"], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=_CLAUDE_VERSION_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return "unreadable: %s" % type(exc).__name__
    return out.stdout.strip() if out.returncode == 0 else "unreadable: exit %d" % out.returncode


def _denylist_digest(root: Path) -> str:
    """The first denylist file the secret scan would read (`_denylist_terms`), as a digest."""
    for cand in (root / ".security-denylist.local",
                 Path.home() / ".config" / "bitranox" / "security-denylist.txt"):
        try:
            if cand.is_file():
                return _digest(cand.read_bytes())
        except OSError:
            return "unreadable"
    return "absent"


def _twin_state(public: Path | None, rel: str) -> str:
    """HEAD and published commit of the repo holding a mirror twin: what a push compares.

    Its uncommitted text is left out on purpose: `published_files` ignores it on a push."""
    if public is None:
        return "no public tree"
    twin = public / rel
    if not twin.is_dir():
        return "absent"
    rc, head, _ = _git(twin, "rev-parse", "HEAD")
    return "%s %s" % (head.strip() if rc == 0 else "no HEAD", _published_commit(twin) or "unpublished")


def verdict_environment(root: Path, mirrors: Mapping[str, str],
                        which: Callable[[str], str | None] = _which) -> VerdictKey:
    """What outside the commit decides a pre-push run: the interpreter that runs the suite and its
    installed distributions, the `claude` that validates the plugin, the secret-scan denylist, and
    each mirror twin's commits. A verdict is reused only when every one of these is unchanged."""
    from importlib.metadata import distributions  # noqa: PLC0415 - slow, and the push gate alone asks

    dists = sorted({"%s==%s" % ((d.metadata["Name"] or "?").lower(), d.version)
                    for d in distributions()})
    public = _marketplace_public(root)
    key = [["python", sys.version], ["dists", " ".join(dists)],
           ["claude", _claude_version(which)], ["denylist", _denylist_digest(root)]]
    key += [["twin " + rel, _twin_state(public, rel)] for rel in sorted(set(mirrors.values()))]
    return key


def tree_is_clean(root: StrPath) -> bool:
    """No staged, unstaged or untracked change: pytest and several checks read the working tree,
    and an untracked test file would be collected."""
    rc, out, _ = _git(root, "status", "--porcelain", "--untracked-files=all")
    return rc == 0 and not out.strip()


def verdict_key(root: Path, environment: Callable[[Path], VerdictKey]) -> VerdictKey | None:
    """The state a pre-push verdict answers for, or None when there is no HEAD to name it by.

    HEAD covers every tracked file, the gate's own code included; origin/master is what the
    version-bump and merge-base checks compare with."""
    rc, head, _ = _git(root, "rev-parse", "HEAD")
    if rc != 0 or not head.strip():
        return None
    rc, origin, _ = _git(root, "rev-parse", "--verify", "-q", "refs/remotes/origin/master")
    return [["HEAD", head.strip()], ["origin/master", origin.strip() if rc == 0 else "absent"],
            *environment(root)]


def _verdict_path(root: StrPath) -> Path | None:
    rc, out, _ = _git(root, "rev-parse", "--absolute-git-dir")
    return Path(out.strip()) / VERDICT_FILE if rc == 0 and out.strip() else None


def _key_digest(key: VerdictKey) -> str:
    return _digest(json.dumps(key, sort_keys=True).encode("utf-8"))


def _fresh_verdict(root: StrPath, now: float) -> Mapping[str, Any] | None:
    """The recorded pre-push verdict, whatever its key, while it is under `VERDICT_MAX_AGE` old.

    The lower bound keeps a clock set back after the write from stretching a verdict's life."""
    path = _verdict_path(root)
    try:
        record = json.loads(path.read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError):
        return None
    if not _is_json_object(record) or record.get("mode") != "pre-push":
        return None
    written = record.get("written")
    if not isinstance(written, (int, float)):
        return None
    return record if 0 <= now - written <= VERDICT_MAX_AGE else None


def suite_passed_for_head(root: Path, now: float) -> bool:
    """Did a `--pre-push` run pass for exactly this commit, against this origin/master?

    Leaves the environment part of the key to the git pre-push hook (see the Decisions)."""
    if os.environ.get(VERDICT_NO_REUSE_ENV):
        return False
    record = _fresh_verdict(root, now)
    commits = verdict_key(root, lambda _root: [])
    recorded = record.get("key") if record else None
    return bool(commits and isinstance(recorded, list) and recorded[:len(commits)] == commits
                and tree_is_clean(root))


def read_verdict(root: StrPath, key: VerdictKey, now: float) -> float | None:
    """When the green verdict for exactly ``key`` was written, or None when there is none to reuse.

    A missing, unreadable or malformed file, another key, and an age outside 0 to `VERDICT_MAX_AGE`
    all read as none: the worst a bad file can do is cost one gate run."""
    record = _fresh_verdict(root, now)
    if record is None or record.get("digest") != _key_digest(key):
        return None
    return float(record["written"])


def record_verdict(root: StrPath, key: VerdictKey, now: float) -> None:
    path = _verdict_path(root)
    if path is None:
        return
    record = {"mode": "pre-push", "digest": _key_digest(key), "written": now,
              "written_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), "key": key}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def drop_verdict(root: StrPath) -> None:
    path = _verdict_path(root)
    if path is not None:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()


def _verdict_start(root: Path, parts: "GateParts") -> tuple[VerdictKey | None, str]:
    """(key, "") for a run whose green may be recorded, else (None, why not)."""
    if not tree_is_clean(root):
        return None, "the working tree has uncommitted or untracked changes"
    if check_test_dependencies(root):
        # The suite would run under a uv environment resolved on the spot (`pytest_interpreter`),
        # whose versions the key cannot read; this interpreter's distributions would be the wrong ones.
        return None, "the suite does not run in this interpreter"
    key = verdict_key(root, parts.environment)
    return (key, "") if key is not None else (None, "HEAD names no commit")


def _changed_inputs(start: VerdictKey, end: VerdictKey | None) -> list[str]:
    """The labels of the key parts that differ, one only one side has included; never their values,
    which run to thousands of characters. With no commit left at HEAD nothing else was read."""
    if end is None:
        return ["HEAD, which names no commit now"]
    before, after = dict(start), dict(end)
    return [label for label in {**before, **after} if before.get(label) != after.get(label)]


def _settle_verdict(root: Path, start: VerdictKey | None, why_not: str, failures: Sequence[str],
                    parts: "GateParts") -> None:
    """Record a green run's verdict, or drop any old one; say which, so a re-run is no surprise."""
    if failures:
        drop_verdict(root)
        return
    if start is not None:
        clean, end = tree_is_clean(root), verdict_key(root, parts.environment)
        if not (clean and end == start):
            changed = ([] if clean else ["the working tree"]) + _changed_inputs(start, end)
            start, why_not = None, "changed while the gate ran: " + ", ".join(changed)
    if start is None:
        drop_verdict(root)
        print("repo-gate: no verdict recorded (%s), so the next push runs the gate again." % why_not)
        return
    record_verdict(root, start, parts.clock())
    print("repo-gate: green verdict recorded for %s; a push of this state within %d min reuses it."
          % (start[0][1][:12], VERDICT_MAX_AGE // 60))


@dataclass(frozen=True)
class HookSuite:
    """What a hook-mode gate runs of pytest: the targets, and when it must be over."""

    paths: tuple[Path, ...]
    ends_at: float
    """`time.monotonic` instant past which the suite is ended and the command refused."""


def _shards(paths: Sequence[Path]) -> list[list[Path]]:
    """``paths`` dealt into up to `HOOK_SHARDS` lists of test files, a directory as its files."""
    files = sorted({file for path in paths for file in (path.glob("test_*.py") if path.is_dir() else [path])
                    if file.is_file()},
                   key=lambda file: (-file.stat().st_size, file))
    count = max(1, min(HOOK_SHARDS, (os.cpu_count() or 1) // 2, len(files) // _SHARD_FILES))
    return [shard for shard in (files[start::count] for start in range(count)) if shard]


def run_shards(root: Path, suite: HookSuite, check: Callable[..., list[str]],
               launcher: SuiteLauncher | None) -> list[str]:
    """Run ``suite`` in several pytest processes at once; every distinct failure of any of them."""
    def run(shard: list[Path]) -> list[str]:
        # At least a second, so a gate already past its end still gets the refusal that says so.
        return check(root, shard, launcher=launcher, timeout=max(1.0, suite.ends_at - time.monotonic()))

    shards = _shards(suite.paths)
    if not shards:
        return []
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415 - slow, the suite run alone uses it

    with ThreadPoolExecutor(max_workers=len(shards)) as pool:
        results = list(pool.map(run, shards))
    failures: list[str] = []
    for result in results:
        failures += [line for line in result if line not in failures]
    return failures


def _head_text(root: Path, rel: str) -> str | None:
    data = _checked_out_bytes(root, "HEAD", rel)
    return None if data is None else data.decode("utf-8", "replace")


def _pre_push_hook_runs(root: Path, command: str) -> bool:
    """Will git run its pre-push hook for ``command``? `--no-verify` or an unset core.hooksPath skip it."""
    if "--no-verify" in command or "hookspath" in command.lower():
        return False
    rc, path, _err = _git(root, "rev-parse", "--git-path", "hooks/pre-push")
    hook = root / path.strip()
    return rc == 0 and hook.is_file() and os.access(hook, os.X_OK)


def hook_suite(root: Path, stage: Stage, publishes: bool, ends_at: float, credited: bool) -> HookSuite:
    """The suite of a gated command: what a commit reaches, or every hook test for a push.

    ``credited``: a green pre-push verdict covers the push. What is printed goes to stderr, since
    stdout must hold nothing but the hook's JSON answer."""
    whole = (root / "plugins" / "bitranox" / "hooks" / "tests",)
    if not _is_commit(stage):
        if credited:
            print("  pytest: not run, a green pre-push verdict for this commit is recorded", file=sys.stderr)
            return HookSuite((), ends_at)
        return HookSuite(whole, ends_at)
    if publishes:
        return HookSuite(whole, ends_at)
    rc, changed = _shipped_changes(root, stage, publishes=False)
    if rc:
        return HookSuite(whole, ends_at)
    try:
        chosen = commit_suite.select(root, changed, lambda rel: _head_text(root, rel))
    except Exception as exc:  # noqa: BLE001 - a crash in hook mode passes the commit; run everything instead
        chosen = commit_suite.Selection(whole, "the selection failed (%s)" % type(exc).__name__)
    print("  pytest: %d changed file(s) select %d test path(s)%s" % (
        len(changed), len(chosen.paths),
        ", the whole hook suite among them: " + chosen.whole_because if chosen.whole_because else ""),
        file=sys.stderr)
    return HookSuite(chosen.paths, ends_at)


class GateParts:
    """The collaborators the gate reaches beyond its arguments, as one bundle a caller can replace.

    Claude Code, the git hook and CI always run on the defaults; a test passes fakes here instead of
    patching this module. ``mirrors`` is the pair table (`MIRRORED_SKILLS`), ``pytest_check`` runs
    the suite (`check_pytest`), ``plugin_check`` the TypeScript side (`check_claude_plugin`),
    ``which`` finds a program on PATH (uv, for `pytest_interpreter`), ``environment`` reads what
    outside the commit a pre-push verdict depends on (`verdict_environment`), and ``clock`` is the
    time a verdict is written and judged by."""

    __slots__ = ("mirrors", "pytest_check", "plugin_check", "which", "environment", "clock")

    def __init__(self, mirrors: Mapping[str, str] | None = None,
                 pytest_check: Callable[..., list[str]] | None = None,
                 plugin_check: Callable[[Path], list[str]] | None = None,
                 which: Callable[[str], str | None] | None = None,
                 environment: Callable[[Path], VerdictKey] | None = None,
                 clock: Callable[[], float] | None = None) -> None:
        self.mirrors: Mapping[str, str] = MIRRORED_SKILLS if mirrors is None else mirrors
        self.pytest_check: Callable[..., list[str]] = pytest_check or check_pytest
        self.plugin_check: Callable[[Path], list[str]] = plugin_check or check_claude_plugin
        self.which: Callable[[str], str | None] = which or shutil.which
        self.environment: Callable[[Path], VerdictKey] = environment or (
            lambda root: verdict_environment(root, self.mirrors, self.which))
        self.clock: Callable[[], float] = clock or time.time


def run_checks(root: Path, ci: bool, full_pytest: bool | None = None, run_pytest: bool = True,
               baseline: int = 0, mirror_at: Stage = STAGE_INDEX, notices: list[str] | None = None,
               publishes: bool = False, is_installed: Callable[[str], bool] | None = None,
               parts: GateParts | None = None, suite: HookSuite | None = None) -> list[str]:
    """`ci` picks the CHECK SET (CI omits the maintainer-only ones); `full_pytest` picks the pytest
    SCOPE and defaults to `ci`. They are separate axes because a pre-push is BOTH: the maintainer
    (so version-bump, skill-review and mirrors apply) and the last gate before CI (so it runs the
    whole suite CI runs, not just hooks/tests). `mirror_at` is what the commit or push ships of the
    marketplace (`mirror_stage`): the index on a commit, HEAD on a push; the LF, description,
    decision, review and mirror checks read it. `publishes` says the same command also pushes
    (`command_publishes`). `notices`, when given, collects what passed but must still reach the
    model (`check_skill_mirrors`).
    `is_installed` answers whether THIS interpreter has a module (`pytest_interpreter`); a test
    passes one to stand in for a session interpreter that lacks the CI set. `parts` carries the
    other collaborators (`GateParts`). `suite` replaces the pytest scope and bounds its time
    (`hook_suite`); without it hooks/tests, or everything under `full_pytest`, runs unbounded."""
    parts = parts or GateParts()
    if full_pytest is None:
        full_pytest = ci
    failures: list[str] = []
    failures += check_tests_exist(root)
    failures += check_json_valid(root)
    failures += check_lf_endings(root, stage=mirror_at)
    failures += check_duplicate_basenames(root)
    failures += check_skills_index(root)
    failures += check_attribution(root)
    failures += check_skill_naming(root)
    failures += check_cso(root, stage=mirror_at)
    failures += check_frontmatter(root, stage=mirror_at)
    failures += check_toolbox_rule_coverage(root)
    failures += check_secrets(root, stage=mirror_at)
    # Runs in BOTH modes, unlike version-bump below. It compares nothing across refs, so CI can
    # answer it on a push - which is the case the maintainer-only placement cannot cover, and the
    # one that lets a version ship undocumented from a clone with no hooks enabled.
    failures += check_changelog_current_version(root)
    failures += check_version_sync(root)
    # Both modes: CI sweeps every ledger (a clean checkout has nothing half-done), the hook and
    # the pre-push judge only the skills the change touches, at what it ships. CI runs the
    # per-change check at HEAD too, for its append-only half: on a pull request HEAD sits above
    # its fork point, while on a push the merge-base IS HEAD, so it has no candidates and no cost.
    # A finding both report is listed once.
    if ci:
        failures += list(dict.fromkeys(check_all_skill_decisions(root)
                                       + check_skill_decisions(root, stage=STAGE_HEAD)))
    else:
        failures += check_skill_decisions(root, stage=mirror_at)
    # Version-bump is a release/merge concern owned by the maintainer, not a per-PR
    # gate: forcing contributors to bump causes plugin.json conflicts and takes the
    # version decision away from the merge. So enforce it ONLY in the local pre-commit
    # hook (compares what the commit or push ships with its fork point and origin/master),
    # never in CI on a contributor's PR.
    if not ci:
        failures += check_version_bumped(root, stage=mirror_at)
        failures += check_ragged_tables(root)
        failures += check_skill_review(root, stage=mirror_at)
        failures += check_skill_mirrors(root, stage=mirror_at, notices=notices, publishes=publishes,
                                        mirrors=parts.mirrors)
    # The whole-suite moments (--ci, the pre-push hook) also run the TypeScript side; a commit's
    # hook-mode check stays on the fast set. Skipped, and said so, where `claude` is not installed.
    if full_pytest:
        failures += parts.plugin_check(root)
    # Preflight the dependencies in the interpreter that will run the suite (`pytest_interpreter`:
    # this one, or uv's when this one lacks them), and run pytest only when they are all there.
    # Running it anyway would report the SAME problem a second time as a failed assertion in an
    # unrelated test, and that second message is the one a reader acts on.
    if not run_pytest:
        return failures  # CI runs the suite as its own step so GitHub renders the results
    launcher, missing_deps = pytest_interpreter(root, is_installed=is_installed, which=parts.which)
    failures += missing_deps
    if not missing_deps:
        if suite is not None:
            return failures + run_shards(root, suite, parts.pytest_check, launcher)
        pytest_paths = [root] if full_pytest else [root / "plugins" / "bitranox" / "hooks" / "tests"]
        failures += parts.pytest_check(root, pytest_paths, baseline=baseline if full_pytest else 0,
                                       launcher=launcher)
    return failures


def _tool_repo_touched(root: StrPath, stage: Stage, publishes: bool,
                       twins: Mapping[str, Path]) -> set[str]:
    """The names in ``twins`` whose skill directory a tool-repo commit or push SHIPS a change to.

    The tool-repo side of `check_skill_mirrors`' scoping ([800]): pre-existing drift in a skill this
    change does not touch must not block it. The push side reads the tool repo's own published ref
    (`_published_commit`), whose default branch may be `main`. When git cannot say what the change
    ships (no repository, no published ref to push against), every owned skill counts - the reading
    before this scoping existed - so not knowing is never laxer."""
    top = _checkouts(root)[0]
    rc, changed = _shipped_changes(top, stage, publishes, _published_commit(top))
    if rc:
        return set(twins)
    # Not resolved: a symlink in the skill would resolve outside it. `twins` is built from the same
    # resolved top level (`_tool_repo_twins`), so a plain prefix test compares like with like.
    shipped = [top / rel for rel in changed]
    return {name for name, twin in twins.items() if any(path.is_relative_to(twin) for path in shipped)}


def gate_tool_repo_mirror(root: Path | None, stage: Stage = STAGE_INDEX, guessed: bool = False,
                          publishes: bool = False, mirrors: Mapping[str, str] | None = None,
                          log: RefusalLog | None = None) -> int:
    """Check the mirror of a skill edited in its OWN repo, before it is committed or pushed.

    `main` has already read the event and confirmed it is a gated command, and `root` is the
    repository that command lands in (`hook_root`), not the session's working directory.

    The gate fires on every ``git commit``/``git push`` on the machine, but it used to
    return 0 in any repo that is not the marketplace. That left the tool-repo side of a
    mirrored pair unguarded, which is the side that actually drifted: measured twice on
    ``coding-python-network-probe``, which described a subsystem as absent two releases
    after it shipped.

    The tool repo is the side being committed, read at ``stage`` (its index on a commit, HEAD on
    a push); the marketplace at what it published or committed, never another session's
    uncommitted edit there (#84). Only the mirrored skills the change SHIPS a file of are checked
    (`_tool_repo_touched`); ``publishes`` says the same command also pushes (`command_publishes`).

    Returns 2 to block a drifted pair, 0 otherwise. Silent when this repo owns no
    mirrored skill, so it does not narrate in every unrelated repo. A block names the repository
    it judged, and with ``guessed`` (`hook_landing`) says it was the session's own because the
    command's directory could not be read.

    The "cannot compare" case is deliberately NOT a bare 0. With no marketplace checkout
    there is nothing to diff, and passing in silence is indistinguishable from passing
    because the pair is in sync - which would make this guard permanently green and
    worthless. It still passes, because blocking would break anyone without the
    checkout, but it says so through ``additionalContext``, the one exit-0 channel the
    model actually reads (plain stdout/stderr on exit 0 does not reach it).

    ``mirrors`` is the pair table, `MIRRORED_SKILLS` unless a caller passes another. ``log``
    receives one audit record per reported decision refusal (default: the audit log,
    `_log_decision_refusal`).
    """

    if root is None:
        return 0

    mirrors = MIRRORED_SKILLS if mirrors is None else mirrors
    public, twins = _tool_repo_twins(root, mirrors)
    if public is None or not twins:
        return 0
    mine = sorted(_tool_repo_touched(root, stage, publishes, twins))
    if not mine:
        return 0                     # this change ships no file of a mirrored skill: nothing to compare

    marketplace = _marketplace_checkout(public)
    if not (marketplace / "plugins" / "bitranox" / "skills").is_dir():
        _say_unverifiable(mine, marketplace)
        return 0

    # A COMMIT passes a skill that matches ANY checkout of the marketplace, linked worktrees
    # included (`_other_marketplace_checkouts`); each is read as the main checkout is. A push stays
    # on `marketplace` alone: it publishes, so the other side must have published or committed there.
    candidates = [marketplace]
    if _is_commit(stage):
        candidates += _other_marketplace_checkouts(marketplace)
    notices: list[str] = []
    fails: list[str] = []
    unpushed: set[str] = set()
    log = log or _log_decision_refusal
    for name in mine:
        refusals: list[Refusal] = []
        for candidate in candidates:
            found: list[str] = []
            records: list[dict[str, str]] = []
            failed = mirror_failures(candidate, {name}, committing="twin", stage=stage, notices=found,
                                     twins=twins, mirrors=mirrors, log=records.append)
            if not failed:
                notices += found
                break
            refusals.append((failed, records))
        else:
            held = None if _is_commit(stage) else _unpushed_holder(marketplace, name, stage, twins, mirrors)
            if held:
                unpushed.add(name)
                fails.append(_unpushed_message(name, *held))
            else:
                reported, records = _refusal_to_report(refusals)
                fails += reported
                # Its decision refusals only: every checkout read refuses alike, and a refusal of
                # one the gate passed through never blocked anything.
                for record in records:
                    log(record)
    if not fails:
        _say_context(notices)
        return 0
    # All of it on STDERR: on a PreToolUse exit 2 that is what the model is shown, and stdout is
    # not. The table and the diff are the actionable part, so they cannot go anywhere else.
    blocked = {name for name in mine if any(name in f for f in fails)}
    unstaged = {name for name in blocked if any(name in f and _UNSTAGED_MARK in f for f in fails)}
    # Refused by the marketplace ledger alone: every failure naming it is a decision refusal.
    decided = {name for name in blocked
               if all(_MARKETPLACE_LEDGER in f for f in fails if name in f)}
    lines: list[str] = []
    for name in mine:
        verdict = ("UNPUSHED" if name in unpushed else "UNSTAGED" if name in unstaged else
                   "DECISION" if name in decided else "DRIFT" if name in blocked else "in sync")
        lines.append("%-9s%-34s %s" % (verdict, name, mirrors[name]))
    lines += ["\n" + failure for failure in fails]
    if blocked <= unpushed:
        lines.append("repo-gate: blocked - %s ships a skill whose marketplace twin is committed but "
                     "not yet published." % root)
    elif blocked <= decided:
        lines.append("repo-gate: blocked - %s ships a twin text that drops a decision recorded in "
                     "%s." % (root, _MARKETPLACE_LEDGER))
    elif blocked <= unstaged:
        lines.append("repo-gate: blocked - %s holds the mirror fix on disk, but the commit does not "
                     "take it." % root)
    else:
        lines.append("repo-gate: blocked - %s ships a skill that has drifted from its marketplace "
                     "twin." % root)
    if guessed:
        lines.append(_FALLBACK_NOTE % root)
    return shell_text.refuse("\n".join(lines))


def _refusal_to_report(refusals: Sequence[Refusal]) -> Refusal:
    """The (failures, decision records) of one marketplace checkout's refusal, the one to show.

    The checkout a push would read (the first) by default. But when another checkout refused only
    because the tool repo's fix sits on disk unstaged (`_UNSTAGED_MARK`), that is the one to show:
    staging the file makes the commit pass against it, while the first checkout's refusal says
    regenerate and bump, text that is already right. Measured 2026-11-17 (lib_layered_config
    9670b44): the matching marketplace text sat committed in a linked worktree, the main
    checkout's refusal was shown, and staging SKILL.md made the identical commit pass."""
    for failures, records in refusals:
        if any(_UNSTAGED_MARK in failure for failure in failures):
            return failures, records
    return refusals[0]


def _unpushed_holder(marketplace: StrPath, name: str, stage: Stage, twins: Mapping[str, StrPath],
                     mirrors: Mapping[str, str]) -> tuple[Path, str] | None:
    """(checkout, branch) of a marketplace linked worktree whose COMMITTED text matches this push, or None.

    A push reads the marketplace at what its main checkout published or committed, so it is refused
    while the matching text sits committed on a worktree branch nobody pushed yet. The refusal used
    to say "regenerate the stale side" there, though both texts were identical and the only remedy
    was to publish that branch first (measured 2026-10-26, ipscout 2.4.0). Uncommitted text in a
    worktree does not count: it is not something a push of that branch would carry."""
    for candidate in _other_marketplace_checkouts(marketplace):
        if mirror_failures(candidate, {name}, committing="twin", stage=stage, twins=twins, mirrors=mirrors):
            continue
        rc, branch, _ = _git(candidate, "rev-parse", "--abbrev-ref", "HEAD")
        return candidate, (branch.strip() if rc == 0 and branch.strip() else "its HEAD")
    return None


def _unpushed_message(name: str, checkout: StrPath, branch: str) -> str:
    """The refusal for a twin committed in a marketplace worktree but not published: push, do not regenerate."""
    return ("skills/%s matches its twin as committed in the marketplace worktree %s (branch %s), but "
            "that commit is not on the marketplace's published master, which a push is judged "
            "against. Nothing needs regenerating: push that branch to the marketplace's master "
            "first, then retry this push." % (name, checkout, branch))


#: Said under any block whose repository came from `hook_landing`'s fallback.
_FALLBACK_NOTE = ("repo-gate: the directory this command runs git in could not be read from its text, "
                  "so the session's repository %s was judged. If the commit lands elsewhere, name the "
                  "target literally (cd /path/to/repo && git commit, or git -C /path/to/repo commit). "
                  "On Windows spell it with its drive (/c/... or C:/...): Git Bash maps any other "
                  "rooted path, /tmp included, through its mount table, which the gate cannot read.")


def _say_unverifiable(names: Iterable[str], marketplace: StrPath) -> None:
    """Tell the model the mirror could not be checked, rather than exiting 0 in silence."""

    note = (
        "repo-gate: could not verify the marketplace mirror of %s - no bitranox-skills checkout at %s. "
        "The commit is allowed, but nothing confirmed the twin is in sync; run "
        "'repo-gate.py --mirror-of <this repo>' where the marketplace is checked out." % (", ".join(names), marketplace)
    )
    _say_context([note])


def _say_context(notes: Sequence[str] | None) -> None:
    """Pass ``notes`` to the model on the one exit-0 channel it reads; print nothing for none."""

    if notes:
        text = "\n".join(notes)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}))



#: What `--help` prints. Without it the flag fell through to hook mode, which then waited on stdin
#: for an event that never came (measured: a `--help` call ran past a 120 s tool timeout).
USAGE = """usage: repo-gate.py [MODE]

The commit and push gate of the bitranox-skills marketplace.

modes:
  (none)               hook mode: read a PreToolUse event on stdin and judge its git commit or push
  --ci                 every check against the working tree, the whole suite included
  --pre-push           what the git pre-push hook runs: the --ci checks plus the plugin checks
  --mirrors            audit every mirrored skill pair against its tool-repo twin
  --mirror-of [REPO]   audit only the pair(s) REPO ships (default: the current directory)
  --pytest-only        run the suite as CI runs it and hold it to the collection floor
  --print-test-deps    print the packages CI installs for the suite
  --no-pytest          with --ci or --pre-push: skip the suite
  -h, --help           print this text and exit

exit codes (CLI modes): 0 clean, 1 a finding, 2 could not run. Hook mode exits 2 to block.
"""


def main(parts: GateParts | None = None) -> int:
    """The gate's entry point for every mode; ``parts`` replaces its collaborators (`GateParts`)."""
    started = time.monotonic()
    args = sys.argv[1:]
    if "--help" in args or "-h" in args:
        print(USAGE, end="")
        return 0
    parts = parts or GateParts()
    ci = "--ci" in args
    mirrors = "--mirrors" in args
    pre_push = "--pre-push" in args
    run_pytest = "--no-pytest" not in args

    if "--print-test-deps" in args:
        # The pre-push hook builds its `uv run --with ...` line from this, so the dependency set
        # stays declared in exactly one place (the CI workflow) instead of being copied into a
        # shell script that would drift the first time CI gains a package.
        root = repo_root()
        if root is None:
            print("repo-gate: not inside a git repository - no CI workflow to read", file=sys.stderr)
            return COULD_NOT_RUN
        print("\n".join(ci_test_dependencies(root)))
        return 0

    if "--pytest-only" in args:
        # The CI test step. It runs the suite WITHOUT capturing, so pytest's own output lands in
        # the CI log live - the gate used to swallow it, leaving a green run with no evidence any
        # test had run. The count is then read from the junit report and held to the floor.
        root = repo_root()
        if root is None:
            print("repo-gate: not inside a git repository - no suite to run", file=sys.stderr)
            return COULD_NOT_RUN
        # The report goes to a temp dir, never the repo root: a stray junit.xml there would
        # dirty the working tree and could be committed by a pathspec-less `git add`.
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "junit.xml"
            cmd = pytest_argv(root, [root]) + ["--junitxml=" + str(report)]
            rc = subprocess.run(cmd, cwd=str(root)).returncode
            problems = floor_problems(report, expected_collected(root)) if rc == 0 else []
        if rc == 5:
            print("repo-gate: pytest collected no tests - the suite did not run.", file=sys.stderr)
            return COULD_NOT_RUN
        if rc == 1:
            return 1  # tests ran and some failed
        if rc != 0:
            # 2 interrupted (an unimportable test module), 3 internal, 4 usage, negative a signal:
            # none of them is a test result, so none may read as a finding or a pass.
            print("repo-gate: pytest did not complete (exit %d) - the suite did not run." % rc,
                  file=sys.stderr)
            return COULD_NOT_RUN
        if problems:
            for line in problems:
                print(line, file=sys.stderr)
            return COULD_NOT_RUN if is_could_not_run(problems) else 1
        return 0

    if "--mirror-of" in args:
        # Runs from INSIDE a tool repo, so it must not require the marketplace as cwd:
        # it locates the marketplace from the shared public/ tree itself.
        index = args.index("--mirror-of")
        target = args[index + 1] if len(args) > index + 1 else "."
        return audit_mirror_of(target, parts.mirrors)

    hook_mode = not (ci or pre_push or mirrors)
    # A git pre-push hook pushes commits, so it reads HEAD; hook mode reads what its command ships.
    stage: Stage = STAGE_HEAD
    publishes = False
    # Bound for every mode: only hook mode reads a command, and the branches that use these are
    # reached in hook mode alone.
    event: Mapping[str, Any] = {}
    command = ""
    prelude_refusal: str | None = None
    if hook_mode:
        # A real git pre-push hook receives REF LINES on stdin, never a Claude Code event, so only
        # hook mode parses it - read that way, a pre-push would fail the parse and pass by accident
        # on the one caller that fires when git runs OUTSIDE Claude Code (a terminal, an IDE, a
        # script). That blind spot is how a stale generated catalog shipped twice.
        try:
            event = json.load(sys.stdin)
        except Exception:  # noqa: BLE001
            return 0
        tool_input: JsonObject = event.get("tool_input") or {}
        command = tool_input.get("command") or ""
        if not is_gated_command(command, event.get("tool_name")):
            return 0
        root, guessed = hook_landing(event)
        session_cwd = os.path.normpath(event.get("cwd") or os.getcwd())
        stage = mirror_stage(command, event.get("tool_name"), session_cwd)
        prelude_refusal = chained_commit_refusal(command, event.get("tool_name"), session_cwd)
        publishes = command_publishes(command, event.get("tool_name"))
    else:
        root, guessed = repo_root(), False
    if root is None or not is_bitranox_skills(root):
        if pre_push:
            # Someone pointed core.hooksPath here from another repo. Say so rather than blocking
            # a push this gate knows nothing about.
            print("repo-gate: not inside the bitranox-skills repo - pre-push checks skipped",
                  file=sys.stderr)
            return 0
        if ci or mirrors:
            print("repo-gate: not inside the bitranox-skills repo - nothing to check", file=sys.stderr)
            return COULD_NOT_RUN
        # Hook mode outside the marketplace. Not "never interfere" any more: if THIS repo
        # ships a skill mirrored into the marketplace, the pair is checked from this side
        # too. Everything else still passes untouched.
        if root is not None and pushes_only_tags(command, root, event.get("tool_name")):
            if _tool_repo_twins(root, parts.mirrors)[1]:
                _say_context(["repo-gate: this push sends only tags, so the marketplace mirror was "
                              "not checked - a tag ships no SKILL.md to installers. Sync the twin "
                              "before pushing the branch."])
            return 0
        if prelude_refusal is not None and root is not None and _tool_repo_twins(root, parts.mirrors)[1]:
            return shell_text.refuse(prelude_refusal)
        return gate_tool_repo_mirror(root, stage, guessed, publishes, parts.mirrors)

    if prelude_refusal is not None:
        return shell_text.refuse(prelude_refusal)

    if mirrors:
        # The full sweep the commit gate deliberately does not do: it reports every pair,
        # including the ones no current change touches.
        return 1 if audit_mirrors(root, parts.mirrors) else 0

    verdicts = pre_push and run_pytest
    start, why_not = _verdict_start(root, parts) if verdicts else (None, "")
    if start is not None and not os.environ.get(VERDICT_NO_REUSE_ENV):
        written = read_verdict(root, start, parts.clock())
        if written is not None:
            print("repo-gate: reusing the green verdict of %s for %s (same tree, same deps); set %s=1 "
                  "to re-run" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(written)),
                                 start[0][1][:12], VERDICT_NO_REUSE_ENV))
            return 0

    notices: list[str] | None = [] if hook_mode else None
    suite = None
    if hook_mode:
        credited = (not _is_commit(stage) and _pre_push_hook_runs(root, command)
                    and suite_passed_for_head(root, parts.clock()))
        suite = hook_suite(root, stage, publishes, started + HOOK_DEADLINE_SECONDS, credited)
    failures = run_checks(root, ci, full_pytest=ci or pre_push,
                          run_pytest=run_pytest, baseline=expected_collected(root), mirror_at=stage,
                          notices=notices, publishes=publishes, parts=parts, suite=suite)
    if verdicts:
        _settle_verdict(root, start, why_not, failures, parts)

    if not failures:
        if ci or pre_push:
            print("repo-gate: all checks passed.")
        _say_context(notices)
        return 0

    header = ("repo-gate: FAILED" if ci else
              "repo-gate: push blocked - fix these first:" if pre_push else
              "repo-gate: commit/push blocked in %s - fix these first:" % root)
    fallback = [_FALLBACK_NOTE % root] if guessed else []
    report = "\n".join([header, *failures, *(notices or []), *fallback])
    if not (ci or pre_push):
        return shell_text.refuse(report)  # the PreToolUse block code, whatever kind the failure was
    print(report, file=sys.stderr)
    return COULD_NOT_RUN if is_could_not_run(failures) else 1


#: Flags that start a CLI mode. Anything else is hook mode, the one mode a crash may not fail.
_CLI_FLAGS = ("--ci", "--pre-push", "--mirrors", "--mirror-of", "--pytest-only",
              "--print-test-deps", "--help", "-h")


def entry(run: Callable[[], int] | None = None) -> int:
    """Run `main` (or ``run``) under the exit contract of the mode it was started in.

    Hook mode must never wedge a turn, so a crash there passes (0). A CLI mode is read by CI and
    by the git pre-push hook, where the same 0 reads as "all checks passed" for a run that checked
    nothing - so a crash there is 2, could not run, with the traceback on stderr."""
    try:
        return (run or main)()
    except Exception:  # noqa: BLE001 - the mode decides what a crash means, not the exception
        if not any(flag in sys.argv[1:] for flag in _CLI_FLAGS):
            return 0
        traceback.print_exc()
        print("repo-gate: crashed - the checks did not complete; this is not a pass.", file=sys.stderr)
        return COULD_NOT_RUN


if __name__ == "__main__":
    sys.exit(entry())
