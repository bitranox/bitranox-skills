#!/usr/bin/env python3
"""Audit shipped skills AND shipped scripts in a clean room, one reviewer per unit, in parallel.

Two mechanics this encodes, both of which are easy to get wrong and silent when you do:

- The isolation that matters is from the MEMORY STORE, not from the plugin. A reviewer running
  anywhere on a machine that has a curated store is handed matching entries by the recall hook, so
  it cannot tell whether the SKILL taught it something or the store did. Wall recall for the run
  (`cross_tree_search: false` with the room outside the tree) and restore it afterwards.
- The INSTALL UNIT is the plugin, not the skill directory. A skill legitimately points at sibling
  skills and at the plugin's own hooks; judging reachability against one skill directory reports
  every such reference as dangling.

Two sweeps live here. The SKILL sweep (`audit_all`) judges prose claims and wants a verbatim quote
per finding. The SCRIPT sweep (`audit_scripts`) judges code and wants executable evidence, because
a quote cannot discriminate a real bug from a misread: the quote is genuine and only the inference
is invented. Their reviewer contracts share no paragraph, so they are two prompt constants rather
than one parameterised template - a merged template gets edited for one caller and silently breaks
the other.

Run with `--jobs` reviewers at a time; each writes `<room>/reports/<stem>.audit.txt`.

Pure standard library.
"""

import argparse
import fnmatch
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path
from typing import NamedTuple


class RoomError(ValueError):
    """The room cannot be staged as asked, most often because doing so would delete its input."""


class NothingSelected(ValueError):
    """The selection matched no target, so the run would spend nothing and report a clean zero."""


def _shown(selection):
    """A selection for a message: the non-empty parts, or `(everything)`."""
    parts = [str(s) for s in selection if str(s).strip()]
    return ", ".join(parts) if parts else "(everything)"


class RunnerOutcome(NamedTuple):
    """What one reviewer run returned: its text, and why the run failed ("" when it did not).

    The text alone cannot carry the failure. A reviewer that never started and one that ended on
    prose both leave text with no report block in it, and only the second is about the reviewer."""

    text: str
    failure: str = ""


def _as_outcome(value):
    """Accept a bare string from an injected runner as a run that did not fail."""
    if isinstance(value, RunnerOutcome):
        return value
    return RunnerOutcome(value or "", "")


_LINE_BREAK_RX = re.compile(r"\r\n|\r|\n")


def physical_lines(text):
    """Lines as Python and an editor number them: split on CR, LF and CRLF only.

    `str.splitlines()` also splits on form feed, vertical tab, U+2028 and friends, so every line
    after one of those is numbered one too high and a verbatim exhibit reads as a mismatch."""
    if not text:
        return []
    parts = _LINE_BREAK_RX.split(text)
    if parts[-1] == "":
        parts.pop()
    return parts


def _read_text(path):
    """A file's text, BOM stripped, undecodable bytes replaced. Raises OSError."""
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")

PROMPT = """You are auditing ONE Claude Code skill for defects: `skills/{name}/`.

Read `skills/{name}/SKILL.md` fully, and every supporting file it references.

WHAT SHIPS: this whole directory is the installed plugin. The reader who installs it gets every
skill under `skills/`, the hooks under `hooks/`, and nothing outside this directory. So a reference
to a sibling skill (`{prefix}:<name>`) or to a plugin hook IS reachable - verify it resolves to a
real path here rather than assuming either way. What is NOT reachable is anything outside this
directory: a source repo, a package's `docs/`, a path on the author's machine.

Judge only from what is here. Do not search the wider filesystem and do not rely on knowledge of
any repository this plugin came from.

Report defects in these classes, most severe first:

1. WRONG - a claim, command, flag, API signature or code sample that is incorrect, or that
   contradicts another part of the same skill. Verify it if you can: run the command, check the
   help, execute the snippet.
2. DANGLING - a reference that does not resolve: a sibling skill or hook path that is NOT in this
   directory, a bare script filename with no stated home, a `docs/x.md` or README that ships
   nowhere and is not a URL.
3. UNEXECUTABLE - an instruction a competent reader cannot carry out as written because a required
   value, path, order or precondition is missing.
4. STALE - a claim that reads as version-bound or time-bound and carries no version, date, or way
   to check it.

For EVERY finding, output exactly this shape, one per finding:

FINDING: <class> | <file> | <one-line claim>
QUOTE: <the exact offending line, copied verbatim from the file>
WHY: <what a reader does wrong because of it>

Copy the quote character for character. If you cannot produce a verbatim quote, you do not have a
finding - drop it. Before reporting a DANGLING finding, actually check the path exists or does not:
`ls skills/<name>/SKILL.md`, `ls hooks/<file>`. Do not report style, tone, formatting, or
"could be clearer" opinions, and do not report the absence of things a skill of this kind need not
have.

If the skill has no defects in these classes, output the single line: NO FINDINGS

Then end with a section headed "Skill gaps": what you could not turn into a concrete action, what
you had to guess, and anywhere the text was silent or said two different things.
"""

# The file a project-local review room carries: the owning repo's paths, one per line, no content.
REPO_MANIFEST = "REPO_FILES.txt"

PROJECT_LOCAL_NOTE = """
PROJECT-LOCAL SKILL: this skill is not shipped in a plugin. It lives in a repository's
`.claude/skills/` and runs from that repository's root, so a repo-relative path it names
(`scripts/x.py`, `tests/`, `docs/y.md`, `CHANGELOG.md`) IS reachable when it exists there. Only
the skills were copied here; `{manifest}` lists every path git tracks there, one per line.
Before reporting a repo-relative path as DANGLING, look it up in `{manifest}`: listed means it
resolves (do not report it), absent means it is DANGLING. The files' contents are not available,
so do not report on what a listed file does or contains.
"""


def owning_repo(skills_dir):
    """The repository a project-local `<repo>/.claude/skills` dir runs in, else None.

    `~/.claude/skills` has the same shape, so the shape alone is not enough: the dir above
    `.claude` must be the root of a git work tree, which a home dir is not."""
    p = Path(skills_dir).resolve()
    if p.name != "skills" or p.parent.name != ".claude":
        return None
    repo = p.parent.parent
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top is None or Path(top.strip()).resolve() != repo:
        return None
    return repo


def _git(repo, *args):
    """stdout of a git command in `repo`, or None when git is absent or the command fails."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    try:
        proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              env={**os.environ, "LC_ALL": "C"}, check=False)
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def repo_paths(repo):
    """Every path git TRACKS in `repo`. A shipped skill is read by other clones, not by this
    checkout, so a script added but never committed must read as DANGLING: every other clone
    lacks it."""
    out = _git(repo, "ls-files", "-z", "--cached")
    return sorted({p for p in (out or "").split("\0") if p})

# ---------------------------------------------------------------------------------------------
# Script sweep
# ---------------------------------------------------------------------------------------------

KIND_HOOK = "hook"
KIND_HOOK_LIB = "hook-lib"
KIND_SHIM = "shim"
KIND_SKILL_SCRIPT = "skill-script"
KIND_JS = "js"
KIND_VENDORED = "vendored"

SCRIPT_CLASSES = ("BUG", "FAILMODE", "PORTABILITY", "UNGUARDED-DEP", "CONTRACT-DRIFT",
                  "UNTESTED-BRANCH", "SECURITY", "DEAD")

# Anything whose name says it mutates a real host, store, or process. A reviewer told to "verify by
# running it" is a live hazard: these reconfigure firewalls and speakers, rmtree caches and
# worktrees, and rewrite the curated memory store. The deny is interpolated into the prompt so it is
# visible in the report rather than being an unstated hope.
DO_NOT_RUN_RX = re.compile(
    r"(ssh|transfer|prune|clean|migrate|preset|onboard|service|pfsense|reconcile|procsig"
    r"|soundtouch|fleet|wtclean|dream_state|contrib_queue)", re.I)

# Fallback only. The live values are imported from the plugin's own harness_checks so this cannot
# drift from the gate that enforces the same rule; see _exclusions().
_FALLBACK_EXCLUDE_DIRS = frozenset({"tests", "demos", "examples", "__pycache__", "scripts_examples"})
_FALLBACK_EXCLUDE_FILES = frozenset({"conftest.py", "__init__.py"})
_EXTRA_EXCLUDE_DIRS = frozenset({".skillwriter", ".pytest_cache", ".git", "node_modules"})
_VENDORED_DIRS = frozenset({"demos", "examples"})

_HOOK_CONVENTIONS = """THE FAIL-OPEN CONVENTION - READ THIS BEFORE REPORTING ANY ERROR HANDLING.
A hook must never wedge a turn, so every hook here fails OPEN by design: 46 of the 63 hooks in this
plugin end their entry point with a broad `except Exception` that exits 0. THAT IS CORRECT, IT IS
THE HOUSE STYLE, AND IT IS NOT A FINDING. Do not report it. Exactly two shapes ARE defects:
  (a) a guard's BLOCKING decision (exit 2, or a permissionDecision of "deny") is computed INSIDE a
      `try:` whose `except` returns 0 - the BLOCK is what gets lost, not merely the crash; the guard
      then silently approves the thing it exists to stop.
  (b) a tool that is not a hook swallows a real error and exits 0, so its caller reads failure as
      success.
Report (a) or (b) if you find them. Report nothing else about broad exception handling.

A hook also gets NO dependency provisioning: it is launched by `run-python.sh`, which execs a plain
`python3` with no venv and no PEP 723 resolution. A non-stdlib import at module level with no
`ImportError` fallback is therefore a real defect - but check the guard degrades to a sane value,
not merely that it does not raise.

HOW TO RUN A HOOK: every hyphenated hook reads a JSON event on stdin. A bare `python3 hooks/x.py`
BLOCKS FOREVER and will burn your entire time budget. Always pipe an event:
    echo '{}' | python3 hooks/x.py
"""

_TOOL_CONVENTIONS = """THIS IS A USER-INVOKED TOOL, NOT A HOOK. It must fail LOUD: a real error has
to reach a non-zero exit, because its caller reads the exit code as the verdict. Swallowing an error
into exit 0 is a defect here, which is the opposite of the rule for hooks - do not carry a hook
habit across.

Many of these declare PEP 723 inline metadata and are launched with `uv run`, which resolves those
dependencies. An import declared in the script's own `# /// script` block is therefore fine.
"""

SCRIPT_PROMPT = """You are auditing ONE shipped script for defects: `%(rel)s` (kind: %(kind)s).

Read it fully. Then read the test modules and documentation anchors listed below - they are the
cheapest available statement of what this script is SUPPOSED to do, and a bug claim that ignores
them is a guess.

WHAT SHIPS: this whole directory is the installed plugin. Everything under `skills/` and `hooks/`
travels together and is reachable from any of it. What is NOT reachable is anything outside this
directory. Judge only from what is here; do not rely on knowledge of the repository it came from.

%(conventions)s
REQUIRED READING
  script:  %(rel)s
  tests:   %(tests)s
  anchors: %(anchors)s
%(registration)s
WHERE THE SHIPPED DOCUMENTATION NAMES THIS FILE
Each line below is a place the docs make a claim about this script. Check every one against the
code - a flag that argparse does not accept, a default that differs, an exit code that does not
match. This is the highest-yield question in the sweep and it costs you a few lines of reading.
%(mentions)s
ALREADY KNOWN - DO NOT RE-REPORT
A deterministic pre-pass already scanned this file. These are its hits. Reporting them again is
noise, and every reviewer in this sweep has been told the same:
%(prepass)s

LEADS - THESE ARE NOT SETTLED, JUDGE EACH ONE
The same pre-pass flagged the lines below mechanically, but it cannot tell a real defect from a
deliberate choice: that depends on what this file does with the result, which is your job and no
script's. Do NOT treat these as known. For each, say either that it is a defect on this file's real
execution path - with the input that breaks it - or that it is correct as written, and why.
%(leads)s
HOW TO VERIFY WITHOUT BREAKING THE MACHINE
%(donotrun)s
Verify with `--help`, or against a fixture you create inside this room. NEVER against a real path,
host, process or repository outside this directory, and never without `--dry-run` where the script
offers one. Do not install anything: if a dependency is missing, that is UNMEASURED, not a finding.
Do not edit any file in this room - a later reviewer reads the same copy and must see the same
program. Pass `-p no:cacheprovider` if you run pytest.

REPORT DEFECTS IN THESE CLASSES, MOST SEVERE FIRST
1. BUG - a concrete input for which this code returns a wrong value, raises, or hangs. State the
   input and the actual wrong output.
2. FAILMODE - the failure DIRECTION contradicts the contract above (a lost block, or a swallowed
   error exiting 0).
3. PORTABILITY - works on POSIX and provably breaks under Windows or Git Bash: path shape,
   subprocess decoding, shlex on a backslash path, os.access X_OK, a hard-coded /tmp, CRLF.
4. UNGUARDED-DEP - a non-stdlib import reachable on this file's real execution path with no
   fallback, in something that gets no dependency provisioning.
5. CONTRACT-DRIFT - the docstring, --help, the owning SKILL.md, or the hooks.json registration says
   X and the code does Y: a flag name, a default, an exit code, an event, an output shape.
6. UNTESTED-BRANCH - a named branch or error path that no test reaches, or whose test asserts
   nothing about it (asserts only "did not raise", or re-implements the code under test).
7. SECURITY - a NAMED untrusted source reaching a NAMED sink. Hook stdin is model-controlled JSON
   and is the one genuinely untrusted boundary here. A generic "shell=True is dangerous" with no
   traced source is not a finding.
8. DEAD - code no caller can reach. Paste the grep proving zero non-definition references.
   "Only used by tests" is normal here and is NOT a finding.

EVIDENCE CONTRACT - this is what separates a finding from an assertion
For EVERY finding output exactly this shape:

FINDING: <class> | <path>:<line> | <one-line claim>
EXHIBIT:
  <line-no>: <source line, copied character for character>
  <line-no>: <the next relevant line, and so on - between 2 and 8 lines>
REPRO: <the exact command you ran, in this room>
  ---> <its actual output, pasted, not paraphrased>
TRACE: <input> -> <value at line N> -> <value at line M> -> <wrong output>
WHY: <what breaks, and for whom>
CONFIDENCE: VERIFIED or TRACED

Rules, all of them checked mechanically after you finish:
  - every EXHIBIT line must match the named file AT THE NAMED LINE NUMBER, character for character.
    A line number past end-of-file, or a path not in this room, invalidates the finding.
  - give EXACTLY ONE of REPRO or TRACE. Use REPRO (CONFIDENCE: VERIFIED) whenever you could actually
    run something. Use TRACE (CONFIDENCE: TRACED) only when you could not, and then it must name at
    least TWO intermediate line numbers - a trace stating only input and output is an assertion
    wearing evidence's clothes, and it will be dropped.
  - at most 6 findings per class. If you have more, report the 6 that matter most.

DO NOT REPORT: style, naming, formatting, missing type hints, "extract this function", "use
pathlib", performance, or the absence of a tests directory - all of those are either already gated
elsewhere or unactionable in this repo.

If this script has no defects in these classes, output the single line: NO FINDINGS

Then end with a section headed "Unmeasured": what you could not verify and why - needed a host, a
browser, a network, root, or a dependency you were told not to install. A reviewer that could not
run anything must say so here rather than return a clean report.
"""


DECISIONS_NOTE = """
DECIDED ALREADY: this skill's maintainers declined or removed the items below, each with its reason
and the condition that would reopen it. Do not report one of them as a defect or a skill gap unless
you can show its reopen condition is met; if you do, quote that condition in the WHY line.

{brief}
"""

# Loaded `skill_decisions` modules, keyed by the bytes of the file they came from.
_DECISION_MODULES = {}


def _decisions_module(path):
    """The `skill_decisions` module at `path`, loaded from that file and no other.

    A plain `import skill_decisions` returns whatever copy sys.modules already holds - one loaded
    for an earlier room, or the plugin's own under a whole-repo test run - so a room whose copy
    differs would be briefed by a module it does not ship. Loading by path under a name derived
    from the file's bytes gives each distinct copy its own module. Its sibling `tell_chars` is a
    plain top-level import, so it resolves while `exec_module` runs, with `path`'s directory at
    the front of sys.path for that call only: the first copy of `tell_chars` loaded goes into
    sys.modules and every later room's module reuses it. That cannot change a brief, because only
    the ledger-writing path (`prepare_entries`, behind `add`) calls into `tell_chars`."""

    import hashlib  # noqa: PLC0415 - slow to import, so loaded where it is used

    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    module = _DECISION_MODULES.get(digest)
    if module is not None:
        return module
    name = "_audit_skill_decisions_%s" % digest
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    hooks = str(path.parent)
    added = hooks not in sys.path
    if added:
        sys.path.insert(0, hooks)
    # Registered before exec: a string-annotated dataclass in the module looks itself up there.
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    finally:
        if added:
            sys.path.remove(hooks)
    _DECISION_MODULES[digest] = module
    return module


def _show_command(module_path, skill_dir):
    """The command printing `skill_dir`'s declined decisions in full, runnable from the room.

    Built like the edit guard's `show_command`: the room holds no `.skillwriter/`, so a bare
    `show <name>` there finds no ledger. It names the interpreter running this audit (a bare
    `python3` is a Store stub on Windows), the script by absolute path, and the SOURCE skill dir
    that holds the ledger. `abspath`, not `resolve`: a symlinked dir keeps the name it was given."""
    skill_dir = os.path.abspath(skill_dir)
    return "%s %s show %s --skill-dir %s --kind rejected,removed --full" % (
        shlex.quote(sys.executable or "python3"), shlex.quote(os.path.abspath(module_path)),
        shlex.quote(os.path.basename(skill_dir)), shlex.quote(skill_dir))


def decision_brief(skills_src, name, hooks_dir, log=None):
    """The skill's live rejected and removed decisions, rendered as the edit guard renders them.

    The room leaves `.skillwriter/` out so a reviewer judges the shipped text, not the author's
    notes; the ledger is read from the SOURCE skills dir instead. Rendering goes through the
    plugin's own `skill_decisions` module from `hooks_dir`, so the brief cannot drift from the
    edit guard's. Any failure returns "" and says why through `log`: a missing brief loses
    context, not the audit."""
    ledger = Path(skills_src) / name / ".skillwriter" / "decisions.jsonl"
    if not ledger.is_file():
        return ""
    module_path = Path(hooks_dir) / "skill_decisions.py"
    if not module_path.is_file():
        if log:
            log("NOTE: %s has a decision ledger but %s is missing; no brief" % (name, module_path))
        return ""
    try:
        module = _decisions_module(module_path)
        return module.render_brief(
            lambda: module.file_lines(ledger), skill=name, budget_chars=12000,
            show_command=_show_command(module_path, ledger.parent.parent))
    except Exception as exc:  # a broken ledger costs the brief, never the audit
        if log:
            log("NOTE: %s: decision ledger unreadable (%s); no brief" % (name, exc))
        return ""


def build_prompt(name, prefix="bitranox", project_local=False, decisions=""):
    """The reviewer contract for one skill. `prefix` is the plugin's skill namespace;
    `project_local` adds the note that the owning repo's paths resolve (see REPO_MANIFEST);
    `decisions` is the skill's declined list (`decision_brief`), appended when non-empty."""
    prompt = PROMPT.format(name=name, prefix=prefix)
    if project_local:
        prompt += PROJECT_LOCAL_NOTE.format(manifest=REPO_MANIFEST)
    if decisions:
        prompt += DECISIONS_NOTE.format(brief=decisions)
    return prompt


def _bullets(items, empty="(none)"):
    """Render a list into the prompt's indented block form."""
    items = [str(i) for i in items if str(i).strip()]
    if not items:
        return "  " + empty
    return "\n".join("  " + i for i in items)


def build_script_prompt(rel, kind, anchors=(), mentions="", registration=None, tests=(),
                        prepass=(), prefix="bitranox", leads=()):
    """The reviewer contract for one script.

    Deliberately `%`-formatted, not `str.format`: a script prompt quotes a hook's JSON output
    (`{"hookSpecificOutput": ...}`) and `.format` raises KeyError on those braces."""
    if kind in (KIND_HOOK, KIND_HOOK_LIB, KIND_SHIM):
        conventions = _HOOK_CONVENTIONS
    else:
        conventions = _TOOL_CONVENTIONS
    if registration:
        reg = ("\nHOW THIS HOOK IS REGISTERED (from hooks/hooks.json - the contract it must honour)\n"
               + _bullets("%s | matcher: %s | %s" % r for r in registration) + "\n")
    elif kind == KIND_HOOK:
        reg = ("\nHOW THIS HOOK IS REGISTERED: it is NOT registered in hooks/hooks.json, so it can\n"
               "never fire. Treat that as a finding unless the file itself explains why.\n")
    else:
        reg = ""
    return SCRIPT_PROMPT % {
        "rel": rel,
        "kind": kind,
        "prefix": prefix,
        "conventions": conventions,
        "tests": ", ".join(str(t) for t in tests) or "(none found - do not report that as a finding)",
        "anchors": ", ".join(str(a) for a in anchors) or "(none)",
        "registration": reg,
        "mentions": mentions.rstrip() or "  (the shipped docs never name this file)",
        "prepass": _bullets(prepass, "(nothing - the pre-pass found no mechanical hits here)"),
        "leads": _bullets(leads, "(nothing - the pre-pass raised no leads on this file)"),
        "donotrun": ("DO NOT RUN THIS SCRIPT AT ALL beyond `--help`. Its name says it mutates a real\n"
                     "host, store, or process, and this room cannot contain that."
                     if DO_NOT_RUN_RX.search(str(rel)) else
                     "This script may be run inside the room."),
    }


def skill_names(plugin_dir, only=()):
    """Every skill in `plugin_dir/skills` that ships a SKILL.md, sorted. `only` filters by name."""
    return skills_in(Path(plugin_dir) / "skills", only)


def skills_in(skills, only=()):
    """Every skill directly under the `skills` dir that ships a SKILL.md, sorted."""
    skills = Path(skills)
    wanted = {s for s in only if s}
    if not skills.is_dir():
        return []
    return sorted(d.name for d in skills.iterdir()
                  if d.is_dir() and (d / "SKILL.md").is_file() and (not wanted or d.name in wanted))


def _exclusions(room, log=None):
    """The gate's own exclusion sets, so this sweep cannot drift from the rule it enforces.

    A room staged from a loose `--skills-dir` has no `hooks/`, so a fallback copy exists - but a
    silently-degraded exclusion rule is how a sweep quietly reviews 300 vendored examples, so the
    fallback announces itself."""
    hooks = Path(room) / "hooks"
    if hooks.is_dir():
        sys.path.insert(0, str(hooks))
        try:
            import harness_checks  # noqa: PLC0415 - loaded from the room, not importable at module scope
            return frozenset(harness_checks.EXCLUDE_DIRS), frozenset(harness_checks.EXCLUDE_FILES)
        except Exception:
            pass
    if log:
        log("NOTE: harness_checks not importable from the room - using the fallback exclusion sets")
    return _FALLBACK_EXCLUDE_DIRS, _FALLBACK_EXCLUDE_FILES


def classify_script(rel):
    """What kind of unit a room-relative script path is.

    The hyphen/underscore split mirrors `harness_checks.orphan_scripts`: in `hooks/`, a hyphenated
    name is an entry point that hooks.json invokes, an underscored one is an importable module."""
    rel = str(rel).replace("\\", "/")
    parts = rel.split("/")
    stem, suffix = parts[-1].rsplit(".", 1) if "." in parts[-1] else (parts[-1], "")
    if any(p in _VENDORED_DIRS for p in parts):
        return KIND_VENDORED
    if parts[0] == "hooks":
        if suffix == "sh":
            return KIND_SHIM
        return KIND_HOOK if "-" in stem else KIND_HOOK_LIB
    if suffix == "js":
        return KIND_JS
    return KIND_SKILL_SCRIPT


def report_stem(rel):
    """A PATH-derived report name.

    Basenames collide: `gate.py` exists twice and `client.py` six times under the vendored demos.
    Naming a report after the basename writes 120 files for 134 targets while printing 134 - the
    same silent shadowing `repo_gate.check_duplicate_basenames` exists to prevent, reproduced inside
    the auditor."""
    rel = str(rel).replace("\\", "/")
    if rel.endswith(".py") or rel.endswith(".js") or rel.endswith(".sh"):
        rel = rel.rsplit(".", 1)[0]
    return rel.replace("/", "__")


def script_targets(room, only=(), include_vendored=False, kinds=(), log=None):
    """Every reviewable script in the room, sorted. Returns [(rel, kind)].

    `only` matches path substrings, so `--only repo-gate,compuse-toolbox/scripts` works."""
    room = Path(room)
    ex_dirs, ex_files = _exclusions(room, log)
    ex_dirs = (ex_dirs | _EXTRA_EXCLUDE_DIRS) - (_VENDORED_DIRS if include_vendored else frozenset())
    wanted = {s.strip() for s in only if str(s).strip()}
    kinds = {k.strip() for k in kinds if str(k).strip()}
    found = []
    for base, suffixes in (("hooks", (".py", ".sh")), ("skills", (".py", ".js"))):
        root = room / base
        if not root.is_dir():
            continue
        for path in _walk_files(root, suffixes):
            rel = path.relative_to(room).as_posix()
            parts = rel.split("/")
            if any(p in ex_dirs for p in parts[:-1]) or parts[-1] in ex_files:
                continue
            kind = classify_script(rel)
            if kind == KIND_VENDORED and not include_vendored:
                continue
            if kinds and kind not in kinds:
                continue
            if wanted and not any(w in rel for w in wanted):
                continue
            found.append((rel, kind))
    return sorted(set(found))


def _raise(exc):
    raise exc


def _walk_files(root, suffixes):
    """Every file under `root` whose name ends in one of `suffixes`.

    os.walk with an onerror that raises, never rglob: rglob skips a directory it cannot list, so
    the corpus silently shrinks and the run reports fewer targets as if that were all there is."""
    for base, dirs, files in os.walk(root, onerror=_raise):
        # a junction is a directory to os.walk on Windows (os.path.islink is False): never enter one
        dirs[:] = sorted(d for d in dirs if not os.path.isjunction(os.path.join(base, d)))
        for name in sorted(files):
            if name.endswith(suffixes):
                yield Path(base) / name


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


def doc_anchors(room, rel, kind, limit=6):
    """The room-relative docs that make claims about `rel`, most authoritative first."""
    room, rel = Path(room), str(rel).replace("\\", "/")
    parts = rel.split("/")
    out = []
    if kind in (KIND_HOOK, KIND_HOOK_LIB, KIND_SHIM):
        out = ["hooks/hooks.json", "hooks/CLAUDE.md", "CLAUDE.md",
               "skills/meta-claude-hooks/SKILL.md"]
    elif len(parts) > 1 and parts[0] == "skills":
        own = "skills/%s" % parts[1]
        out = ["%s/SKILL.md" % own]
        out += sorted(p.relative_to(room).as_posix() for p in _rglob_no_junction(room / own, "*.md")
                      if p.name != "SKILL.md")
    return [a for a in out if (room / a).is_file()][:limit]


def hook_registration(room, rel):
    """The hooks.json entries that invoke `rel`, as [(event, matcher, command)], or None.

    An mcp_tool entry invokes the files its server's `.mcp.json` command and args name; its
    command reads `mcp_tool <server>/<tool>`.

    The file name must stand as a whole path component: a substring test credits `tell-sweep.py`
    with every entry for `commit-tell-sweep.py` and hands its reviewer the wrong event contract.
    "Whole" means no file-name character (letter, digit, `_`, `-`, `.`) on either side, so shell
    punctuation around it - `gate.py;`, `gate.py&&`, `(gate.py)`, a pipe or redirect - still counts:
    a list of accepted neighbours missed those, and the reviewer was told the hook never fires."""
    path = Path(room) / "hooks" / "hooks.json"
    name = str(rel).replace("\\", "/").split("/")[-1]
    whole = re.compile(r"(?<![\w.-])" + re.escape(name) + r"(?![\w.-])")
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    servers = _mcp_server_commands(Path(room))
    out = []
    for event, groups in (data.get("hooks") or data).items():
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict):
                continue
            for entry in group.get("hooks") or []:
                if not isinstance(entry, dict):
                    continue
                if entry.get("type") == "mcp_tool":
                    server = str(entry.get("server", ""))
                    command = f"mcp_tool {server}/{entry.get('tool', '')}"
                    searched = servers.get(server.rsplit(":", 1)[-1], "")
                else:
                    command = searched = str(entry.get("command", ""))
                if whole.search(searched):
                    out.append((event, str(group.get("matcher", "*")), command))
    return out or None


def _mcp_server_commands(room):
    """{server name: its command and args as one line} from the room's `.mcp.json`; {} without one.

    An mcp_tool handler names a server, not a file: the files it runs are the ones the server's
    `.mcp.json` entry starts, so that is the text a registration is credited from."""
    try:
        servers = json.loads((room / ".mcp.json").read_text(encoding="utf-8-sig")).get("mcpServers")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(servers, dict):
        return {}
    return {str(name): " ".join(str(part) for part in [spec.get("command", ""), *(spec.get("args") or [])])
            for name, spec in servers.items() if isinstance(spec, dict)}


def mention_block(room, rel, anchors, limit=40):
    """Every line in `anchors` naming this file, `path:line: text`, capped.

    This is what turns "does this script match its documentation" from `read the plugin` into
    `check six lines` - and it is why the reviewer never needs the whole catalogue."""
    room = Path(room)
    name = str(rel).replace("\\", "/").split("/")[-1]
    lines = []
    for anchor in anchors:
        try:
            text = _read_text(room / anchor)
        except OSError:
            continue
        for n, line in enumerate(physical_lines(text), 1):
            if name in line:
                lines.append("  %s:%d: %s" % (anchor, n, line.strip()[:200]))
                if len(lines) >= limit:
                    return "\n".join(lines) + "\n  ... (truncated at %d mentions)" % limit
    return "\n".join(lines)


def sibling_tests(room, rel, limit=3):
    """Test modules that name this script's stem, nearest package first."""
    room, rel = Path(room), str(rel).replace("\\", "/")
    parts = rel.split("/")
    stem = parts[-1].rsplit(".", 1)[0]
    out = []
    for depth in range(len(parts) - 1, 0, -1):
        tests = room.joinpath(*parts[:depth]) / "tests"
        if not tests.is_dir():
            continue
        for path in sorted(_rglob_no_junction(tests, "test_*.py")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if stem in text or stem.replace("-", "_") in text:
                out.append(path.relative_to(room).as_posix())
        if out:
            break
    return out[:limit]


# A finding is a LINE that starts with the label. A substring count also counted the label quoted
# inside a claim, and the missing-report marker's own sentence, which said "no FINDING: line".
# Counting and parsing share this one prefix: when only the counter allowed indentation, an
# indented finding was counted but never classed and its exhibits were never checked.
_FINDING_PREFIX = r"^[ \t]*FINDING:"
_FINDING_LINE_RX = re.compile(_FINDING_PREFIX, re.M)
_FINDING_RX = re.compile(_FINDING_PREFIX + r"\s*([A-Z-]+)\s*\|\s*([^|]+?)\s*\|", re.M)
_EXHIBIT_LINE_RX = re.compile(r"^\s+(\d+):\s?(.*)$")


def count_findings(text):
    """How many findings a report claims. `NO FINDINGS` and an empty report both count 0."""
    return len(_FINDING_LINE_RX.findall(text or ""))


# Written as the first line of a stored report whose reviewer never produced one, so the file is
# self-describing and every later reader - the run summary, --skip-existing, a person - sees it.
REPORT_MISSING_MARKER = "REPORT MISSING:"


def report_missing(text):
    """Is this stored report the missing-report marker rather than a reviewer's report?"""
    return (text or "").startswith(REPORT_MISSING_MARKER)


def report_is_complete(text):
    """Does this stored text carry a reviewer REPORT, rather than whatever else was said last?

    A report is `NO FINDINGS` or at least one line starting `FINDING:`. Nothing else counts, and
    the marker below explicitly does not: a clobbered report is non-empty, which is the only thing
    `--skip-existing` used to ask, so a resume skipped exactly the targets that were never
    reviewed.
    """
    body = text or ""
    if report_missing(body):
        return False
    return bool(_FINDING_LINE_RX.search(body)) or "NO FINDINGS" in body


def _missing_reason(outcome):
    """Why a run left no report, as (marker sentence, one-line finding claim), or None if it did."""
    if outcome.failure:
        return ("the reviewer run failed (%s), so nothing it printed can stand as a report"
                % outcome.failure,
                "the reviewer run failed (%s); re-run this target" % outcome.failure)
    if not report_is_complete(outcome.text):
        return ("the reviewer's final message carried no report block (neither a finding line "
                "nor NO FINDINGS); it ended on prose or on a hook's reply instead",
                "the reviewer produced no report; re-run this target")
    return None


def store_report(path, name, out):
    """Write a reviewer's output as the report for `name`, and say so when it is not one.

    `out` is a RunnerOutcome or, from an injected runner, a bare string. Two different causes leave
    no report, and the marker names which one it was so triage starts in the right place: the run
    itself failed (the CLI exited non-zero, timed out, or was not found), or it succeeded and ended
    on something other than the report. The second is how a Stop hook's decision review once
    replaced 6 of 47 reports, one of them a target whose transcript carried 9 findings; reviewers
    now run with hooks disabled, but a reviewer can still end on prose.

    A missing report is itself a defect, so it is recorded as ONE finding: the run summary then
    cannot call the target clean, and the raw reply is kept underneath because it is the only copy
    outside the reviewer's transcript.
    """
    outcome = _as_outcome(out)
    body = outcome.text
    reason = _missing_reason(outcome)
    if reason:
        body = ("%s %s. Raw output kept below.\nFINDING: REPORT-MISSING | %s | %s\n\n"
                % (REPORT_MISSING_MARKER, reason[0], name, reason[1])) + body
    Path(path).write_text(body, encoding="utf-8")
    return body


def count_by_class(text):
    """Findings per class, so a prompt that stopped producing a class is visible."""
    out = {c: 0 for c in SCRIPT_CLASSES}
    for cls, _path in _FINDING_RX.findall(text or ""):
        out[cls] = out.get(cls, 0) + 1
    return out


def evidence_problems(text, room):
    """Every EXHIBIT line that does not match its file at its stated line number.

    The skill sweep needs a human to `grep -F` each quote; at 134 targets that does not happen, so
    the same rule is enforced here mechanically. The result is APPENDED to the report and never used
    to delete a finding: deleting hides a reviewer that is malfunctioning, and the count of
    unverifiable findings is itself the signal for whether the prompt is working.

    A counted finding line that does not follow the `FINDING: <CLASS> | <path> | <claim>` format is
    reported too, and its exhibits are left unchecked rather than checked against the file of the
    finding before it."""
    room = Path(room)
    problems, current, cache = [], None, {}
    for raw in physical_lines(text):
        head = _FINDING_RX.match(raw)
        if head:
            current = head.group(2).rsplit(":", 1)[0] if ":" in head.group(2) else head.group(2)
            current = current.strip()
            continue
        if _FINDING_LINE_RX.match(raw):
            problems.append("finding line is not in the FINDING: <CLASS> | <path> | <claim> "
                            "format, so its exhibits were not checked: %s" % raw.strip()[:120])
            current = None
            continue
        hit = _EXHIBIT_LINE_RX.match(raw)
        if not hit or current is None or not raw.strip():
            continue
        n, body = int(hit.group(1)), hit.group(2)
        if current not in cache:
            path = room / current
            try:
                cache[current] = physical_lines(_read_text(path))
            except OSError:
                cache[current] = None
        lines = cache[current]
        if lines is None:
            problems.append("%s: no such file in the room" % current)
        elif n < 1 or n > len(lines):
            problems.append("%s:%d: line number past end of file (%d lines)" % (current, n, len(lines)))
        elif lines[n - 1].rstrip() != body.rstrip():
            problems.append("%s:%d: exhibit does not match the file" % (current, n))
    return problems


def _refuse_input_inside(room, sources):
    """Raise RoomError when a source is the room copy or lies inside it.

    A fresh run deletes `<room_root>/plugin` before copying into it, so a source there - most often
    an earlier room copy handed back as `--plugin` - was destroyed and the copy then failed on a
    path that no longer existed. Compared as resolved paths, never as strings, so a sibling named
    `plugin-src` is not mistaken for a child."""
    target = Path(room).resolve()
    for src in sources:
        if not src:
            continue
        resolved = Path(src).resolve()
        if resolved == target or target in resolved.parents:
            raise RoomError(
                "%s lies inside the room copy %s, which a fresh run deletes before copying - pass a "
                "source outside the room, or --reuse-room to review the existing copy" % (src, target))


def _refuse_room_inside(room_root, sources):
    """Raise RoomError when the room root is a source or lies inside one.

    The opposite nesting to `_refuse_input_inside`, and worse: the copy then contains the room it
    is being written into, so copytree recursed until the path was too long and left that runaway
    tree INSIDE the source; with --reuse-room the reviewers would read, and the reports land in,
    the tree under audit. Refused before anything is created, whatever --reuse-room says."""
    target = Path(room_root).resolve()
    for src in sources:
        if not src:
            continue
        resolved = Path(src).resolve()
        if resolved == target or resolved in target.parents:
            raise RoomError(
                "the room %s lies inside the source %s, so the copy would contain the room itself "
                "- pass a --room outside the source" % (target, resolved))


def prepare_room(plugin_src, room_root, reuse=False):
    """Copy the plugin into `<room_root>/plugin` and make `<room_root>/reports`. Returns the copy.

    The room belongs OUTSIDE the knowledge tree: a reviewer whose cwd sits inside it also picks up
    the tree's CLAUDE.md cascade, which is a second contamination route on top of recall."""
    _refuse_room_inside(room_root, (plugin_src,))
    room_root = Path(room_root)
    room = room_root / "plugin"
    if room.exists() and not reuse:
        _refuse_input_inside(room, (plugin_src,))
    (room_root / "reports").mkdir(parents=True, exist_ok=True)
    if room.exists() and not reuse:
        shutil.rmtree(room)
    if not room.exists():
        shutil.copytree(Path(plugin_src), room,
                        ignore=shutil.ignore_patterns(".skillwriter", "__pycache__", "*.pyc"))
    return room


def room_manifest(room):
    """sha256 per file in the room, so a reviewer that edits it is caught.

    A reviewer that "fixes" a shared module makes every later reviewer of an importing file review a
    different program, and nothing else would show it."""

    import hashlib  # noqa: PLC0415 - slow to import, so loaded where it is used

    room = Path(room)
    out = {}
    for path in sorted(_rglob_no_junction(room, "*")):
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        out[path.relative_to(room).as_posix()] = digest
    return out


def manifest_drift(before, after):
    """What changed between two `room_manifest` snapshots, as sorted human lines."""
    out = []
    for rel in sorted(set(before) | set(after)):
        if rel not in after:
            out.append("REMOVED %s" % rel)
        elif rel not in before:
            out.append("ADDED   %s" % rel)
        elif before[rel] != after[rel]:
            out.append("CHANGED %s" % rel)
    return out


# Loaded on top of the user's settings for every reviewer. Without it each reviewer inherits every
# hook the user has - their own and every installed plugin's: measured on CLI 2.1.282, one headless
# `claude -p` ran 16 of them (5 SessionStart, 4 UserPromptSubmit, 7 Stop). The Stop hooks replaced
# the final message, which is the report (6 of 79 in one sweep); the SessionStart hooks wrote
# CLAUDE.md, CLAUDE.local.md and .remember/ into the room every reviewer shares; and the
# UserPromptSubmit recall hook is the memory contamination the room exists to keep out. With this
# setting the same probe ran none and the room stayed empty.
REVIEWER_SETTINGS = '{"disableAllHooks":true}'

# Reviewers judge finished work, so they run on opus at effort medium (the review rule in
# bitranox:process-agents-subagent-driven-development "Review dispatches"). Naming the effort here
# overrides the session or settings default, which is often higher.
REVIEWER_EFFORT = "medium"


def reviewer_command(exe, model):
    """argv for one headless reviewer: print mode, the model, effort medium, every hook switched off."""
    return [exe, "-p", "--model", model, "--effort", REVIEWER_EFFORT,
            "--settings", REVIEWER_SETTINGS]


def _subprocess_runner(prompt, cwd, model, timeout):
    """Default reviewer: a headless `claude -p` whose cwd is the clean room. Returns RunnerOutcome.

    The executable is resolved with shutil.which, because on Windows CreateProcess finds only an
    `.exe` and an npm install of the CLI is `claude.cmd`. `encoding` is explicit: `text=True` alone
    decodes with the machine's locale codec, which on a non-UTF-8 Windows returns stdout=None from a
    reader thread and raises on POSIX."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    exe = shutil.which("claude")
    if not exe:
        return RunnerOutcome("", "the claude CLI was not found on PATH")
    try:
        proc = subprocess.run(reviewer_command(exe, model), cwd=str(cwd), input=prompt,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return RunnerOutcome("(TIMEOUT after %ss)" % timeout, "timed out after %ss" % timeout)
    except OSError as exc:
        return RunnerOutcome("", "claude could not be launched: %s" % exc)
    stdout, stderr = (proc.stdout or "").strip(), (proc.stderr or "").strip()
    text = stdout or ("(no stdout) " + stderr[:400])
    if proc.returncode == 0:
        return RunnerOutcome(text, "")
    if stdout and stderr:
        text += "\n(stderr) " + stderr[:400]
    return RunnerOutcome(text, "claude exited %d" % proc.returncode)


def audit_one(name, room, reports_dir, model="opus", timeout=900, prefix="bitranox",
              runner=_subprocess_runner, decisions=""):
    """Review one skill and write its report. `runner` is the injectable reviewer seam;
    `decisions` is the skill's declined list for the prompt (`decision_brief`)."""
    project_local = (Path(room) / REPO_MANIFEST).is_file()
    out = runner(build_prompt(name, prefix, project_local, decisions), room, model, timeout)
    path = Path(reports_dir) / ("%s.audit.txt" % name)
    stored = store_report(path, name, out)
    return name, count_findings(stored)


def audit_one_script(target, room, reports_dir, model="opus", timeout=1500, prefix="bitranox",
                     runner=_subprocess_runner, prepass=None, leads=None):
    """Review one script and write its report, with the evidence post-pass appended."""
    rel, kind = target
    anchors = doc_anchors(room, rel, kind)
    prompt = build_script_prompt(
        rel, kind,
        anchors=anchors,
        mentions=mention_block(room, rel, anchors),
        registration=hook_registration(room, rel) if kind in (KIND_HOOK, KIND_SHIM) else None,
        tests=sibling_tests(room, rel),
        prepass=(prepass or {}).get(rel, ()),
        leads=(leads or {}).get(rel, ()),
        prefix=prefix,
    )
    out = _as_outcome(runner(prompt, room, model, timeout))
    problems = evidence_problems(out.text, room)
    if problems:
        out = out._replace(text=out.text + "\n\nUNVERIFIABLE EVIDENCE:\n"
                           + "\n".join("  " + p for p in problems) + "\n")
    stored = store_report(Path(reports_dir) / ("%s.audit.txt" % report_stem(rel)), rel, out)
    return rel, count_findings(stored)


def prepare_room_from_skills(skills_dir, room_root, hooks_dir=None, reuse=False):
    """Stage a loose `skills/` dir as a plugin-shaped room. Returns the room's plugin dir.

    `prepare_room` copies the WHOLE plugin dir, which is right for a plugin and ruinous for a
    skills dir whose parent is `~/.claude`: reviewing two personal skills would copy gigabytes of
    transcripts, caches and installed plugins. Stage only what a reviewer reads."""
    _refuse_room_inside(room_root, (skills_dir, hooks_dir))
    room_root = Path(room_root)
    room = room_root / "plugin"
    if room.exists() and not reuse:
        _refuse_input_inside(room, (skills_dir, hooks_dir))
    (room_root / "reports").mkdir(parents=True, exist_ok=True)
    if room.exists() and not reuse:
        shutil.rmtree(room)
    room.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns(".skillwriter", "__pycache__", "*.pyc", ".pytest_cache", ".git")
    if not (room / "skills").exists():
        shutil.copytree(Path(skills_dir), room / "skills", ignore=ignore)
    if hooks_dir and Path(hooks_dir).is_dir() and not (room / "hooks").exists():
        shutil.copytree(Path(hooks_dir), room / "hooks", ignore=ignore)
    repo = owning_repo(skills_dir)
    if repo is not None:
        # Paths only: the room stays clean of repo content, yet a repo-relative path the skill
        # names can be told apart from one that does not exist.
        (room / REPO_MANIFEST).write_text("\n".join(repo_paths(repo)) + "\n", encoding="utf-8")
    else:
        # A reused room may hold the manifest of an earlier project review.
        (room / REPO_MANIFEST).unlink(missing_ok=True)
    return room


def _run_pool(jobs, items, work, log):
    """Run `work` over `items` at `jobs` concurrency, logging each result. Returns {key: count}."""

    import concurrent.futures as cf  # noqa: PLC0415 - slow to import, so loaded where it is used

    results = {}
    with cf.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        futs = {ex.submit(work, item): item for item in items}
        for fut in cf.as_completed(futs):
            key, n = fut.result()
            results[key] = n
            log("%-52s %s" % (key, "clean" if not n else "%d finding(s)" % n))
    return results


def audit_all(plugin_src, room_root, model="opus", jobs=6, timeout=900, only=(),
              prefix="bitranox", reuse=False, runner=_subprocess_runner, log=print,
              skills_dir=None, hooks_dir=None):
    """Audit every selected skill. Returns {skill: finding_count}."""
    if skills_dir:
        room = prepare_room_from_skills(skills_dir, room_root, hooks_dir, reuse=reuse)
    else:
        room = prepare_room(plugin_src, room_root, reuse=reuse)
    reports = Path(room_root) / "reports"
    names = skill_names(room, only)
    if not names:
        raise NothingSelected("no skill in %s matches the selection %s" % (room, _shown(only)))
    log("auditing %d skill(s) in %s with %d job(s)" % (len(names), room, jobs))
    # The ledgers stay in the source: the room is copied without `.skillwriter/`.
    skills_src = Path(skills_dir) if skills_dir else Path(plugin_src) / "skills"
    briefs = {n: decision_brief(skills_src, n, Path(room) / "hooks", log) for n in names}
    results = _run_pool(jobs, names,
                        lambda n: audit_one(n, room, reports, model, timeout, prefix, runner,
                                            briefs[n]), log)
    log("DONE: %d finding(s) across %d skill(s)" % (sum(results.values()), len(names)))
    return results


def _default_prepass(room, targets):
    """The real pre-pass over the room, as (facts, leads, summary)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import script_prepass  # noqa: PLC0415 - sibling script, resolved from this file's own dir
    vendored = script_prepass.vendored_targets(sys.modules[__name__], room)
    return script_prepass.run_prepass(room, targets, vendored=vendored)


def _prepass_maps(room, targets, log=print, compute=None):
    """The deterministic pre-pass, run over the same room the reviewers read.

    Computed HERE rather than handed down from `main()`, because it was handed down from nowhere:
    `prepass=` was threaded through three signatures and no caller ever supplied one, so every
    reviewer read "(nothing - the pre-pass found no mechanical hits here)" while the pre-pass sat
    unused and 133 reviewers re-derived the same 28 lines. A producer with no consumer passes its
    own unit tests. The parameters stay, as the injection seam the tests use.

    RAISES rather than degrading. Fail-open is wrong here specifically because the degraded output
    is INDISTINGUISHABLE from success: an empty map renders as "the pre-pass found no mechanical
    hits here", so a broken pre-pass would send every reviewer out to re-derive the same hits at
    full price, and the only trace would be one NOTE scrolling past in a run that prints hundreds.
    A hook fails open because a wedged turn is worse than a missed check; a sweep is the opposite
    trade - it is long, it is paid for per target, and it is trivial to restart.

    `compute` is the injection seam, defaulting to the real pre-pass - the same shape as `runner`
    here and `run` in script_prepass. Injected rather than reached for directly so the abort path
    can be tested with a collaborator that genuinely fails: a broken ROOM does not raise (rglob
    over a non-directory returns empty), so a fixture built that way asserts nothing."""
    compute = _default_prepass if compute is None else compute
    try:
        facts, leads, summary = compute(room, targets)
    except Exception as exc:
        raise RuntimeError(
            "the pre-pass could not run over %s (%s) - refusing to start the sweep, because every "
            "reviewer would be told nothing is already known and would re-derive it" % (room, exc)
        ) from exc
    for line in summary:
        log("  pre-pass: " + line)
    return facts, leads


def audit_scripts(plugin_src, room_root, model="opus", jobs=4, timeout=1500, only=(),
                  prefix="bitranox", reuse=False, runner=_subprocess_runner, log=print,
                  kinds=(), include_vendored=False, skip_existing=False, prepass=None,
                  leads=None):
    """Audit every selected script. Returns {rel: finding_count}.

    A sibling of `audit_all` rather than a mode flag on it: `audit_all` already takes twelve
    parameters whose positional order is baked into `main()` and into the existing tests, and
    inserting anything before `runner` would silently shift a caller's `only` into `prefix`."""
    room = prepare_room(plugin_src, room_root, reuse=reuse)
    reports = Path(room_root) / "reports"
    targets = script_targets(room, only, include_vendored, kinds, log)
    if not targets:
        raise NothingSelected("no script in %s matches the selection %s"
                              % (room, _shown(tuple(only) + tuple(kinds))))
    if skip_existing:
        keep = []
        for rel, kind in targets:
            report = reports / ("%s.audit.txt" % report_stem(rel))
            # Non-empty is not reviewed: a clobbered report is non-empty by construction, which is
            # how a resume skipped precisely the targets that never got a report.
            if report.is_file() and report_is_complete(report.read_text(encoding="utf-8")):
                continue
            keep.append((rel, kind))
        log("resuming: %d of %d target(s) still need a reviewer" % (len(keep), len(targets)))
        targets = keep
    if prepass is None and leads is None:
        prepass, leads = _prepass_maps(room, targets, log)
    log("auditing %d script(s) in %s with %d job(s)" % (len(targets), room, jobs))
    before = room_manifest(room)
    results = _run_pool(jobs, targets,
                        lambda t: audit_one_script(t, room, reports, model, timeout, prefix,
                                                   runner, prepass, leads), log)
    drift = manifest_drift(before, room_manifest(room))
    if drift:
        log("WARNING: the room changed under the sweep - later reviewers read a different program:")
        for line in drift[:20]:
            log("  " + line)
    by_class = {c: 0 for c in SCRIPT_CLASSES}
    for rel, _kind in targets:
        report_path = reports / ("%s.audit.txt" % report_stem(rel))
        if not report_path.is_file():
            continue
        for cls, n in count_by_class(report_path.read_text(encoding="utf-8")).items():
            by_class[cls] = by_class.get(cls, 0) + n
    breakdown = ", ".join("%s=%d" % (c, n) for c, n in by_class.items() if n)
    log("DONE: %d finding(s) across %d script(s)%s"
        % (sum(results.values()), len(targets), " (%s)" % breakdown if breakdown else ""))
    return results


def _tolerant_stdio():
    """Replace, rather than crash on, a character the console cannot encode.

    A cp1252 Windows console cannot print most skill or path names outside Latin-1, and the crash
    lands after the reviewers have been paid for. A stream that cannot be reconfigured is left as
    it is."""
    for stream in (sys.stdout, sys.stderr):
        if not isinstance(stream, io.TextIOWrapper):
            continue
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def _parser():
    ap = argparse.ArgumentParser(
        description="Audit shipped skills or scripts in a clean room.",
        epilog="Exit codes: 0 every target has a report; 2 at least one target has no report (its "
               "reviewer could not run or gave no report block; its report file says why), or "
               "refused or crashed before a verdict. Findings live in the reports, never in the "
               "exit code, so 1 is never returned.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--plugin", help="the plugin dir to audit (holds skills/, hooks/)")
    src.add_argument("--skills-dir", dest="skills_dir",
                     help="a loose skills/ dir to audit (skill sweep only) - staged into the room "
                          "on its own, so a huge parent like ~/.claude is never copied")
    ap.add_argument("--hooks-dir", dest="hooks_dir", default="",
                    help="with --skills-dir: a hooks dir to stage alongside, so a skill's "
                         "reference to a sibling hook still resolves in the room")
    ap.add_argument("--room", required=True, help="clean-room root, OUTSIDE the knowledge tree")
    ap.add_argument("--model", default="",
                    help="reviewer model (default opus); every reviewer runs at effort medium")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=0)
    ap.add_argument("--only", default="", help="comma-separated skill names, or path substrings "
                                               "in --scripts mode; else all")
    ap.add_argument("--prefix", default="bitranox", help="the plugin's skill namespace")
    ap.add_argument("--reuse-room", action="store_true", help="keep an existing plugin copy")
    ap.add_argument("--scripts", action="store_true",
                    help="review shipped scripts instead of skills")
    ap.add_argument("--kind", action="append", default=[],
                    choices=(KIND_HOOK, KIND_HOOK_LIB, KIND_SHIM, KIND_SKILL_SCRIPT, KIND_JS),
                    help="with --scripts: restrict to one kind (repeatable) - this is how a "
                         "134-target run becomes survivable slices")
    ap.add_argument("--include-vendored", action="store_true",
                    help="with --scripts: also review demos/ and examples/ (upstream sample code, "
                         "excluded by default because a fix there diverges from upstream)")
    ap.add_argument("--skip-existing", action="store_true",
                    help="with --scripts: skip a target that already has a complete report (a "
                         "FINDING: line or NO FINDINGS); a missing report, or one marked REPORT "
                         "MISSING, is reviewed again. The resume switch. Works alone; add "
                         "--reuse-room to review the same room copy the earlier reports read")
    ap.add_argument("--list", action="store_true",
                    help="print what a run with the same arguments would review, and exit "
                         "without spending a reviewer")
    return ap


def _list(args, only):
    """Print what a run with these arguments would review. Returns the exit code.

    The room copy is what a run reviews only under --reuse-room; otherwise a run deletes it and
    copies the source afresh, so previewing the old copy undercounts every file added since."""
    _refuse_room_inside(args.room, (args.plugin, args.skills_dir, args.hooks_dir))
    room = Path(args.room) / "plugin"
    reuse = args.reuse_room and room.is_dir()
    if args.scripts:
        targets = script_targets(room if reuse else Path(args.plugin), only, args.include_vendored,
                                 tuple(args.kind))
        for rel, kind in targets:
            print("%-12s %-58s -> %s" % (kind, rel, report_stem(rel)))
        print("TOTAL: %d script(s)" % len(targets))
        count = len(targets)
    else:
        if reuse:
            names = skill_names(room, only)
        elif args.skills_dir:
            names = skills_in(args.skills_dir, only)
        else:
            names = skill_names(args.plugin, only)
        for name in names:
            print(name)
        print("TOTAL: %d skill(s)" % len(names))
        count = len(names)
    if not count:
        print("audit_skills: nothing matches the selection", file=sys.stderr)
        return 2
    return 0


def missing_reports(reports_dir, stems):
    """The report stems whose stored report is absent or carries the missing-report marker."""
    out = []
    for stem in stems:
        try:
            text = (Path(reports_dir) / ("%s.audit.txt" % stem)).read_text(encoding="utf-8")
        except OSError:
            out.append(stem)
            continue
        if report_missing(text):
            out.append(stem)
    return sorted(out)


def _sweep(args, only):
    """Run the selected sweep. Returns 0 when every target has a report, else 2: a target with
    no report is one whose reviewer could not run (the CLI missing, a timeout, a crash, a reply
    with no report block), so nothing was judged - 'could not run', not a 'no' about the skill."""
    if args.scripts:
        results = audit_scripts(args.plugin, args.room, args.model or "opus", args.jobs or 4,
                                args.timeout or 1500, only, args.prefix, args.reuse_room,
                                kinds=tuple(args.kind), include_vendored=args.include_vendored,
                                skip_existing=args.skip_existing)
        stems = [report_stem(rel) for rel in results]
    else:
        results = audit_all(args.plugin, args.room, args.model or "opus", args.jobs or 6,
                            args.timeout or 900, only, args.prefix, args.reuse_room,
                            skills_dir=args.skills_dir, hooks_dir=args.hooks_dir)
        stems = list(results)
    missing = missing_reports(Path(args.room) / "reports", stems)
    if missing:
        print("audit_skills: %d target(s) have no report; each report file says why: %s"
              % (len(missing), ", ".join(missing)), file=sys.stderr)
        return 2
    return 0


# Flags only one mode can honour: (flag, attribute, the mode that honours it, is it that mode?).
# Every other mode used to accept and ignore them, so `--kind hook` without --scripts reviewed
# every skill. A new mode-bound flag goes here, and the refusal follows.
_MODE_BOUND_FLAGS = (
    ("--kind", "kind", "--scripts", lambda a: a.scripts),
    ("--skip-existing", "skip_existing", "--scripts", lambda a: a.scripts),
    ("--include-vendored", "include_vendored", "--scripts", lambda a: a.scripts),
    ("--hooks-dir", "hooks_dir", "--skills-dir", lambda a: bool(a.skills_dir)),
)


def mode_conflicts(args):
    """One message per mode-bound flag given in a mode that would ignore it."""
    return ["%s is honoured only with %s; this run would ignore it" % (flag, needs)
            for flag, attr, needs, honoured in _MODE_BOUND_FLAGS
            if getattr(args, attr) and not honoured(args)]


def main(argv=None):
    import traceback  # noqa: PLC0415 - slow to import, so loaded where it is used

    _tolerant_stdio()
    ap = _parser()
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if args.scripts and args.skills_dir:
        ap.error("--scripts needs --plugin: a loose --skills-dir is staged for the skill sweep only")
    conflicts = mode_conflicts(args)
    if conflicts:
        ap.error("; ".join(conflicts))
    only = tuple(s.strip() for s in args.only.split(","))
    try:
        return _list(args, only) if args.list else _sweep(args, only)
    except (RoomError, NothingSelected) as exc:
        print("audit_skills: %s" % exc, file=sys.stderr)
        return 2
    except Exception:
        traceback.print_exc()
        print("audit_skills: crashed before a verdict (exit 2)", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
