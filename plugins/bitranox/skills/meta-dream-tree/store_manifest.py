# /// script
# requires-python = ">=3.14"
# ///
"""Back up the stores a dream is about to rewrite, and prove afterwards that nothing was lost.

Every dream and every nap owes the same two steps: copy the in-scope stores, and record a
manifest it can re-derive and diff at the end. Both were hand-rolled from scratch each run, at
two different scopes, and the diff half - the half that turns "I verified it" into something a
reader can check - was the half most often skipped.

The manifest records `(level, slug, title, pin)` per fact plus a sha256 of its hook and of its
body file, sorted, so it is ORDER-INDEPENDENT: a level re-rendered in a different order is not a
change. Slug alone would be too little. A fact that keeps its slug while its title, pin, hook or
body changes is precisely the loss that reads as "still there", and pin decides whether the engine
will accept an ordinary `add` at all. A manifest written before the digests existed carries none;
verify then compares identity only and says so in `skipped`.

Enumeration is where this goes wrong, twice over, and both are pinned by tests:

- A gitignore-aware `grep -r` SKIPS the pointer files, because `CLAUDE.local.md` is gitignored.
  So this walks the filesystem and never shells out to grep.
- A bare walk OVER-counts. The plugin vendors `CLAUDE.local.md` into site-packages, so any
  unpruned virtualenv contributes levels nobody can edit - and an exact-match prune of `.venv`
  covers neither `.venv-win` nor `.venv-3.13` nor `venv-<user>`.

A manifest of zero entries verifies clean against anything, so an empty scope is a REFUSAL
rather than an empty file. So is a scope with a level or directory that could not be read: a
manifest that silently leaves it out vouches for a tree it never saw.

The anchor is the ENGINE's (the topmost dir with a `CLAUDE.md` and a store, see tree_support),
never merely the nearest store: a leftover store lower down the chain would otherwise be backed up
in place of the one the dream is about to rewrite.

Run (from the plugin root, via the launcher that forces UTF-8):
  `bash hooks/run-python.sh skills/meta-dream-tree/store_manifest.py backup --from . --scope tree --out <dir>`
  `bash hooks/run-python.sh skills/meta-dream-tree/store_manifest.py backup --from . --scope chain --out <dir>`
  ... do the pass ...
  `bash hooks/run-python.sh skills/meta-dream-tree/store_manifest.py verify --out <dir>`

`--out` must be outside the knowledge TREE (not under the anchor), and either new, empty, or an
earlier backup OF THE SAME TREE (it holds a `manifest.json` naming this anchor): a re-backup clears
the old copies first, so any other existing dir is refused, another tree's backup included. Inside the tree, the copied `CLAUDE.local.md` files would read as real
levels to the engine, recall and `reconcile --check-tree`.

Exit codes: 0 = backed up / verified identical, 1 = the tree differs from the manifest,
2 = refused (no store, empty scope, unreadable level or backup, bad arguments).
--json prints the envelope {ok, command, data, skipped} on every exit, an `error` key added
on exit 2; `ok` means the run worked and is false only on exit 2.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

# The engine's pointer parser and anchor resolver, from the plugin's hooks dir:
# skills/<skill> -> skills -> bitranox.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))
import uuid_store

# tree_support is this script's sibling; a caller loading the script by path does not put this
# dir on sys.path the way running it directly does.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tree_support import STORE_DIR, EnvelopeArgumentParser, store_anchor, utf8_stdio

__all__ = ["Entry", "Diff", "LevelCost", "NoAnchor", "Unreadable", "block_bytes", "cost_report",
           "derive", "diff", "manifest_key", "scope_levels", "main"]

LEVEL_FILE = "CLAUDE.local.md"


class StoreManifestError(Exception):
    """Reported as a typed message and exit 2, never as a traceback."""


class NoAnchor(StoreManifestError):
    """No `.claude-memory/` store at or above the starting directory - there is no tree here."""


class EmptyScope(StoreManifestError):
    """The scope holds no levels, so a manifest would assert nothing while looking like proof."""


class Unreadable(StoreManifestError):
    """A level file or a directory in scope could not be read, so the scope is not fully known.

    `paths` names each one; the CLI reports them in the envelope's `skipped`."""

    def __init__(self, paths: list[str]) -> None:
        super().__init__(f"{len(paths)} path(s) in scope could not be read, so the manifest "
                         "would omit them: " + "; ".join(paths))
        self.paths = paths


@dataclass(frozen=True, order=True)
class Entry:
    """One pointer as the manifest records it: identity, what it says, and where it sits."""

    level: str
    slug: str
    title: str
    pin: bool
    # sha256 of the pointer hook and of the body file; "" when the manifest predates them, and
    # BODY_ABSENT when the body file does not exist. Digests rather than text: the manifest is a
    # proof of sameness, and a copy of every body already sits in the backup's store/.
    hook_sha: str = ""
    body_sha: str = ""

    def as_dict(self) -> dict:
        return {"level": self.level, "slug": self.slug, "title": self.title, "pin": self.pin,
                "hook_sha": self.hook_sha, "body_sha": self.body_sha}

    @staticmethod
    def from_dict(d: dict) -> Entry:
        return Entry(str(d["level"]), str(d["slug"]), str(d.get("title", "")),
                     bool(d.get("pin", False)), str(d.get("hook_sha") or ""),
                     str(d.get("body_sha") or ""))


@dataclass(frozen=True)
class Change:
    """A fact that kept its slug while what it says changed."""

    slug: str
    what: list[str]
    before: Entry
    after: Entry

    def as_dict(self) -> dict:
        return {"slug": self.slug, "what": self.what,
                "before": self.before.as_dict(), "after": self.after.as_dict()}


@dataclass(frozen=True)
class Diff:
    """What moved between two manifests. `identical` is the only thing a caller may shortcut to."""

    added: list[Entry] = field(default_factory=list)
    removed: list[Entry] = field(default_factory=list)
    changed: list[Change] = field(default_factory=list)
    moved: list[Entry] = field(default_factory=list)

    @property
    def identical(self) -> bool:
        return not (self.added or self.removed or self.changed or self.moved)

    def as_dict(self) -> dict:
        return {"identical": self.identical,
                "added": [e.as_dict() for e in self.added],
                "removed": [e.as_dict() for e in self.removed],
                "changed": [c.as_dict() for c in self.changed],
                "moved": [e.as_dict() for e in self.moved]}


BODY_ABSENT = "absent"


def digest(data: bytes) -> str:
    """The sha256 hex digest a manifest records for a hook or a body. PURE."""

    import hashlib  # noqa: PLC0415 - slow to import, so loaded where it is used

    return hashlib.sha256(data).hexdigest()


def is_pruned_dir(name: str) -> bool:
    """Whether a directory name is one a curated memory tree never keeps levels in: the engine's
    rule (`uuid_store.is_non_level_dirname`, every virtualenv shape included), so a manifest covers
    the level set the engine walks."""
    return uuid_store.is_non_level_dirname(name)


def anchor_dir(start: Path) -> Path:
    """The tree anchor the ENGINE uses for `start` (see tree_support.store_anchor)."""
    anchor = store_anchor(start, uuid_store.resolve_anchor)
    if anchor is None:
        raise NoAnchor(f"no {STORE_DIR}/ store at the memory anchor of {Path(start).resolve()} "
                       "(the topmost dir holding a CLAUDE.md and a store)")
    return anchor


def _list_dir(d: Path) -> list[Path]:
    return list(d.iterdir())


def levels_under(anchor: Path, exclude: tuple[Path, ...] = (),
                 unreadable: list[str] | None = None, *,
                 list_dir: Callable[[Path], list[Path]] = _list_dir) -> list[Path]:
    """Every level dir under `anchor`, pruned. Filesystem walk, never grep - see the docstring.

    `exclude` exists for the backup dir itself. Writing the backup under the anchor puts COPIES
    of every level file inside the scope, so the next walk finds them and `verify` reports the
    whole tree as moved - the tool breaking precisely the check it exists to perform.

    A directory that cannot be listed is appended to `unreadable` rather than skipped in silence:
    it may hold a level, and a manifest that omits it looks exactly like one that had none. One
    that no longer EXISTS is not unreadable - another process deleted it after its parent was
    listed (a cache cleared mid-walk) - and it holds nothing, so it is passed over; refusing on it
    turned every concurrent delete into a failed backup.
    """
    skip = tuple(Path(p).resolve() for p in exclude)
    found: list[Path] = []
    stack = [Path(anchor)]
    while stack:
        d = stack.pop()
        try:
            entries = list_dir(d)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            if unreadable is not None:
                unreadable.append(f"{d} ({type(exc).__name__})")
            continue
        for e in entries:
            if e.is_dir() and not e.is_symlink() and not is_pruned_dir(e.name):
                if skip and _under_any(e.resolve(), skip):
                    continue
                stack.append(e)
            elif e.is_file() and e.name == LEVEL_FILE:
                found.append(d)
    return sorted(found)


def _under_any(path: Path, roots: tuple[Path, ...]) -> bool:
    """Whether `path` is one of `roots` or lies below one. PURE."""
    return any(path == r or r in path.parents for r in roots)


def levels_on_chain(start: Path, anchor: Path) -> list[Path]:
    """Level dirs from `start` upward to `anchor` inclusive - a nap's scope."""
    found: list[Path] = []
    cur = Path(start).resolve()
    stop = Path(anchor).resolve()
    while True:
        if (cur / LEVEL_FILE).is_file():
            found.append(cur)
        if cur == stop or cur.parent == cur:
            break
        cur = cur.parent
    return sorted(found)


def parse_level(text: str, level: str) -> list[Entry]:
    """Every pointer in one level file, read the way the engine reads it. PURE.

    Only the managed block counts, and each slug once: a pointer-shaped line in the prose around
    the block is not a fact the engine will ever load, so a manifest counting it would vouch for a
    fact that does not exist."""
    return [Entry(level=level, slug=p.slug, title=p.title.strip(), pin=p.pin,
                  hook_sha=digest(" ".join((p.hook or "").split()).encode("utf-8")))
            for p in uuid_store.parse_pointer_index(text or "")[1] if not p.legacy]


def body_digest(anchor: Path, slug: str, unreadable: list[str]) -> str:
    """The digest of one fact's body file, BODY_ABSENT when it has none, "" when it cannot be read
    (with the reason appended to `unreadable`, so the scope refuses rather than vouching for it)."""
    path = Path(anchor) / STORE_DIR / "facts" / f"{slug}.md"
    try:
        return digest(path.read_bytes())
    except (FileNotFoundError, NotADirectoryError):
        return BODY_ABSENT
    except OSError as exc:
        unreadable.append(f"{path} ({type(exc).__name__})")
        return ""


def read_level_text(path: Path, unreadable: list[str]) -> str | None:
    """One level file's text, or None: with the reason appended to `unreadable`, or without one
    when the file no longer exists (deleted after the walk found it, so there is no level there).

    utf-8-sig: a BOM left by a Windows editor would otherwise glue itself to the first line and
    hide a pointer written there.
    """
    try:
        return path.read_text(encoding="utf-8-sig")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, UnicodeDecodeError) as exc:
        unreadable.append(f"{path} ({type(exc).__name__})")
        return None


def scope_levels(anchor: Path, *, scope: str, start: Path, exclude: tuple[Path, ...] = (),
                 unreadable: list[str] | None = None) -> list[Path]:
    """Every level dir a manifest of `scope` covers: the tree under `anchor`, or the chain from
    `start` up to it. One definition for derive, backup and the cost report, so the three can never
    disagree about which levels exist."""
    if scope == "tree":
        return levels_under(anchor, exclude, unreadable)
    return levels_on_chain(start, anchor)


def derive(root: Path, *, scope: str = "tree", start: Path | None = None,
           exclude: tuple[Path, ...] = ()) -> list[Entry]:
    """The manifest entries for the live tree, sorted so the result is order-independent.

    Raises Unreadable when any in-scope directory or level file could not be read (a permission
    error, or bytes that are not UTF-8): a partial manifest would verify as if the missing levels
    had never existed.
    """
    return _derive_walk(root, scope=scope, start=start, exclude=exclude)[0]


def _derive_walk(root: Path, *, scope: str, start: Path | None,
                 exclude: tuple[Path, ...]) -> tuple[list[Entry], list[Path]]:
    """derive's entries plus the level dirs that one walk found. backup copies exactly these
    levels: a second walk could miss a level the first one read (a directory that became
    unreadable between the two drops out of a walk that keeps no `unreadable` list), and the
    manifest would then hold its entries while the cost report reads it as never there."""
    anchor = anchor_dir(root)
    begin = Path(start) if start is not None else Path(root)
    unreadable: list[str] = []
    levels = scope_levels(anchor, scope=scope, start=begin, exclude=exclude,
                          unreadable=unreadable)
    entries: list[Entry] = []
    bodies: dict[str, str] = {}
    for lvl in levels:
        text = read_level_text(lvl / LEVEL_FILE, unreadable)
        if text is None:
            continue
        for e in parse_level(text, str(lvl)):
            if e.slug not in bodies:
                bodies[e.slug] = body_digest(anchor, e.slug, unreadable)
            entries.append(replace(e, body_sha=bodies[e.slug]))
    if unreadable:
        raise Unreadable(sorted(unreadable))
    return sorted(entries), levels


def manifest_key(entries: list[Entry]) -> tuple:
    """A stable identity for a manifest: order-independent by construction."""
    return tuple(sorted((e.level, e.slug, e.title, e.pin) for e in entries))


def _by_slug(entries: list[Entry]) -> dict[str, dict[str, Entry]]:
    out: dict[str, dict[str, Entry]] = {}
    for e in entries:
        out.setdefault(e.slug, {})[e.level] = e
    return out


def _changed(slug: str, b: Entry, a: Entry) -> Change | None:
    what = [name for name in ("title", "pin") if getattr(b, name) != getattr(a, name)]
    # A digest is compared only when BOTH sides recorded one: an older manifest has none, and
    # reading that as "every hook changed" would bury the real differences.
    what += [name for name, attr in (("hook", "hook_sha"), ("body", "body_sha"))
             if getattr(b, attr) and getattr(a, attr) and getattr(b, attr) != getattr(a, attr)]
    return Change(slug, what, b, a) if what else None


def _changed_across(slug: str, gone: list[Entry], new: list[Entry]) -> Change | None:
    """What changed between a slug's lines that all left their levels and the lines it has now,
    when their number differs too, so no line pairs with another.

    The body is one file every line reads, so the first line on each side answers for it. The
    title and the hook are compared as the SET each side carries: comparing the first line on
    each side would pair two arbitrary lines, and copying the new line's title and hook into the
    comparison would hide a retitle or a new hook made in the same run. The pin is left out: it
    belongs to one line, and every line here is already listed as removed or added. A hook digest
    is compared only when every line on both sides recorded one, as in `_changed`."""
    what = ["title"] if {e.title for e in gone} != {e.title for e in new} else []
    hooks_before, hooks_after = {e.hook_sha for e in gone}, {e.hook_sha for e in new}
    if "" not in hooks_before | hooks_after and hooks_before != hooks_after:
        what.append("hook")
    body = _changed(slug, replace(gone[0], title=new[0].title, pin=new[0].pin,
                                  hook_sha=new[0].hook_sha), new[0])
    what += body.what if body else []
    return Change(slug, what, gone[0], new[0]) if what else None


def _diff_slug(slug: str, before: dict[str, Entry], after: dict[str, Entry], out: Diff) -> None:
    """Fold one slug's copies into `out`. Levels present on both sides are compared in place.

    The rest is a MOVE only when the slug has as many copies after as before; otherwise the copies
    that vanished are removed and the new ones added. Keying on the slug alone kept one copy per
    slug, so removing one of two copies of a duplicated slug verified IDENTICAL.

    When no level holds the slug on both sides and the count differs, there is no level to compare
    in place, so the copies gone are compared with the copies new as a whole (`_changed_across`):
    a body, title or hook edit made in the same run (a `topics:` edit that re-places the fact) is
    a change, not only the removed and added lines.
    """
    common = sorted(set(before) & set(after))
    for level in common:
        change = _changed(slug, before[level], after[level])
        if change:
            out.changed.append(change)
    gone = [before[lv] for lv in sorted(set(before) - set(after))]
    new = [after[lv] for lv in sorted(set(after) - set(before))]
    if len(before) != len(after):
        out.removed.extend(gone)
        out.added.extend(new)
        if not common and gone and new:
            change = _changed_across(slug, gone, new)
            if change:
                out.changed.append(change)
        return
    for b, a in zip(gone, new):
        out.moved.append(a)
        change = _changed(slug, b, a)
        if change:
            out.changed.append(change)


def diff(before: list[Entry], after: list[Entry]) -> Diff:
    """What changed between two manifests, keyed by (level, slug). PURE.

    A MOVE is reported as a move rather than as an unrelated add plus remove, because a dream
    moves facts on purpose and an add/remove rendering makes the report unreadable exactly when
    it is being read.
    """
    by_before, by_after = _by_slug(before), _by_slug(after)
    out = Diff()
    for slug in sorted(set(by_before) | set(by_after)):
        _diff_slug(slug, by_before.get(slug, {}), by_after.get(slug, {}), out)
    out.added.sort()
    out.removed.sort()
    return out


# ---- backup and verify ---------------------------------------------------------------------

def _write_manifest(out: Path, *, anchor: Path, scope: str, start: Path,
                    entries: list[Entry], levels: list[Path]) -> Path:
    # `exclude` is recorded, not recomputed: verify runs later, possibly from another cwd, and
    # must skip exactly the dir this backup wrote - otherwise it re-reads its own copies.
    payload = {"scope": scope, "anchor": str(anchor), "start": str(start),
               "exclude": [str(Path(out).resolve())],
               "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
               # Every level the backup COPIED, pointers or not: the cost report reads a level
               # absent from this list as "did not exist", which only this list can prove.
               "levels": [str(lvl) for lvl in levels],
               "entries": [e.as_dict() for e in entries]}
    out.mkdir(parents=True, exist_ok=True)
    path = out / "manifest.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _check_out(out: Path, store: Path, anchor: Path | None = None) -> None:
    """Refuse an --out the backup would damage, or damage itself by writing into.

    Inside the store, copytree recurses into its own output and fills the LIVE store with nested
    copies. Anywhere else inside the knowledge tree, the copied `CLAUDE.local.md` files are level
    files under the anchor, so the engine, recall and `reconcile --check-tree` read them as decoy
    levels carrying duplicate pointers; skipping the dir in this tool's own walk protects nothing
    else. An existing dir that is not an earlier backup may hold someone's files, and a re-backup
    clears `store/` and `levels/` before copying - so only a new, empty, or earlier backup dir is
    accepted.
    """
    target = Path(out).resolve()
    if target == store or store in target.parents:
        raise StoreManifestError(f"--out {target} is inside the store {store}; the copy would "
                                 "recurse into itself - write the backup outside the store")
    if anchor is not None and (target == anchor or anchor in target.parents):
        raise StoreManifestError(f"--out {target} is inside the knowledge tree {anchor}; its "
                                 "copied CLAUDE.local.md files would read as real levels - write "
                                 "the backup outside the tree (e.g. under "
                                 "~/.claude/self-improve-audit/backups/)")
    if target.is_dir() and any(target.iterdir()) and not (target / "manifest.json").is_file():
        raise StoreManifestError(f"--out {target} exists, is not empty and holds no "
                                 "manifest.json, so it is not an earlier backup; a re-backup "
                                 "clears its store/ and levels/ first - use a new dir")
    if anchor is not None and (target / "manifest.json").is_file():
        _check_same_tree(target, anchor)


def _check_same_tree(out: Path, anchor: Path) -> None:
    """Refuse an --out holding the backup of ANOTHER tree, or one whose tree cannot be told.

    A re-backup clears `store/` and `levels/` first, so writing a second tree's backup into the
    first tree's dir destroys that tree's only restore source, with exit 0 on both runs. A
    manifest that cannot be read is refused too: it may still front the only copy of a tree.
    """
    try:
        earlier = load_manifest(out)
    except StoreManifestError as exc:
        raise StoreManifestError(f"--out {out} holds a manifest.json that cannot be read as a "
                                 f"store manifest ({exc}), so which tree it backs up is unknown "
                                 "and a re-backup could destroy another tree's only restore "
                                 "source - use a new dir") from exc
    if Path(earlier["anchor"]).resolve() != anchor:
        raise StoreManifestError(f"--out {out} holds the backup of another tree "
                                 f"({earlier['anchor']}); a re-backup clears it first, which "
                                 "would destroy that tree's only restore source - use a new dir "
                                 f"for {anchor}")


def backup(*, root: Path, scope: str, start: Path, out: Path) -> tuple[list[Entry], Path]:
    """Copy the store and every in-scope level file, then record the manifest."""

    import shutil  # noqa: PLC0415 - slow to import, so loaded where it is used

    anchor = anchor_dir(root)
    store_src = anchor / STORE_DIR
    _check_out(out, store_src.resolve(), Path(anchor).resolve())
    entries, levels = _derive_walk(root, scope=scope, start=start,
                                   exclude=(Path(out).expanduser(),))
    if not entries:
        raise EmptyScope(f"no pointers found in scope {scope!r} under {anchor} - a manifest of "
                         "nothing verifies clean against anything, so this is a refusal. The "
                         "scope holds no fact a run could lose: go on without this backup and "
                         "report its verify as skipped (no pointers before the run)")
    out.mkdir(parents=True, exist_ok=True)
    for stale in (out / "store", out / "levels"):
        # A level deleted since the last backup into this dir would otherwise survive in it.
        if stale.exists():
            shutil.rmtree(stale)
    shutil.copytree(store_src, out / "store")
    # EVERY in-scope level, not only those holding a pointer: a level whose block is empty now
    # can gain pointers in the run, and the cost report needs its bytes before. Every in-scope
    # level sits under the anchor (the tree walk starts there, the chain walk stops there), so
    # relative_to cannot fail. The levels are the ones derive's own walk found (_derive_walk).
    for lvl in levels:
        dst = out / "levels" / lvl.relative_to(anchor)
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lvl / LEVEL_FILE, dst / LEVEL_FILE)
    return entries, _write_manifest(out, anchor=anchor, scope=scope, start=start,
                                    entries=entries, levels=levels)


def _manifest_shape_error(data: object) -> str | None:
    """Why `data` is not a manifest this tool wrote, or None when it is one. PURE."""
    if not isinstance(data, dict):
        return f"the top level is {type(data).__name__}, not an object"
    if not isinstance(data.get("anchor"), str):
        return "it has no 'anchor' string"
    entries = data.get("entries")
    if not isinstance(entries, list):
        return "it has no 'entries' list"
    for key in ("scope", "start"):
        if key in data and not isinstance(data[key], str):
            return f"its '{key}' is not a string"
    for key in ("exclude", "levels"):
        value = data.get(key, [])
        if not (isinstance(value, list) and all(isinstance(p, str) for p in value)):
            return f"its '{key}' is not a list of strings"
    for i, e in enumerate(entries):
        if not (isinstance(e, dict) and isinstance(e.get("level"), str)
                and isinstance(e.get("slug"), str)):
            return f"entry {i} is not an object with 'level' and 'slug' strings"
    return None


def load_manifest(out: Path) -> dict:
    """The manifest in `out`, validated. A truncated or hand-edited one is a typed refusal."""
    path = Path(out) / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise StoreManifestError(f"cannot read {path}: {exc}") from exc
    except ValueError as exc:                    # includes UnicodeDecodeError
        raise StoreManifestError(f"{path} is not valid JSON: {exc}") from exc
    why = _manifest_shape_error(data)
    if why:
        raise StoreManifestError(f"{path} is not a store manifest: {why}")
    return data


def content_compared(data: dict) -> bool:
    """Whether a loaded manifest recorded hook and body digests, so verify compared them. PURE."""
    return all(e.get("hook_sha") and e.get("body_sha") for e in data["entries"])


def verify(out: Path) -> Diff:
    """Re-derive the live tree with the manifest's own scope and diff it."""
    data = load_manifest(out)
    before = [Entry.from_dict(d) for d in data["entries"]]
    anchor = Path(data["anchor"])
    after = derive(anchor, scope=data.get("scope", "tree"),
                   start=Path(data.get("start", str(anchor))),
                   exclude=tuple(Path(p) for p in data.get("exclude", [])))
    return diff(before, after)


# ---- the cost report: what each level's always-loaded block weighs, before and after -----------

@dataclass(frozen=True)
class LevelCost:
    """One level's pointer block before the run and now. `bytes_before` is None when the backup
    holds no readable copy of the level, so an unknown is never printed as a zero."""

    level: str
    bytes_before: int | None
    bytes_after: int
    pointers_before: int
    pointers_after: int
    arrived: tuple[str, ...] = ()
    left: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        """Unknown bytes before are not a change: with no copy to compare, every level of an old
        manifest read as changed, and a reader explained moves that never happened. Such a level
        is still named in the skipped line, and its pointers still decide."""
        return ((self.bytes_before is not None and self.bytes_before != self.bytes_after)
                or self.pointers_before != self.pointers_after or bool(self.arrived or self.left))

    def as_dict(self) -> dict:
        return {"level": self.level, "bytes_before": self.bytes_before,
                "bytes_after": self.bytes_after, "pointers_before": self.pointers_before,
                "pointers_after": self.pointers_after, "arrived": list(self.arrived),
                "left": list(self.left)}


def block_bytes(text: str) -> int:
    """UTF-8 bytes of the pointer block as the engine bounds it (the managed fences when present,
    else the whole text). PURE. Prose around the block is not counted: the cost this reports is
    the index a dream changes, not hand-written text beside it."""
    return len(uuid_store.pointer_region(text).encode("utf-8"))


def _copy_text(out: Path, anchor: Path, level: str) -> str | None:
    """The backup's copy of one level, or None when it is missing or cannot be read."""
    try:
        rel = Path(level).relative_to(anchor)
        return (Path(out) / "levels" / rel / LEVEL_FILE).read_text(encoding="utf-8-sig")
    except (ValueError, OSError, UnicodeDecodeError):
        return None


def _live_texts(anchor: Path, data: dict) -> dict[str, str]:
    """Every in-scope live level's text, read with the manifest's own scope. Raises Unreadable."""
    unreadable: list[str] = []
    levels = scope_levels(anchor, scope=data.get("scope", "tree"),
                          start=Path(data.get("start", str(anchor))),
                          exclude=tuple(Path(p) for p in data.get("exclude", [])),
                          unreadable=unreadable)
    texts: dict[str, str] = {}
    for lvl in levels:
        text = read_level_text(lvl / LEVEL_FILE, unreadable)
        if text is not None:
            texts[str(lvl)] = text
    if unreadable:
        raise Unreadable(sorted(unreadable))
    return texts


def _depth_key(level: str) -> tuple[int, str]:
    return (len(Path(level).parts), level)


def cost_report(out: Path) -> tuple[list[LevelCost], list[str]]:
    """Per-level block state, backup copy against the live file, top first; plus `skipped` lines.

    State, not move events: a lift that merges two sibling copies into one top copy is an add and
    two removes to the diff, while here it is one slug ARRIVED at the top and LEFT at both
    siblings. Pointer counts and slugs before come from the manifest entries, which every manifest
    has; only the bytes need the level copy. A level with no readable copy reports
    `bytes_before` None and is named in `skipped`. A level absent from a manifest's recorded
    `levels` list did not exist at backup time, so its bytes before are a true 0; a manifest
    written before that list existed cannot prove it, so there it is None too."""
    data = load_manifest(out)
    anchor = Path(data["anchor"])
    slugs_before: dict[str, set[str]] = {}
    for e in data["entries"]:
        slugs_before.setdefault(e["level"], set()).add(e["slug"])
    recorded = data.get("levels")
    copied = set(recorded) if recorded is not None else set(slugs_before)
    live = _live_texts(anchor, data)
    costs: list[LevelCost] = []
    unknown: list[str] = []
    for level in sorted(copied | set(slugs_before) | set(live), key=_depth_key):
        if level in copied:
            text = _copy_text(out, anchor, level)
            before_bytes = None if text is None else block_bytes(text)
        else:
            before_bytes = 0 if recorded is not None else None
        if before_bytes is None:
            unknown.append(level)
        after_text = live.get(level, "")
        after = {e.slug for e in parse_level(after_text, level)}
        before = slugs_before.get(level, set())
        costs.append(LevelCost(level=level, bytes_before=before_bytes,
                               bytes_after=block_bytes(after_text) if level in live else 0,
                               pointers_before=len(before), pointers_after=len(after),
                               arrived=tuple(sorted(after - before)),
                               left=tuple(sorted(before - after))))
    skipped = [] if not unknown else [
        f"block bytes before not known for {len(unknown)} level(s): the backup holds no readable "
        "copy of them, or the manifest predates level copies, so their bytes_before is null "
        "rather than 0: " + "; ".join(unknown)]
    return costs, skipped


def _render_costs(costs: list[LevelCost]) -> str:
    changed = [c for c in costs if c.changed]
    if not changed:
        return "pointer blocks: no level changed"
    lines = ["pointer blocks (changed levels, top first):"]
    for c in changed:
        before = "?" if c.bytes_before is None else str(c.bytes_before)
        delta = "" if c.bytes_before is None else f" ({c.bytes_after - c.bytes_before:+d})"
        lines.append(f"  {c.level}  bytes {before} -> {c.bytes_after}{delta}  pointers "
                     f"{c.pointers_before} -> {c.pointers_after}  arrived {len(c.arrived)}  "
                     f"left {len(c.left)}")
    return "\n".join(lines)


# ---- CLI ---------------------------------------------------------------------------------------

def _emit(as_json: bool, ok: bool, command: str, data: dict, text: str,
          skipped: list[str] | None = None, error: str | None = None) -> None:
    """The envelope under --json, else `text` - on stdout for an answer, on stderr for an error."""
    if as_json:
        env = {"ok": ok, "command": command, "data": data, "skipped": list(skipped or [])}
        if error is not None:
            env["error"] = error
        print(json.dumps(env, indent=2))
    elif error is not None:
        print(text, file=sys.stderr)
    else:
        print(text)


def _render_diff(d: Diff) -> str:
    if d.identical:
        return "IDENTICAL: the tree matches the manifest"
    lines = ["DIFFERS from the manifest:"]
    lines += [f"  removed  {e.slug}  ({e.level})" for e in d.removed]
    lines += [f"  added    {e.slug}  ({e.level})" for e in d.added]
    lines += [f"  changed  {c.slug}  ({', '.join(c.what)})" for c in d.changed]
    lines += [f"  moved    {e.slug}  -> {e.level}" for e in d.moved]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = EnvelopeArgumentParser(description=(__doc__ or "store_manifest").splitlines()[0],
                               envelope_command="store_manifest")
    sub = p.add_subparsers(dest="cmd", required=True)

    bk = sub.add_parser("backup", help="copy the in-scope stores and record the manifest")
    bk.add_argument("--from", dest="start", default=".", help="a dir inside the tree")
    bk.add_argument("--scope", choices=["tree", "chain"], default="tree",
                    help="tree = every level under the anchor; chain = ancestors of --from only")
    bk.add_argument("--out", required=True, help="where to write the backup and manifest")
    bk.add_argument("--json", action="store_true", dest="as_json")

    vf = sub.add_parser("verify", help="re-derive the tree and diff it against the manifest")
    vf.add_argument("--out", required=True, help="the backup dir holding manifest.json")
    vf.add_argument("--json", action="store_true", dest="as_json")
    return p


def main(argv: list[str] | None = None) -> int:
    utf8_stdio()
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "backup":
            start = Path(args.start).expanduser().resolve()
            if not start.is_dir():
                # A typo'd --from would otherwise climb to an ancestor and back up ITS chain.
                raise StoreManifestError(f"--from {start} is not an existing directory")
            entries, path = backup(root=start, scope=args.scope, start=start,
                                   out=Path(args.out).expanduser())
            _emit(args.as_json, True, "backup",
                  {"entries": len(entries), "manifest": str(path), "scope": args.scope},
                  f"backed up {len(entries)} pointer(s) ({args.scope} scope) -> {path}")
            return 0
        out = Path(args.out).expanduser()
        d = verify(out)
        compared = content_compared(load_manifest(out))
        costs, cost_skipped = cost_report(out)
        skipped = [] if compared else [
            "hooks and bodies not compared: the manifest predates their digests, so only level, "
            "slug, title and pin were checked"]
        data = dict(d.as_dict(), content_compared=compared,
                    levels=[c.as_dict() for c in costs])
        text = (_render_diff(d) + ("" if compared else "\n(" + skipped[0] + ")")
                + "\n" + _render_costs(costs)
                + "".join("\n(" + line + ")" for line in cost_skipped))
        skipped += cost_skipped
        # ok means "ran without error" (false only on exit 2); "differs" is the answer, exit 1
        _emit(args.as_json, True, "verify", data, text, skipped)
        return 0 if d.identical else 1
    except (StoreManifestError, OSError) as exc:
        # OSError: a copy or manifest write that failed part-way (full disk, read-only target).
        skipped = exc.paths if isinstance(exc, Unreadable) else []
        _emit(getattr(args, "as_json", False), False, args.cmd, {"error": str(exc)},
              f"error: {exc}", skipped, error=str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
