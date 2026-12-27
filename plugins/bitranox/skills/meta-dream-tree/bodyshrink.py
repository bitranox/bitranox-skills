# /// script
# requires-python = ">=3.14"
# ///
"""Find memory fact bodies that are now much smaller than they were earlier in the store's history.

Why: a fact body cut to a fraction of its text reads as a complete, shorter fact. Nothing else
in a dream notices: the pointer still resolves, the frame still parses, and `--check-tree` sees no
problem. A truncation shipped by a bulk commit (one that commits whatever other sessions left
uncommitted, a script that wrote a partial body) stays until a reader happens to see the cut text.
`factedit.py apply` refuses a large shrink at write time; this scan finds one that got past it.

What it does: walks the git history of the store's `facts/` directory (`--since`, default 90 days,
read with `git log --raw`, renames off), sizes every version of each body with one
`git cat-file --batch-check` process, and keeps the LARGEST size each path had. It then compares
each body as it stands on disk with that size and reports every one below `--ratio` (default 0.5)
of it, provided the largest version was at least `--min-bytes` (default 400). A path no longer on
disk (archived, renamed) is skipped: a fact that left `facts/` is not a truncated one.

A reported body is a CANDIDATE: a deliberate trim (a dedup, a fold into a skill) looks the same.
Read the stored text beside the version named in `largest_commit`
(`git -C <store> show <commit>:facts/<slug>.md`; a `<sha>^` there is the parent of the commit
that changed it, the oldest version the window saw) and restore it only when the cut lost content.

Memory: one record per path (its largest size and the commit holding it); the history is read as a
stream and each blob is sized as it is met, so nothing grows with the number of commits.

Exit codes: 0 = no body shrank, 1 = at least one did, 2 = error (no store, the store is not a git
repository, git failed, or the window holds no version of any body). --json prints the envelope
{ok, command, data, skipped} on every exit, with an `error` key on exit 2.

Run (from the plugin root):
  `uv run skills/meta-dream-tree/bodyshrink.py --store /path/to/anchor --json`
Pure standard library; Python 3.14+.

Decisions:
    The baseline is the largest size inside a window, not over all history. Why: a deliberate trim
    is legitimate and would otherwise be reported on every run forever; inside the window a
    truncation is still recent enough to restore from the commit the scan names. Reopen if a
    truncation older than the window is found that a deep dream would have caught. Pinned by
    test_a_shrink_older_than_the_window_is_not_reported.
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

STORE_DIRNAME = ".claude-memory"
FACTS = "facts"
_ZERO = "0" * 40
#: git reads these before the cwd; an inherited one would answer for another repository
_GIT_SCOPE_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                   "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE")


class ScanError(RuntimeError):
    """A scan that could not run; the message says why."""


@dataclass(frozen=True, slots=True)
class Largest:
    """The largest version a body path had inside the window, and the commit that holds it."""

    size: int
    commit: str
    date: str


@dataclass(frozen=True, slots=True)
class Shrunk:
    """One body now under the ratio of its largest version."""

    slug: str
    now_bytes: int
    largest_bytes: int
    largest_commit: str
    largest_date: str

    def to_data(self) -> dict[str, object]:
        """The row as the JSON envelope carries it."""
        return {"slug": self.slug, "now_bytes": self.now_bytes,
                "largest_bytes": self.largest_bytes, "largest_commit": self.largest_commit,
                "largest_date": self.largest_date,
                "ratio": round(self.now_bytes / self.largest_bytes, 3)}


def store_dir(path: Path) -> Path:
    """The store directory for `path`: the path itself when it holds `facts/`, else its
    `.claude-memory/`. Raises ScanError when neither exists."""
    for candidate in (path, path / STORE_DIRNAME):
        if (candidate / FACTS).is_dir():
            return candidate
    raise ScanError("no %s/ under %s or %s" % (FACTS, path, path / STORE_DIRNAME))


def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _GIT_SCOPE_VARS}
    env["LC_ALL"] = "C"
    return env


def _parse_raw(line: str) -> list[tuple[str, str, bool]]:
    """(blob, path, is_old_side) for each non-zero blob a `git log --raw` line names. PURE.

    `:100644 100644 <old> <new> M<TAB>facts/x.md`: both sides are versions the path had; the old
    side is held by the commit's parent, the new side by the commit itself."""
    meta, _tab, path = line.partition("\t")
    fields = meta.split()
    if len(fields) < 5 or not path:
        return []
    return [(blob, path, old) for blob, old in ((fields[2], True), (fields[3], False))
            if blob != _ZERO]


def largest_versions(store: Path, since: str) -> dict[str, Largest]:
    """path -> its largest version inside the window. Streams `git log` into one
    `git cat-file --batch-check` process; holds one record per path."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    log_cmd = ["git", "-C", str(store), "log", "--since=" + since, "--no-renames", "--raw",
               "--no-abbrev", "--format=@%H %ad", "--date=short", "--", FACTS + "/"]
    cat_cmd = ["git", "-C", str(store), "cat-file", "--batch-check=%(objectsize)"]
    best: dict[str, Largest] = {}
    sized: dict[str, int] = {}
    try:
        log = subprocess.Popen(log_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env=_git_env(), text=True, encoding="utf-8", errors="replace")
        cat = subprocess.Popen(cat_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               env=_git_env(), text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ScanError("could not run git: %s" % exc) from exc
    assert log.stdout and cat.stdin and cat.stdout
    commit, date = "", ""
    for line in log.stdout:
        line = line.rstrip("\n")
        if line.startswith("@"):
            commit, _sp, date = line[1:].partition(" ")
            continue
        for blob, path, old in _parse_raw(line) if line.startswith(":") else []:
            size = sized.get(blob)
            if size is None:
                cat.stdin.write(blob + "\n")
                cat.stdin.flush()
                answer = cat.stdout.readline().strip()
                size = int(answer) if answer.isascii() and answer.isdigit() else -1
                if len(sized) > 4096:
                    sized.clear()             # a bounded cache: a blob seldom recurs far apart
                sized[blob] = size
            held = best.get(path)
            # an equal size from the commit itself names the version better than its parent
            better = held is None or size > held.size or (
                size == held.size and not old and held.commit.endswith("^"))
            if size > 0 and better:
                best[path] = (Largest(size=size, commit=commit + "^", date="before " + date)
                              if old else Largest(size=size, commit=commit, date=date))
    cat.stdin.close()
    cat.wait()
    err = log.stderr.read() if log.stderr else ""
    if log.wait() != 0:
        raise ScanError("git log failed in %s: %s" % (store, err.strip() or "no message"))
    return best


def shrunk_bodies(store: Path, best: dict[str, Largest], ratio: float,
                  min_bytes: int) -> list[Shrunk]:
    """Every body on disk now under `ratio` of its largest version, largest loss first."""
    out: list[Shrunk] = []
    for path, largest in best.items():
        if largest.size < min_bytes:
            continue
        try:
            now = (store / path).stat().st_size
        except FileNotFoundError:
            continue                          # archived or renamed: not a truncation
        if now < largest.size * ratio:
            out.append(Shrunk(slug=Path(path).stem, now_bytes=now, largest_bytes=largest.size,
                              largest_commit=largest.commit, largest_date=largest.date))
    out.sort(key=lambda s: (s.now_bytes - s.largest_bytes, s.slug))
    return out


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bodyshrink.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--store", required=True,
                   help="the tree's anchor, or its .claude-memory directory")
    p.add_argument("--since", default="90.days", help="git log window (default 90.days)")
    p.add_argument("--ratio", type=float, default=0.5,
                   help="report a body now under this share of its largest version (default 0.5)")
    p.add_argument("--min-bytes", type=int, default=400,
                   help="ignore bodies whose largest version was smaller (default 400)")
    p.add_argument("--json", action="store_true", help="print the JSON envelope")
    return p


def _emit(as_json: bool, ok: bool, data: dict[str, object], text: str) -> None:
    if as_json:
        print(json.dumps({"ok": ok, "command": "bodyshrink", "data": data, "skipped": []}))
    elif text:
        print(text)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not 0 < args.ratio < 1:
        _emit(args.json, False, {"error": "--ratio must be between 0 and 1"}, "")
        print("bodyshrink: --ratio must be between 0 and 1", file=sys.stderr)
        return 2
    try:
        store = store_dir(Path(args.store).expanduser().resolve())
        best = largest_versions(store, args.since)
        if not best:
            raise ScanError("the window %s holds no version of any body in %s/%s; widen --since"
                            % (args.since, store, FACTS))
    except ScanError as exc:
        _emit(args.json, False, {"error": str(exc)}, "")
        print("bodyshrink: %s" % exc, file=sys.stderr)
        return 2
    rows = shrunk_bodies(store, best, args.ratio, args.min_bytes)
    lines = ["%s: %d bytes now, %d at %s (%s)" % (r.slug, r.now_bytes, r.largest_bytes,
                                                  r.largest_commit[:12], r.largest_date)
             for r in rows]
    summary = "%d of %d bodies changed in the window shrank below %.0f%% of their largest" % (
        len(rows), len(best), args.ratio * 100)
    _emit(args.json, True, {"store": str(store), "examined": len(best),
                            "shrunk": [r.to_data() for r in rows]},
          "\n".join(lines + [summary]))
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
