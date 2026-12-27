#!/usr/bin/env python3
"""Audit the skills and hooks that no plugin ships.

`targets` answers the only question worth asking before spending reviewers: which dirs is this
allowed to touch? The same shipped skill is reachable at the source checkout, the marketplace
clone and the version cache at once, and ten tool repos in the tree ship mirrored twins. Reviewing
those is wasted work; EDITING one outside the mirror ritual manufactures the drift the marketplace
CLAUDE.md exists to prevent. So run `targets` and read it before running anything else.

    audit_local.py targets [--root DIR ...] [--no-personal] [--home DIR] [--json]
    audit_local.py check   [--root DIR ...] [--no-personal] [--home DIR]
                           [--shipped SKILLS_DIR] [--json]

Exit codes are format-independent, and the two verbs answer OPPOSITE questions with the same
numbers - do not wire CI off one of them expecting the other:

    targets   0 = targets found      1 = none found        2 = error
    check     0 = no findings        1 = findings found    2 = error

So `check` exiting 0 is the CLEAN result, and it exits 0 over an empty tree too (0 findings
across 0 targets) - run `targets` first if you need to know anything was in scope at all.

Two kinds of content are judged by their real owner rather than as yours. A skill whose scripts
declare PEP 723 inline `dependencies` has its tests collected WITH them (the tool runs under
`uv run`, which provides them), so a suite is not called dead for lacking deps only the checker's
interpreter misses. And `~/.claude/skills/synced/` is the claude.ai account skill sync: it is not
audited and is listed under `skipped` as externally owned - a defect there is fixed in claude.ai,
where those skills come from, not in the local copy. `~/.claude/skills/.trash/` is Claude Code's
own trash of removed skills: harness state, not audited, listed under `skipped` the same way.

Error (2) is anything that leaves the answer about a tree that was not read: a --root, --home or
--shipped that is not a directory (both verbs refuse it), a directory the walk could not list
(still reported, as `unlistable`, so it never reads as clean), or a crash. Under --json the
{ok, command, data, skipped} envelope is printed on every exit, with ok false on a 2.
"""

import argparse
import fnmatch
import io
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hooks"))

import harness_checks as hc  # noqa: E402


def gather(roots, home=None, personal=True, unlistable=None):
    """(selected, skipped) for `roots`, where each skipped entry carries the reason it was cut.

    A directory the walk could not list is a skipped entry too, and is also appended to
    `unlistable` as (path, reason) when a list is passed: an unreadable subtree otherwise reads
    exactly like one holding nothing."""
    errors = []
    candidates = hc.discover_candidates(roots, home=home, personal=personal, errors=errors)
    selected = hc.select_targets(candidates, home=home)
    chosen = set(selected)
    skipped = []
    for candidate in candidates:
        if candidate in chosen:
            continue
        reason = hc.skip_reason(candidate, home=home) or "duplicate checkout of a selected target"
        skipped.append({"path": str(candidate), "reason": reason})
    # Plugin-owned dirs are not `.claude/skills`-shaped, so they are never candidates and would
    # leave the skipped list empty - making a correctly-scoped run indistinguishable from a walk
    # that found nothing. Name them explicitly.
    for owned in hc.discover_shipped(roots, home=home, errors=errors):
        skipped.append({"path": str(owned),
                        "reason": hc.skip_reason(owned, home=home) or "shipped by a plugin"})
    seen = set()
    for path, why in errors:                  # both walks meet the same dir; report it once
        if path in seen:
            continue
        seen.add(path)
        skipped.append({"path": path, "reason": "cannot list, not audited: %s" % why})
        if unlistable is not None:
            unlistable.append((path, why))
    skipped.sort(key=lambda entry: entry["path"])
    return selected, skipped


def _home(args):
    """The home dir to treat as the machine's own, defaulting to the real one.

    Overridable so a run can be aimed at a fixture: without it, auditing a sandbox silently mixes
    in findings about the operator's actual `~/.claude`, and the report reads as if they came from
    the tree under test. With --home the config dir is `<home>/.claude`; without it, None, and
    the config dir follows CLAUDE_CONFIG_DIR (`harness_checks.claude_dir`)."""
    return Path(args.home) if getattr(args, "home", "") else None


def _envelope(selected, skipped, ok=True):
    return {
        "ok": ok,
        "command": "targets",
        "data": {"targets": [str(p) for p in selected], "count": len(selected)},
        "skipped": skipped,
    }


def _refusal(command, error):
    """The envelope a --json caller gets on an exit 2: ok false, and still the four keys."""
    return {"ok": False, "command": command, "data": {}, "skipped": [], "error": error}


def render_text(selected, skipped, out):
    """Human rendering. The skipped block is not noise - it is the proof the filter ran."""
    if selected:
        print("targets (%d):" % len(selected), file=out)
        for path in selected:
            print("  %s" % path, file=out)
    else:
        print("targets: none", file=out)
    if skipped:
        print("\nskipped (%d):" % len(skipped), file=out)
        for entry in skipped:
            print("  %s\n      %s" % (entry["path"], entry["reason"]), file=out)


def cmd_targets(args, out=None, err=None):
    """Print the selection and return its exit code."""
    out = out or sys.stdout
    err = err or sys.stderr
    if _refuse_missing_paths(args, "targets", out, err):
        return 2
    unlistable = []
    selected, skipped = gather([Path(r) for r in args.root], home=_home(args),
                               personal=not args.no_personal, unlistable=unlistable)
    for path, why in unlistable:
        print("warning: cannot list, not audited: %s: %s" % (path, why), file=err)
    if args.json:
        print(json.dumps(_envelope(selected, skipped, ok=not unlistable), indent=2), file=out)
    else:
        render_text(selected, skipped, out)
    # A dir the walk could not list makes the answer incomplete: it is unreadable input (2), so
    # "none found" and "found some" are both claims about a tree that was not fully read.
    if unlistable:
        return 2
    return 0 if selected else 1


# The claude.ai account skill sync: skills a user created or enabled on claude.ai, synced into
# the personal skills dir per account. Nothing local owns them.
SYNCED_DIRNAME = "synced"
SYNCED_REASON = ("claude.ai account skill sync (externally owned): report only - fix a defect "
                 "there in claude.ai, where those skills come from, not in the local copy")
# Claude Code's own trash: a removed skill is moved into a per-removal subdir here. It is harness
# state, not a personal skill, and deleting it to clear a finding would touch what nobody asked for.
TRASH_DIRNAME = ".trash"
TRASH_REASON = ("Claude Code's trash of removed skills (harness state): not audited, and not "
                "yours to delete to clear a finding")

# PEP 723: `# /// script` ... `# ///`, every line in between a comment holding TOML.
_PEP723_RX = re.compile(r"(?m)^# /// script\s*$\s(?P<body>(^#(| .*)$\s)+)^# ///\s*$")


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


def pep723_dependencies(skill):
    """The sorted union of the `dependencies` every PEP 723 script in `skill` declares (tests/
    excluded), or [] when none does. A block that is not valid TOML declares nothing: this feeds a
    retry, and guessing at a broken block would only change which error the retry reports."""

    import tomllib  # noqa: PLC0415 - slow to import, so loaded where it is used

    deps = set()
    for script in sorted(_rglob_no_junction(Path(skill), "*.py")):
        if "tests" in script.relative_to(skill).parts or "__pycache__" in script.parts:
            continue
        try:
            text = script.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        match = _PEP723_RX.search(text)
        if not match:
            continue
        toml = "".join(line[2:] if line.startswith("# ") else line[1:]
                       for line in match.group("body").splitlines(keepends=True))
        try:
            declared = tomllib.loads(toml).get("dependencies", [])
        except tomllib.TOMLDecodeError:
            continue
        deps.update(d for d in declared if isinstance(d, str))
    return sorted(deps)


def _under(path, roots):
    path = Path(path).resolve()
    return any(path == r or r in path.parents for r in roots)


def check_skills(target, shipped=None, *, external=(), collect=hc.uncollectable_tests):
    """Deterministic findings for one skills dir, as (check name, message) pairs.

    `external` names dirs inside `target` that something else owns (the account skill sync);
    they are not audited. `collect` is the test-collection check, a seam for tests."""
    target = Path(target)
    skip = tuple(Path(e).resolve() for e in external)
    found = [("frontmatter", m) for m in hc.frontmatter_problems(target)]
    skills = [d for d in sorted(target.iterdir()) if d.is_dir() and not _under(d, skip)]
    found += [("tests-missing", "%s ships a .py but carries no test" % p.name)
              for p in hc.packages_missing_tests(skills)]
    for skill in skills:
        for path, error, unmeasured in collect(skill / "tests",
                                               extra_deps=tuple(pep723_dependencies(skill))):
            check = "tests-unmeasured" if unmeasured else "tests-uncollectable"
            found.append((check, "%s: %s" % (path, error)))
    for name, twin, ratio in hc.unmanaged_twins(target, shipped or {}):
        found.append(("unmanaged-twin",
                      "%s duplicates the shipped skill %s (description match %.0f%%) and no "
                      "mirror gate covers the pair" % (name, twin, ratio * 100)))
    found += [("graveyard", "%s: %s" % (p, why)) for p, why in hc.graveyard_entries(target)
              if not _under(p, skip)]
    return found


_BOM = b"\xef\xbb\xbf"


def settings_problem(path):
    """Why a settings file cannot be read for its hooks, or None when it can.

    The answer is `harness_checks.hook_registrations`' own refusal, so there is ONE shape rule: a
    second copy here passed a non-string hook command that the registration check then refused,
    and the audit crashed behind a screen that had called the file fine. A file that cannot be
    read for its hooks has to be named, because the registration check alone would read it as
    registering nothing and report the harness it breaks as clean."""
    try:
        hc.hook_registrations(path)
    except hc.SettingsUnreadable as exc:
        return exc.reason
    return None


def settings_bom(path):
    """True when a settings file opens with a UTF-8 byte-order mark.

    Stated as a fact about the file, not about Claude Code: whether Claude Code loads such a file
    has not been measured here. This audit's reader decodes through the BOM, so the file's
    registrations are still checked either way."""
    try:
        with open(path, "rb") as handle:
            return handle.read(len(_BOM)) == _BOM
    except OSError:
        return False                              # settings_problem names an unreadable file


def _settings_findings(settings, home):
    """(findings, registered paths) for the settings files: an unloadable file is one finding and
    contributes no registrations; a loadable one is checked for malformed entries (each skipped
    and named) and for registrations naming missing files."""
    found, loadable = [], []
    for path in settings:
        if settings_bom(path):
            found.append(("settings-bom", "%s starts with a UTF-8 byte-order mark. This audit reads "
                                          "through it; whether Claude Code does is not measured "
                                          "here, so re-save it without one rather than rely on "
                                          "either" % path))
        problem = settings_problem(path)
        if problem:
            found.append(("settings-unparseable", "%s: %s - none of its hook registrations could "
                                                   "be checked, and Claude Code (measured on "
                                                   "2.1.289) rejects a file of this shape whole"
                                                   % (path, problem)))
            continue
        loadable.append(path)
        for entry in hc.scan_hook_registrations(path)[1]:
            found.append(("settings-malformed-entry", "%s: %s. That entry registers nothing; the "
                                                       "file's other hooks still run (measured on "
                                                       "Claude Code 2.1.289) and are checked here"
                                                       % (path, entry)))
    for path in loadable:
        for event, _command, missing in hc.registration_problems(path, home=home):
            found.append(("registration", "%s (%s): command names %s, which does not exist - the "
                                          "hook silently never fires" % (path.name, event, missing)))
    return found, hc.registered_paths(loadable, home=home)


def _harness_owned_dirs(claude):
    """The dirs under `<claude>/skills` that something other than the user owns, in the order
    (account skill sync, Claude Code's trash): never audited as personal skills."""
    return (claude / "skills" / SYNCED_DIRNAME, claude / "skills" / TRASH_DIRNAME)


def check_personal(home=None, shipped_root=None):
    """Deterministic findings for the personal harness: registrations, hooks, tombstones, and any
    local hook or skill script the marketplace now ships too.

    The dedup half exists because contributing upstream is ASYNCHRONOUS for anyone without commit
    rights: the PR lands in a later session, so no session is standing at the contribution to retire
    the local copy when the twin finally appears. Every other check keeps passing - the file exists,
    it is registered, its tombstone is well formed - because none of them asks whether the plugin
    now ships the same thing."""
    claude, found = hc.claude_dir(home), []
    home = Path(home) if home is not None else Path.home()
    harness_owned = tuple(d.resolve() for d in _harness_owned_dirs(claude))
    if shipped_root:
        for local, twin, status in hc.duplicate_shipped_files(
                [claude / "hooks", claude / "skills"], shipped_root):
            if _under(local, harness_owned):
                continue
            if status == "identical":
                found.append(("duplicate-of-shipped",
                              "%s is byte-identical to the shipped %s. Retire the local copy "
                              "(delete it, or leave a tombstone naming the replacement) so there is "
                              "one source of truth, and repoint whatever still invokes the local "
                              "path." % (local, twin)))
            else:
                found.append(("duplicate-of-shipped",
                              "%s DIFFERS from the shipped %s. Do NOT delete it to dedup: read the "
                              "diff first and say which side holds what. If the local copy is ahead "
                              "(a fix, a wider scope), CONTRIBUTE that upstream and retire it only "
                              "once the improvement has landed - deduping here would throw the "
                              "improvement away. If the shipped copy is ahead, retire the local one."
                              % (local, twin)))
    settings = [p for p in sorted(claude.glob("settings*.json")) if p.is_file()]
    settings_found, registered = _settings_findings(settings, home)
    found += settings_found
    hooks_dir = claude / "hooks"
    found += [("orphan-hook", "%s is registered nowhere and is neither a library nor a tombstone"
               % p.name) for p in hc.orphan_scripts(hooks_dir, registered)]
    if hooks_dir.is_dir():
        for path in sorted(hooks_dir.iterdir()):
            if path.is_file() and path.suffix in (".py", ".sh") and hc.is_retired_shim(path):
                found += [("shim", "%s: %s" % (path.name, why))
                          for why in hc.shim_problems(path, registered, home=home)]
        # The hooks dir keeps its tests beside the scripts rather than per-skill, so the
        # collectability check has to be aimed at it explicitly or the loudest defect goes unseen.
        for path, error, unmeasured in hc.uncollectable_tests(hooks_dir / "tests"):
            check = "tests-unmeasured" if unmeasured else "tests-uncollectable"
            found.append((check, "%s: %s" % (path, error)))
        found += [("graveyard", "%s: %s" % (p, why)) for p, why in hc.graveyard_entries(hooks_dir)]
    # Deliberately shallow: ~/.claude holds gigabytes of transcripts and caches that are not
    # harness content, so only the parked-skills case is worth a top-level look.
    for path in sorted(claude.glob("*.bak")):
        if path.is_dir():
            count = sum(1 for _ in path.glob("*/SKILL.md"))
            found.append(("graveyard", "%s: parked dir holding %d skill(s)" % (path, count)))
    return found


def _missing_path_args(args):
    """One line per path argument naming a directory that does not exist.

    `check` must refuse these rather than skip them: a typo in --root audits nothing, one in
    --home audits an empty harness, and one in --shipped turns the duplicate checks off - and all
    three would otherwise print "clean" and exit 0."""
    named = [("--root", r) for r in args.root]
    named += [(flag, value) for flag, value in (("--home", args.home),
                                                ("--shipped", getattr(args, "shipped", "")))
              if value]
    return ["%s is not a directory: %s" % (flag, value) for flag, value in named
            if not Path(value).is_dir()]


def _refuse_missing_paths(args, command, out, err):
    """True (after saying why, and printing the envelope under --json) when a path argument names
    no directory - the same refusal for both verbs, so neither answers about a tree it never read."""
    missing = _missing_path_args(args)
    if not missing:
        return False
    for line in missing:
        print("error: %s" % line, file=err)
    if args.json:
        print(json.dumps(_refusal(command, "; ".join(missing)), indent=2), file=out)
    return True


def cmd_check(args, out=None, err=None):
    """Run every deterministic check over the selected targets and return an exit code."""
    out = out or sys.stdout
    err = err or sys.stderr
    if _refuse_missing_paths(args, "check", out, err):
        return 2
    unlistable = []
    selected, skipped = gather([Path(r) for r in args.root], home=_home(args),
                                personal=not args.no_personal, unlistable=unlistable)
    # resolve() first: "." has no parent of its own, and --shipped names a skills/ dir whose
    # PARENT is the plugin root that also holds hooks/.
    shipped_dir = Path(args.shipped).resolve() if args.shipped else None
    shipped = hc.shipped_descriptions(shipped_dir) if shipped_dir else {}
    results, total = [], 0
    for path, why in unlistable:
        total += 1
        results.append({"target": path, "findings": [
            {"check": "unlistable", "message": "cannot list, not audited: %s" % why}]})
    claude = hc.claude_dir(_home(args))
    external = _harness_owned_dirs(claude)
    if not args.no_personal:
        skipped += [{"path": str(d), "reason": reason}
                    for d, reason in zip(external, (SYNCED_REASON, TRASH_REASON)) if d.is_dir()]
    for target in selected:
        findings = check_skills(target, shipped, external=external)
        total += len(findings)
        results.append({"target": str(target),
                        "findings": [{"check": c, "message": m} for c, m in findings]})
    # The personal harness is a target in its own right, never a rider on ~/.claude/skills.
    # Hanging it off that target meant a home with broken hooks but no personal skill produced
    # no target at all, so the run printed "0 finding(s) across 0 target(s)" and exited 0 over
    # exactly the rot this check exists to find.
    if not args.no_personal:
        findings = check_personal(_home(args),
                                  shipped_root=shipped_dir.parent if shipped_dir else None)
        total += len(findings)
        results.append({"target": str(claude),
                        "findings": [{"check": c, "message": m} for c, m in findings]})
    if args.json:
        print(json.dumps({"ok": not unlistable, "command": "check",
                          "data": {"results": results, "finding_count": total},
                          "skipped": skipped}, indent=2), file=out)
    else:
        for entry in results:
            print("\n%s" % entry["target"], file=out)
            if not entry["findings"]:
                print("  clean", file=out)
            for finding in entry["findings"]:
                print("  [%s] %s" % (finding["check"], finding["message"]), file=out)
        print("\n%d finding(s) across %d target(s)" % (total, len(results)), file=out)
    del err
    # A dir the walk could not list is unreadable input: reported like a finding so it is never
    # read as clean, but the run did not audit everything it was pointed at, so it exits 2.
    if unlistable:
        return 2
    return 0 if total == 0 else 1


def build_parser():
    parser = argparse.ArgumentParser(description=(__doc__ or "audit_local").splitlines()[0])
    subs = parser.add_subparsers(dest="command", required=True)
    targets = subs.add_parser("targets", help="list the skill dirs no plugin ships, then exit")
    targets.add_argument("--root", action="append", default=[],
                         help="a tree to walk for project skills; repeatable")
    targets.add_argument("--no-personal", action="store_true",
                         help="leave ~/.claude/skills out (the per-tree pass does not own it)")
    targets.add_argument("--home", default="", help="treat this dir as the machine home "
                         "instead of the real one (aim a run at a fixture)")
    targets.add_argument("--json", action="store_true", help="machine-readable envelope")

    check = subs.add_parser("check", help="run every deterministic check over the targets")
    check.add_argument("--root", action="append", default=[],
                       help="a tree to walk for project skills; repeatable")
    check.add_argument("--no-personal", action="store_true",
                       help="leave ~/.claude out (the per-tree pass does not own it)")
    check.add_argument("--shipped", default="",
                       help="a shipped skills/ dir to compare descriptions against, so a local "
                            "copy of a marketplace skill is reported as an unmanaged twin")
    check.add_argument("--home", default="", help="treat this dir as the machine home "
                       "instead of the real one (aim a run at a fixture)")
    check.add_argument("--json", action="store_true", help="machine-readable envelope")
    return parser


def _tolerant_stdio():
    """Replace what the console encoding cannot carry instead of crashing on it: a Windows pipe
    is cp1252, and one CJK path would otherwise end the report with a traceback."""
    for stream in (sys.stdout, sys.stderr):
        if not isinstance(stream, io.TextIOWrapper):
            continue
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def main(argv=None):
    args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    _tolerant_stdio()
    try:
        return {"targets": cmd_targets, "check": cmd_check}[args.command](args)
    except Exception as exc:  # noqa: BLE001 - 1 means "findings"; a crash must never read as that
        error = "%s: %s" % (type(exc).__name__, exc)
        print("error: %s" % error, file=sys.stderr)
        if args.json:
            try:
                print(json.dumps(_refusal(args.command, error), indent=2))
            except Exception:  # noqa: BLE001 - the console itself may be what failed
                pass
        return 2


if __name__ == "__main__":
    sys.exit(main())
