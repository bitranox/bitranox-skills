"""Shipped text never advertises a slash command that Claude Code does not resolve.

The plugin has no `commands/` dir: a skill is served as `/bitranox:<name>` and, unqualified, as
`/<name>`. A short form that drops the category prefix (`/dream-nap` for `meta-dream-nap`) is not a
command: a headless probe typing it got the harness's `unknown_command_fallback` record, while
`/meta-dream-nap` and `/bitranox:meta-dream-nap` both expanded the skill. A reader who copies such
an alias from a description, a skill body, a doc or a hook's nudge gets "isn't a command".

The check is generic over every skill directory rather than a list of the aliases once removed, so
a new skill's dropped-prefix form is caught too.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
SKILLS = REPO / "plugins" / "bitranox" / "skills"


def _alias_pattern() -> re.Pattern[str]:
    """`/<rest>` (optionally `bitranox:`-qualified) for each skill `<category>-<rest>` whose
    `<rest>` is not itself a skill. The lookbehind skips path segments (`bin/x`, `$(...)/bmk`,
    `~/x`, and one after a placeholder: `<common>/worktrees`, `[dir]/worktrees`); the lookahead
    skips longer names (`self-improve-audit`) and file names (`x.py`)."""
    names = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
    rests = sorted({n.split("-", 1)[1] for n in names if "-" in n} - names, key=len, reverse=True)
    alt = "|".join(re.escape(r) for r in rests)
    return re.compile(r"(?<![\w./:~$)>\]-])/(?:bitranox:)?(" + alt + r")(?![\w/-]|\.\w)")


def _shipped_texts() -> list[Path]:
    files = sorted(SKILLS.glob("*/SKILL.md")) + sorted(SKILLS.glob("*/references/*.md"))
    files += sorted((REPO / "plugins" / "bitranox" / "hooks").glob("*.py"))
    files += sorted((REPO / "docs").glob("*.md")) + [REPO / "README.md"]
    return files


def test_pattern_flags_an_alias_and_spares_real_names() -> None:
    pat = _alias_pattern()
    assert pat.search('on "nap", "/dream-nap", "quick tidy"')
    assert pat.search("via /collect-knowledge. Counts")
    assert pat.search("`/bitranox:dream-tree`")
    assert pat.search("then run /worktrees there")
    for fine in ("/bitranox:meta-dream-nap", "/meta-dream-nap", "$(uv tool dir --bin)/bmk",
                 "~/.claude/self-improve-audit/x", "hooks/self-improve-gate.py", "/usr/bin/git",
                 "`<common>/worktrees`", "[dir]/worktrees"):
        assert not pat.search(fine), fine


def test_no_shipped_text_names_a_short_alias() -> None:
    pat = _alias_pattern()
    files = _shipped_texts()
    assert len(files) > 150, "scanned only %d files: the globs no longer reach the tree" % len(files)
    hits = [
        "%s:%d: %s" % (f.relative_to(REPO), i, m.group(0))
        for f in files
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
        for m in pat.finditer(line)
    ]
    assert not hits, ("short slash aliases are not commands; write /bitranox:<skill> (a path "
                      "segment that only looks like one: put a word character or `.` before "
                      "its `/`):\n" + "\n".join(hits))
