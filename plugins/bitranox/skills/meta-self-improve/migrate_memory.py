#!/usr/bin/env python3
"""Migrate native Auto-memory stores into the curated slug store (pointer blocks + central bodies).

For each `~/.claude/projects/<slug>/memory/` store: resolve the slug back to its project directory,
curate its `MEMORY.md` + topic files into that project's curated store via the write engine, back up
out-of-tree first, and write a receipt so a re-run is idempotent and a crash resumes. Never deletes
the native store (it stays as the raw tier); never auto-commits any repo.

The slug encoding maps BOTH `/` and `.` to `-` (verified: `.../skills/.claude/worktrees` ->
`...-skills--claude-worktrees`), so reversing a slug is ambiguous. `resolve_slug` walks the filesystem,
trying each `-` as `/` (descend), `.`, or literal `-`, and keeps only candidates that EXIST. A unique
existing candidate resolves; ambiguous/none is PARKED and reported - never guessed.

Usage:
    migrate_memory.py --dry-run [--slug <s> ...]   # report the full touch-list, write nothing
    migrate_memory.py --apply   [--slug <s> ...]   # back up + migrate (idempotent via receipts)
    migrate_memory.py --restore <backup-dir>       # undo an --apply run from the dir it printed

The backup is taken before any write and covers everything the run can write: the anchor's
central store, each level's CLAUDE.local.md and CLAUDE.md, and the repo's git exclude file
(.git/info/exclude), where the ignore lines for the memory wiring go - the tracked .gitignore is
never written. It lives
under ~/.claude/self-improve-audit/backups/migrate-<ts>-<random>/ with a manifest.json;
`--restore` puts each path back byte for byte and removes what the run created. It restores the
state AS OF THE BACKUP, so anything written to those paths after the run is lost too.

Exit codes: 0 every entry placed (or would be) / every item restored; 1 the run acted but some
entries were not placed (a parked store, an entry the engine refused); 2 could not run, or could
not do all of it: a usage error (--dry-run with --apply, a malformed --redirect or one naming a
missing dir, a --slug with no native store, a --restore dir with no migration manifest), an
unreadable topic file, a level file or body the engine cannot read, a failed backup or write, an
item --restore could not put back, or an unexpected failure mid-run. 2 wins in a mixed run. Every
apply run still ends with the BACKUP line naming the undo dir when a backup was taken.

Pure standard library; ASCII output.
"""

import argparse
import io
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import NotRequired, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))
import claude_paths                      # noqa: E402
import self_improve_signals as sig       # noqa: E402
import memory_engine as ME               # noqa: E402
import reconcile_memory_index as R       # noqa: E402

_NON_ALNUM_RUN_RE = re.compile(r"[^A-Za-z0-9]+")

def _projects_dir():
    return claude_paths.config_dir() / "projects"


def _backups_dir():
    return claude_paths.audit_dir() / "backups"


def _parked_dir():
    return claude_paths.audit_dir() / "migration-unresolved"


# ---- slug -> path resolution (filesystem-guided; `/` and `.` both encode to `-`) ---------------

def _children(d):
    try:
        return set(os.listdir(d))
    except OSError:
        return set()


# Claude Code encodes a project path into its ~/.claude/projects directory name with
#     h1r(e) = e.replace(/[^a-zA-Z0-9]/g, "-")
#     qY(e)  = h1r(e).length <= 200 ? h1r(e) : h1r(e).slice(0, 200) + "-" + hash(e)
# (transcribed from the CLI binary, 2.1.240). EVERY non-alphanumeric collapses to "-", not just
# "/", "." and "_" as this decoder used to assume - so a component holding a space, "+" or "@"
# was undecodable. A Windows path needs no special case beyond its root: ":" and both slashes
# are non-alphanumeric, so C:\Users\bob and C:/Users/bob both encode to "C--Users-bob".
SLUG_MAX = 200
_DRIVE_SLUG_RX = re.compile(r"^([A-Za-z])--(.*)$")


def slug_root_and_tokens(slug):
    """Split a project slug into the filesystem root it starts from and its "-" separated tokens.

    Returns (None, []) for a slug that encodes neither an absolute POSIX path nor a drive path.
    """
    drive = _DRIVE_SLUG_RX.match(slug)
    if drive:
        return drive.group(1).upper() + ":\\", [t for t in drive.group(2).split("-")]
    if slug.startswith("-"):
        return "/", slug[1:].split("-")
    return None, []


def is_truncated_slug(slug):
    """True if the slug hit the 200-character cap, so its tail is a hash and cannot be decoded."""
    return len(slug) > SLUG_MAX


def resolve_slug(slug, max_candidates=8):
    """Every existing directory a `<slug>` could decode to.

    DFS with filesystem pruning: a "/" only descends into a real child, and a continuation only
    survives if a child STARTS with the partial component. The separators tried at each step are
    read off the real children rather than guessed, which is what makes any non-alphanumeric
    character decodable. Returns a de-duplicated list of absolute dir paths (realpath), capped.
    """
    if is_truncated_slug(slug):
        # The tail is a hash, so the walk cannot succeed - measured: the pre-change DFS also
        # returned [] here, because the hash tokens match no real child. Refusing up front
        # states the limitation instead of rediscovering it by failing.
        return []
    base_root, tokens = slug_root_and_tokens(slug)
    if base_root is None or not tokens:
        return []
    out = []

    def dfs(idx, base, comp):
        # `comp` is a partial name of a child of `base`; `tokens[idx]` is the next token to attach.
        if len(out) >= max_candidates:
            return
        if idx == len(tokens):
            full = os.path.join(base, comp)
            if os.path.isdir(full):
                out.append(str(Path(full).resolve()))
            return
        kids = _children(base)
        tok = tokens[idx]
        # option "/": `comp` is a complete child -> descend, start a new component with `tok`
        if comp in kids and os.path.isdir(os.path.join(base, comp)):
            dfs(idx + 1, os.path.join(base, comp), tok)
        # extend the component: the encoder turned SOME non-alphanumeric into this "-", so read the
        # real candidates off the children instead of guessing a fixed set. Only a separator that
        # actually occurs at this position in a real child is tried, which keeps the fan-out small
        # while making a space, "+", "@" or any other punctuation decodable.
        seps = {k[len(comp)] for k in kids
                if len(k) > len(comp) and k.startswith(comp) and not k[len(comp)].isalnum()}
        for sep in sorted(seps):
            new_comp = comp + sep + tok
            if any(k.startswith(new_comp) for k in kids):
                dfs(idx + 1, base, new_comp)

    dfs(1, base_root, tokens[0])
    seen, uniq = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def resolve_one(slug):
    """A single resolved project dir for `slug`, or None if ambiguous/unresolved. Disambiguate ties by
    preferring a candidate that looks like a project root (`.git` or `CLAUDE.md` present)."""
    cands = resolve_slug(slug)
    if len(cands) == 1:
        return cands[0]
    if not cands:
        return None
    marked = [c for c in cands if (Path(c) / ".git").exists() or (Path(c) / "CLAUDE.md").is_file()]
    return marked[0] if len(marked) == 1 else None


# roots that resolve but are NOT real projects to seed a curated store into (transient / the home dir)
# The literal "/tmp" is not enough. On macOS /tmp is a symlink to /private/tmp, so a resolved
# path never starts with it and the transient root went entirely unexcluded there; on Windows the
# temp root is not /tmp at all. Resolve the candidates so the comparison is against what
# Path.resolve() actually returns on this platform.
def _exclude_roots():
    import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

    roots = set()
    for candidate in ("/tmp", tempfile.gettempdir()):
        try:
            roots.add(str(Path(candidate).resolve()))
        except OSError:
            continue
    return tuple(sorted(roots))


_EXCLUDE_PREFIXES = _exclude_roots()


def is_excluded(path):
    """True for a resolved path we should NOT create a curated store in: `$HOME` itself, or anything
    under a transient root (`/tmp`). Such native stores are skipped (not migrated, not parked)."""
    if not path:
        return False
    try:
        p = str(Path(path).resolve())
    except OSError:
        return False
    if p == str(Path.home().resolve()):
        return True
    return any(p == pref or p.startswith(pref + os.sep) or p.startswith(pref + "/")
               for pref in _EXCLUDE_PREFIXES)


# ---- reading a native store --------------------------------------------------------------------

_TYPES = ("feedback", "project", "reference", "user")


def _native_type(meta, raw, stem):
    """The fact's kind: a declared `type:` or nested `metadata:\\n  type:` first, then the name's
    prefix, then an inline `metadata:` value naming one. The nested form is what most native topic
    files carry, and parse_frontmatter drops indented keys, so reading only `meta` stored those
    facts untyped (as project)."""
    declared = str(meta.get("type") or "") or ME.body_type(raw)
    if declared in _TYPES:
        return declared
    name = str(meta.get("name") or stem)
    for t in _TYPES:
        if name.startswith(t) or str(meta.get("metadata") or "").find(t) >= 0:
            return t
    return None


def read_native_entries(memdir, unreadable=None):
    """[{name, title, hook, body, source, type}] for each native topic `*.md` (not MEMORY.md).

    A topic file that cannot be read or decoded is skipped, and named in `unreadable` when that is
    a list: skipped in silence it read as migrated, while its fact was never placed anywhere."""
    out = []
    memdir = Path(memdir)
    try:
        topics = sorted(p for p in memdir.glob("*.md") if p.name != "MEMORY.md")
    except OSError:
        topics = []
    for p in topics:
        try:
            raw = p.read_text(encoding="utf-8-sig")        # -sig: a BOM hid the frontmatter
        except (OSError, UnicodeDecodeError) as exc:
            if unreadable is not None:
                unreadable.append("%s (%s)" % (p, exc))
            continue
        meta, body = R.parse_frontmatter(raw)
        title = R.derive_title(meta, body, p.name)
        hook = R.derive_hook(meta, body)
        src = meta.get("name") or p.stem
        out.append({"name": p.stem, "title": title, "hook": hook, "body": body.strip(),
                    "source": src, "type": _native_type(meta, raw, p.stem)})
    return out


def _placement_slug(anchor, entry):
    """The slug `entry` is placed under: its native NAME slugified, never its derived title.

    Titles collide - two topic files both opening with "# Notes" derived the same slug, and the
    second add silently UPDATED the first, losing its body. The native name is unique per store.
    The slug and its `-2`, `-3`... suffixes are walked in the engine's own order: one holding
    EXACTLY what this entry would write is its own earlier placement (a run resumed after a crash
    lost the receipt) and is reused; otherwise the first free one is taken. A stored fact that
    merely CONTAINS this body is a different fact and is never overwritten. Raises TreeWalkError
    when a stored body cannot be read."""
    base = ME.slugify(entry["name"], entry["type"])
    n = 1
    while True:
        slug = base if n == 1 else "%s-%d" % (base, n)
        path = ME.us.body_path(anchor, slug)
        if not path.is_file() or _is_own_placement(ME.read_store_text(path), slug, entry):
            return slug
        n += 1


def _is_own_placement(stored, slug, entry):
    """True when the body `stored` at `slug` is byte for byte what migrating `entry` writes there,
    under this engine (with the `title:` field) or under one from before it (without): a run that
    crashed before an upgrade and resumes after it would otherwise place a `-2` copy of each fact."""
    hook = (entry["hook"] or "").strip()
    # The engine's frame plus the `title:` its write path adds: what upsert really stores.
    framed = ME.framed_body(slug, hook, entry["type"], entry["body"])
    written = ME.with_title(framed, entry["title"])
    return bool(entry["body"]) and stored.rstrip("\n") in (written.rstrip("\n"),
                                                           framed.rstrip("\n"))


# ---- receipts (idempotency + resume) -----------------------------------------------------------

def _receipt_path(proj):
    """Where a project's receipt is written: named by `proj_key`, a fixed 16-character hash. A name
    re-encoding the whole path made the backup's copy of it overrun Windows' MAX_PATH for any
    project path past about 105 characters."""
    return sig.curated_state_dir(proj) / "migration-receipts" / (sig.proj_key(proj) + ".json")


def _path_encoded_receipt_name(proj):
    """The name receipts carried before they were hashed; still read, so a finished migration is
    not re-run."""
    return _NON_ALNUM_RUN_RE.sub("-", str(proj)).strip("-") + ".json"


def _legacy_receipt_path(proj):
    # pre-5.35 location, read-only fallback so old runs stay idempotent
    return sig.claude_memory_dir(proj) / "state" / "migration-receipt.json"


def _receipt_candidates(proj):
    """Every place a receipt for `proj` may sit, newest scheme first."""
    current = _receipt_path(proj)
    return (current, current.with_name(_path_encoded_receipt_name(proj)), _legacy_receipt_path(proj))


def _load_receipt(proj):
    for path in _receipt_candidates(proj):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        except ValueError:
            break
    return {"placed": [], "sources": [], "slugs": []}


def _save_receipt(proj, rec):
    p = _receipt_path(proj)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rec, indent=2, sort_keys=True), encoding="utf-8")
    except OSError:
        pass


# ---- gitignore safety (R11): keep the curated store out of git unless the user opts to track it ---

def _git(proj, *args):
    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    try:
        # git prints paths as raw filename bytes. Text mode decoded them with the locale's codec
        # (ASCII under LANG=C) and raised UnicodeDecodeError, which the guard below does not
        # catch; os.fsdecode is the exact inverse of how this interpreter opens that path.
        r = subprocess.run(["git", "-C", str(proj), *args], capture_output=True, timeout=15)
        return r.returncode, os.fsdecode(r.stdout).strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _ignore_targets(proj):
    """(dir to ask git from, pattern) for every piece of memory wiring migrating `proj` creates:
    the level's CLAUDE.local.md, the anchor's live store and the level's retired curated dir."""
    anchor = str(ME.anchor_dir(proj))
    return ((proj, "CLAUDE.local.md"),
            (anchor, sig.MEMORY_DIRNAME + "/"),
            (proj, sig.CURATED_DIRNAME + "/"))


def ensure_gitignore(proj):
    """Ensure git ignores the memory wiring - the LIVE store (`.claude-memory/`), the legacy store
    dir, and `CLAUDE.local.md` - in the repo owning `proj`. Honors `track_private` (if set, the
    user WANTS it tracked -> do nothing). Checks: non-git dir -> skip; a store already TRACKED ->
    WARN (a possible existing leak) and add nothing; else hand each pattern to the shared
    `ensure_gitignored`, which asks git first and writes only the repo's own exclude file
    (`.git/info/exclude`). The tracked `.gitignore` is never opened: memory wiring never touches
    tracked git, and an ignore line there is one a public repo then publishes. Returns a status
    string. Fail-open."""
    if sig.load_config().get("track_private"):
        return "track_private: left tracked"
    rc, top = _git(proj, "rev-parse", "--show-toplevel")
    if rc != 0 or not top:
        return "not a git repo: skipped"
    # The live store sits at the ANCHOR, usually above `proj`: a pathspec relative to `proj` looked
    # for `<proj>/.claude-memory/`, which never exists below the tree top, so a committed store
    # was never reported. Absolute pathspecs name the real dirs.
    stores = (Path(ME.anchor_dir(proj)) / sig.MEMORY_DIRNAME,
              sig.claude_memory_dir(proj))
    for store in stores:
        if _git(proj, "ls-files", "--error-unmatch", "--", str(store))[0] == 0:
            return "WARNING: %s is TRACKED (possible existing leak) - not adding ignore lines" % store
    by_dir = {}                       # one call per dir: the helper writes one header per call
    for where, pattern in _ignore_targets(proj):
        by_dir.setdefault(where, []).append(pattern)
    unsure = [p for where, patterns in by_dir.items()
              if not sig.ensure_gitignored(where, *patterns) for p in patterns]
    if unsure:
        return ("could not make sure git ignores %s (git did not answer, or its exclude file "
                "could not be read or written)" % ", ".join(unsure))
    return "gitignored"


# ---- migrate one store -------------------------------------------------------------------------

# What migrate_store reports for one store, and what main() totals and prints. The functional form
# because one key is `in`, a keyword: no attribute (so no dataclass field) can carry that name, and
# callers read the report by key. `gitignore` is set only when an apply ran to the end.
StoreReport = TypedDict("StoreReport", {
    "slug": str,
    "resolved": str | None,       # the project dir the slug resolved to; None when parked
    "in": int,                    # native entries read
    "placed": int,                # placed (or, in a dry run, would be placed)
    "skipped": int,               # already in the receipt
    "parked": bool,
    "excluded": bool,
    "redirected": bool,
    "dry_run": bool,
    "failed": list[str],          # entries the engine refused, one line each
    "unreadable": list[str],      # topic files that could not be read or decoded
    "error": str | None,          # what stopped this store (backup, write or read failure)
    "backup": str | None,         # the out-of-tree backup dir an apply took
    "gitignore": NotRequired[str],
})


def migrate_store(slug: str, dry_run: bool = True, scope_default: str = "",
                  redirect: str | None = None,
                  backup_run: "BackupRun | None" = None) -> StoreReport:
    """Migrate one native store and return its StoreReport. On apply: backs up out-of-tree, curates
    each native entry into the resolved (or `redirect`-forced) project's curated store via the engine,
    records a receipt. Idempotent (receipt-skipped). Unresolved -> parked; an excluded target
    (`/tmp`, `$HOME`) -> skipped, not migrated. `redirect` forces the target for a renamed/moved slug."""
    memdir = _projects_dir() / slug / "memory"
    unreadable: list[str] = []
    entries = read_native_entries(memdir, unreadable=unreadable)
    proj = redirect or resolve_one(slug)
    rep: StoreReport = {
        "slug": slug, "resolved": proj, "in": len(entries), "placed": 0, "skipped": 0,
        "parked": False, "excluded": False, "redirected": bool(redirect), "dry_run": dry_run,
        "failed": [], "unreadable": unreadable, "error": None, "backup": None}
    if proj and is_excluded(proj):
        rep["excluded"] = True
        return rep
    if proj is None:
        rep["parked"] = True
        if not dry_run and entries:
            try:
                dst = _parked_dir() / slug
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copytree(memdir, dst / "memory", dirs_exist_ok=True)
            except OSError:
                pass
        return rep
    if dry_run:
        rec = _load_receipt(proj)
        done = set(rec.get("sources", []))
        rep["placed"] = sum(1 for e in entries if e["source"] not in done)
        rep["skipped"] = len(entries) - rep["placed"]
        return rep

    # apply: back up everything this store's migration can write, out of tree (see BackupRun). A
    # backup that fails ABORTS the store: migrating anyway wrote with no way back while reporting
    # success.
    try:
        rep["backup"] = str(_backup(proj, memdir, backup_run))
    except OSError as exc:
        rep["error"] = backup_failure_message(exc)
        return rep

    rec = _load_receipt(proj)
    done = set(rec.get("sources", []))
    rec["slugs"] = sorted(set(rec.get("slugs", []) + [slug]))
    anchor = ME.anchor_dir(proj)
    for e in entries:
        if e["source"] in done:
            rep["skipped"] += 1
            continue
        try:
            # allow_over_cap_hook: migration carries pre-pivot text verbatim; a refusal here would
            # strand a legacy fact in a store that is being retired.
            ME.add_or_update_entry(proj, title=e["title"], hook=e["hook"], body=e["body"],
                                   type_=e["type"], scope_default=scope_default,
                                   slug=_placement_slug(anchor, e), allow_over_cap_hook=True)
        except ValueError as exc:
            # one entry the engine refuses (an empty body, a slug another level owns) used to
            # abort the whole run before the receipt, so every re-run died on it again
            rep["failed"].append("%s: %s" % (e["name"], exc))
            continue
        except OSError as exc:
            rep["error"] = "write failed at %s: %s" % (e["name"], exc)
            break
        except ME.TreeWalkError as exc:
            # a level file or body the engine cannot read (not UTF-8, unreadable): every entry of
            # this level would hit it again, so the store stops here. Uncaught, it killed the whole
            # run after the backup was taken, and the line naming the backup never printed.
            rep["error"] = "store unreadable at %s: %s" % (e["name"], exc)
            break
        done.add(e["source"])
        rep["placed"] += 1
        rec["sources"] = sorted(done)
        _save_receipt(proj, rec)                   # per entry, so a crash resumes exactly
    rec["sources"] = sorted(done)
    _save_receipt(proj, rec)
    rep["gitignore"] = ensure_gitignore(proj)   # keep the curated store out of git (R11)
    return rep


# ---- backup + restore: everything the migration WRITES, replayable from a manifest -------------
# The migration writes through the engine: the anchor's central store (bodies, receipts, archive),
# the level's CLAUDE.local.md, the level's CLAUDE.md (a legacy scope block is moved out of it), and
# the git exclude file (.git/info/exclude) of the level's and the anchor's repo - never the tracked
# .gitignore, which the migration does not open. The backup copies each of those as it was,
# records whether it existed at all (a restore must REMOVE what the run created), and copies the
# native store and the retired curated dir for reference only - the migration never writes them.
# One backup per RUN: every level under one anchor shares its store, so copying it per level would
# multiply the largest item by the number of levels.

_MANIFEST = "manifest.json"


def _repo_exclude(path):
    """The exclude file of the git repo holding `path` - the one `ensure_gitignored` writes - or
    None outside a repo. git prints it relative to `path` (absolute for a linked worktree, whose
    exclude file is its main checkout's) and prints it whether or not it exists yet. Resolved, so
    the level and the anchor of one repo name the same file and it is backed up once."""
    rc, top = _git(path, "rev-parse", "--show-toplevel")
    if rc != 0 or not top:
        return None
    rc, where = _git(path, "rev-parse", "--git-path", "info/exclude")
    if rc != 0 or not where:
        return None
    return Path(os.path.realpath(os.path.join(str(path), where)))


def _written_paths(proj):
    """Every path the migration of `proj` can write, as (path, kind)."""
    anchor = Path(ME.anchor_dir(proj))
    out = [(anchor / sig.MEMORY_DIRNAME, "dir"),
           (sig.claude_local_md_path(proj), "file"),
           (sig.claude_md_path(proj), "file")]
    for where in (proj, anchor):
        exclude = _repo_exclude(where)
        if exclude is not None:
            out.append((exclude, "file"))
    return out


class BackupRun:
    """One out-of-tree backup for a migration run, with a manifest `restore_backup` replays.

    `cover(proj, memdir)` copies what migrating `proj` can write, each path once per run, and
    rewrites the manifest after every level so a run that dies part-way still leaves a restorable
    backup of everything it had covered. Raises OSError when a copy fails."""

    def __init__(self, root=None):
        self._root = root
        self.dir = None
        self._items = {}

    def _ensure_dir(self):
        import tempfile  # noqa: PLC0415 - slow to import, so loaded where it is used

        if self.dir is None:
            base = Path(self._root) if self._root else _backups_dir()
            base.mkdir(parents=True, exist_ok=True)
            self.dir = Path(tempfile.mkdtemp(prefix="migrate-%d-" % int(time.time()), dir=str(base)))
        return self.dir

    def _copy(self, src, kind, restore):
        key = str(Path(src))
        if key in self._items:
            return
        run = self._ensure_dir()
        item = {"path": key, "kind": kind, "restore": restore,
                "existed": os.path.lexists(src), "copy": None}
        if item["existed"]:
            item["copy"] = "items/%d" % len(self._items)
            dest = run / item["copy"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            if kind == "dir":
                shutil.copytree(src, dest, symlinks=True)
            else:
                shutil.copy2(src, dest)
        self._items[key] = item

    def _reference(self, proj, name, src):
        """A read-only copy kept for the operator (never restored), under <key>/<name>."""
        if Path(src).exists():
            dest = self._ensure_dir() / sig.proj_key(proj) / name
            shutil.copytree(src, dest, dirs_exist_ok=True)

    def cover(self, proj, memdir):
        self._reference(proj, "native", memdir)
        self._reference(proj, "curated", sig.claude_memory_dir(proj))
        for path, kind in _written_paths(proj):
            self._copy(path, kind, restore=True)
        (self._ensure_dir() / _MANIFEST).write_text(
            json.dumps({"version": 1, "items": list(self._items.values())}, indent=2),
            encoding="utf-8")
        return self.dir


# Windows without LongPathsEnabled refuses a directory path of 248 characters or more (260 for a
# file), and reports it as a bare "[WinError 3] The system cannot find the path specified".
_WINDOWS_DIR_PATH_LIMIT = 248


def _paths_in(exc):
    """Every path an OSError names: its filename(s), and for the shutil.Error copytree raises, the
    source and destination of each copy it gathered (those sit in its args, not in filename)."""
    paths = [p for p in (exc.filename, exc.filename2) if p]
    if isinstance(exc, shutil.Error) and exc.args and isinstance(exc.args[0], list):
        for failure in exc.args[0]:
            if isinstance(failure, tuple):
                paths.extend(p for p in failure[:2] if isinstance(p, (str, os.PathLike)))
    return [os.fspath(p) for p in paths]


def backup_failure_message(exc):
    """The report line for a failed backup, naming how long the longest path involved was: a too
    long path is the usual cause on Windows, and its own error never says so."""
    message = "backup failed, nothing written: %s" % exc
    paths = _paths_in(exc)
    if not paths:
        return message
    longest = max(len(p) for p in paths)
    message += " (longest path involved: %d chars" % longest
    if longest >= _WINDOWS_DIR_PATH_LIMIT:
        message += "; Windows without LongPathsEnabled refuses paths of %d or more" % _WINDOWS_DIR_PATH_LIMIT
    return message + ")"


def _backup(proj, memdir, run=None):
    """Back up what migrating `proj` writes (see `BackupRun`). Returns the backup dir. Raises
    OSError on failure."""
    return (run or BackupRun()).cover(proj, memdir)


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.unlink(path)


def _restore_item(backup_dir, item):
    path = item["path"]
    if not item["existed"]:
        _remove(path)
        return
    src = Path(backup_dir) / item["copy"]
    if item["kind"] == "dir":
        _remove(path)
        shutil.copytree(src, path, symlinks=True)
    else:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        shutil.copy2(src, path)


def load_manifest(backup_dir):
    """The manifest items of a backup dir. Raises ValueError when it has no usable manifest."""
    try:
        data = json.loads((Path(backup_dir) / _MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("no readable %s in %s (%s)" % (_MANIFEST, backup_dir, exc)) from exc
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(
            isinstance(i, dict) and {"path", "kind", "existed", "copy", "restore"} <= set(i)
            for i in items):
        raise ValueError("%s in %s is not a migration backup manifest" % (_MANIFEST, backup_dir))
    return items


def restore_backup(backup_dir):
    """Put every path a migration wrote back as the backup found it: re-copy what existed, remove
    what the run created. Returns a list of problems ([] when every item was restored). Raises
    ValueError when `backup_dir` holds no usable manifest."""
    problems = []
    for item in load_manifest(backup_dir):
        if not item["restore"]:
            continue
        try:
            _restore_item(backup_dir, item)
        except OSError as exc:
            problems.append("%s: %s" % (item["path"], exc))
    sig.bump_stores_generation()      # a store dir may have appeared or vanished: bust recall's cache
    return problems


def enumerate_slugs():
    try:
        return sorted(p.name for p in _projects_dir().glob("*") if (p / "memory").is_dir())
    except OSError:
        return []


def _parse_redirects(items):
    """Parse `--redirect SLUG=TARGET` items into {slug: target_path}.

    Raises ValueError for an item without `=`, with an empty side, or whose TARGET is not an
    existing directory. A malformed item used to be dropped in silence (the slug then parked) and
    a missing target was created by the first write, planting a store in a directory nobody
    meant to exist."""
    out = {}
    for it in (items or []):
        slug, sep, target = it.partition("=")
        slug, target = slug.strip(), target.strip()
        if not sep or not slug or not target:
            raise ValueError("--redirect expects <slug>=<target-dir>, got %r" % it)
        if not Path(target).is_dir():
            raise ValueError("--redirect target is not an existing directory: %s" % target)
        out[slug] = target
    return out


def _parser():
    ap = argparse.ArgumentParser(description="Migrate native memory stores into the curated model.")
    mode = ap.add_mutually_exclusive_group()   # both at once used to WRITE
    mode.add_argument("--apply", action="store_true", help="write (default is dry-run/report-only)")
    mode.add_argument("--dry-run", action="store_true", help="report only; write nothing (default)")
    mode.add_argument("--restore", metavar="BACKUP_DIR", default=None,
                      help="put back everything an --apply run wrote, from the backup dir it printed")
    ap.add_argument("--slug", action="append", default=None,
                    help="limit to specific slug(s); slugs start with '-', so use the =form: --slug=-media-...")
    ap.add_argument("--redirect", action="append", default=None,
                    help="force a renamed/moved slug into a target dir: --redirect=<slug>=<target-path>")
    return ap


def _usage_problems(args):
    """(redirects, [problem]) - the argument errors that must stop the run before it starts."""
    problems = []
    try:
        redirects = _parse_redirects(args.redirect)
    except ValueError as exc:
        redirects = {}
        problems.append(str(exc))
    for slug in args.slug or []:
        if not (_projects_dir() / slug / "memory").is_dir():
            problems.append("no native store for slug %s (looked in %s)"
                            % (slug, _projects_dir() / slug / "memory"))
    return redirects, problems


# The ensure_gitignore answers that need no attention; any other one (a store already tracked by
# git, an exclude file it could not rewrite) is printed, so a new status is loud by default.
_GITIGNORE_FINE = ("gitignored", "not a git repo: skipped", "track_private: left tracked")


def _report_store_problems(rep: StoreReport) -> tuple[bool, bool]:
    """Print what one store did NOT migrate. Returns (refused, io_failed): an entry the engine
    refused is a partial outcome (exit 1); an unreadable topic file or a failed backup/write/read
    is a failure (exit 2). A gitignore warning is printed too but does not count: every entry was
    still placed."""
    gitignore = rep.get("gitignore")
    if gitignore and gitignore not in _GITIGNORE_FINE:
        print("  ! gitignore (%s): %s" % (rep["slug"], gitignore))
    for why in rep["failed"]:
        print("  ! NOT placed (%s): %s" % (rep["slug"], why))
    for why in rep["unreadable"]:
        print("  ! UNREADABLE topic file (%s): %s" % (rep["slug"], why))
    if rep["error"]:
        print("  ! FAILED (%s): %s" % (rep["slug"], rep["error"]))
    return bool(rep["failed"]), bool(rep["unreadable"] or rep["error"])


def _restore_cmd(backup_dir):
    """`--restore`: 0 every item restored; 2 an item could not be put back (an I/O failure), or
    the dir is not a migration backup."""
    try:
        problems = restore_backup(backup_dir)
    except ValueError as exc:
        print("migrate_memory: %s" % exc, file=sys.stderr)
        return 2
    for why in problems:
        print("  ! NOT restored: %s" % why)
    print("restored from %s%s" % (backup_dir, " (INCOMPLETE)" if problems else ""))
    return 2 if problems else 0


def main(argv=None):
    """Exit codes are in the module docstring: 0 all placed; 1 a parked store or a refused entry;
    2 usage, an unreadable input, a failed backup/write, or an unexpected failure mid-run.

    --apply and --restore exit 2 with one line under BITRANOX_MEMORY_WRITES=off, before anything is
    written: --restore rewrites store paths from a manifest without the engine, and --apply would
    take its backup before the engine refused the first entry. A dry run still runs."""
    args = _parser().parse_args(sys.argv[1:] if argv is None else argv)
    if (args.apply or args.restore) and sig.memory_writes_off():
        print("migrate_memory: refused: %s" % sig.MEMORY_WRITES_OFF_LINE, file=sys.stderr)
        return 2
    if args.restore:
        return _restore_cmd(args.restore)
    dry = not args.apply
    run = BackupRun()
    redirects, problems = _usage_problems(args)
    if problems:
        for problem in problems:
            print("migrate_memory: %s" % problem, file=sys.stderr)
        return 2

    slugs = args.slug if args.slug else enumerate_slugs()
    total_in = total_placed = total_parked = total_excluded = total_failed = 0
    parked = []
    refused = io_failed = False
    print("%s %d store(s)%s" % ("DRY-RUN over" if dry else "MIGRATING", len(slugs),
                                "" if dry else " (writing)"))
    try:
        for slug in slugs:
            rep = migrate_store(slug, dry_run=dry, redirect=redirects.get(slug), backup_run=run)
            total_in += rep["in"]
            total_placed += rep["placed"]
            if rep["excluded"]:
                total_excluded += rep["in"]
                if rep["in"]:
                    print("  - excluded (transient/home): %s -> %s (%d entries skipped)"
                          % (slug, rep["resolved"], rep["in"]))
            elif rep["parked"]:
                total_parked += rep["in"]
                parked.append(slug)
                print("  ! PARKED (unresolved): %s (%d entries)" % (slug, rep["in"]))
            elif rep["in"] or rep["redirected"]:         # suppress 0-entry no-op noise
                print("  %s%s -> %s : in=%d %s=%d skip=%d"
                      % ("[redirect] " if rep["redirected"] else "", slug, rep["resolved"], rep["in"],
                         "would-place" if dry else "placed", rep["placed"], rep["skipped"]))
            store_refused, store_io = _report_store_problems(rep)
            refused |= store_refused
            io_failed |= store_io
            total_failed += len(rep["failed"])
        print("TOTAL in=%d %s=%d parked=%d excluded=%d failed=%d "
              "(in == placed+skipped+parked+excluded+failed)"
              % (total_in, "would-place" if dry else "placed", total_placed, total_parked,
                 total_excluded, total_failed))
        if parked:
            print("PARKED slugs (redirect with --redirect=<slug>=<path>, or resolve manually): %s"
                  % ", ".join(parked))
    except Exception as exc:                # noqa: BLE001 - the CLI boundary: a crash is exit 2
        # A bug in migrate_store, or an exception type it does not special-case, used to escape
        # as a traceback (exit 1, the code for "some entries were not placed").
        print("migrate_memory: unexpected failure mid-run: %s: %s" % (type(exc).__name__, exc),
              file=sys.stderr)
        io_failed = True
    finally:
        # A bug in migrate_store (or a future exception type it does not special-case) must not
        # swallow this line: BackupRun's manifest is restorable as soon as anything is copied, so
        # an exception that skips straight past the normal end-of-run print would otherwise strand
        # an operator who has no idea an undo dir even exists.
        if run.dir is not None:
            print("BACKUP of everything written: %s (undo with --restore %s)" % (run.dir, run.dir))
    if io_failed:
        return 2
    return 1 if (parked or refused) else 0


def _reconfigure_stdout():
    """A cp1252 console (bare `python3` on Windows) crashed on a slug or path it could not
    encode. Escape instead; guarded, since a replaced stream may not support reconfigure."""
    for stream in (sys.stdout, sys.stderr):
        if not isinstance(stream, io.TextIOWrapper):
            continue
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


if __name__ == "__main__":
    _reconfigure_stdout()
    sys.exit(main())
