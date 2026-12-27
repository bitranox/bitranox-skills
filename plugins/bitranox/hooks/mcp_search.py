"""Optional memory-MCP (basic-memory) SEARCH integration for cross-project recall.

`basic-memory` ships a CLI (`basic-memory tool search-notes`) that queries its index READ-ONLY. When
present, enabled (`mcp_search: auto`), and it returns usable hits, recall/gather can use them to
sharpen cross-project results; otherwise they fall back to the built-in keyword scan. Never a hard
dependency - every path degrades to keyword (self-healing).

SAFETY: this module only READS (search-notes). basic-memory's file-writing SYNC is a SEPARATE,
user-driven step (`basic-memory project add <name> <path>` over the workspace) - nothing here triggers
it. If you point basic-memory at your live curated files, ensure ITS sync settings do not rewrite them
(verify against the installed basic-memory version; config keys drift between versions - do not assume
`ensure_frontmatter_on_sync`/`disable_permalinks`/`format_on_save` still exist).

Pure standard library; ASCII output.
"""

import json
import os
import sys
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module
import self_improve_signals as sig

if TYPE_CHECKING:
    import shutil
    import subprocess
else:
    shutil = lazy_module("shutil")
    subprocess = lazy_module("subprocess")

_CLI = "basic-memory"


class SearchMode(StrEnum):
    """The `mcp_search` knob; the values are the strings the settings CLI writes."""

    OFF = "off"
    AUTO = "auto"

# A batch-file shim runs under cmd.exe, which re-parses its command line: `&`, `|` and `%VAR%` in
# the free-text query would be read by cmd rather than handed to the CLI. No quoting makes that
# safe for arbitrary text, so such a shim is not used and the caller keeps its keyword scan.
_BATCH_SUFFIXES = (".bat", ".cmd")


def _executable():
    """Absolute path of the CLI to run, or None when it is absent or only a batch-file shim.

    Resolved by the same lookup that decides availability, and RUN by that path: handed the bare
    name, Windows' CreateProcess searches PATH on its own and finds only an `.exe`, so the lookup
    could say "available" for a program the run then cannot start.
    """
    path = shutil.which(_CLI)
    if path is None or path.lower().endswith(_BATCH_SUFFIXES):
        return None
    return path


def available():
    """True if a runnable basic-memory CLI (not a batch-file shim) is on PATH."""
    return _executable() is not None


def search_mode():
    """The `mcp_search` knob as a SearchMode. A value naming no mode is reported on stderr and
    read as OFF: only a hand edit can write one (the settings CLI accepts off and auto alone),
    and an unreadable intent must not start an external program the user may have meant to
    disable. Never raises, so a caller inside a hook cannot wedge a turn over it."""
    raw = sig.load_config().get("mcp_search", SearchMode.AUTO.value)
    try:
        return SearchMode(raw)
    except ValueError:
        print("mcp_search: config value %r is neither %s; using off (keyword scan only)"
              % (raw, " nor ".join(repr(m.value) for m in SearchMode)), file=sys.stderr)
        return SearchMode.OFF


def enabled():
    """True if the `mcp_search` knob is `auto` AND the CLI is available. `off` -> keyword scan only."""
    return search_mode() == SearchMode.AUTO and available()


def _config():
    """basic-memory's config as a dict; {} when it is missing, unreadable or not a JSON object."""
    try:
        data = json.loads((Path.home() / ".basic-memory" / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def watched_roots():
    """Filesystem paths basic-memory has a project for (so it would index files under them)."""
    projects = _config().get("projects")
    if not isinstance(projects, dict):
        return []
    out = []
    for v in projects.values():
        if isinstance(v, dict) and v.get("path"):
            out.append(str(v["path"]))
    return out


def covers(path):
    """True if some basic-memory project path is an ANCESTOR of `path` (so search would index it).
    Used to decide whether the MCP index actually spans the curated tree we care about."""
    try:
        target = str(Path(path).resolve())
    except OSError:
        return False
    for root in watched_roots():
        try:
            r = str(Path(root).resolve())
            if os.path.commonpath([target, r]) == r:
                return True
        except (OSError, ValueError):
            continue
    return False


def search(query, limit=10, timeout=20):
    """Read-only cross-project search via `basic-memory tool search-notes`. Returns a ranked list of
    result identifiers (permalinks/paths/titles), or None on any failure/empty output/error (the caller
    then falls back to the keyword scan). Never raises; never writes.

    `query` is a string or an iterable of keywords. It goes after a `--`, so a query that starts
    with `-` (`--no-verify hook bypass`) is searched for rather than parsed as an option."""
    executable = _executable() if query else None
    if executable is None:
        return None
    try:
        q = query if isinstance(query, str) else " ".join(str(k) for k in query if k)
        page_size = str(int(limit))
    except (TypeError, ValueError, OverflowError):    # OverflowError: int(float("inf"))
        return None
    if not q.strip():
        return None
    try:
        r = subprocess.run([executable, "tool", "search-notes", "--page-size", page_size, "--", q],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    out = (r.stdout or "").strip()
    low = out.lower()
    if not out or low.startswith("error") or "no projects" in low or "project not found" in low:
        return None
    try:                                     # some builds emit JSON
        data = json.loads(out)
        if isinstance(data, dict):
            data = data.get("results") or data.get("items") or data.get("notes") or []
        hits = [str(x.get("permalink") or x.get("file_path") or x.get("path") or x.get("title"))
                for x in data if isinstance(x, dict)]
        hits = [h for h in hits if h and h != "None"]
        return hits or None
    except (ValueError, TypeError):
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        return lines or None
