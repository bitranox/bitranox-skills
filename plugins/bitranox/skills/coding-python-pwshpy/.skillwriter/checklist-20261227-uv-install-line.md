# Review checklist - uv-only install lines (2026-12-27)

Change: the Install section carries the full one-line install, `[full]` and uvx commands of the
tool's INSTALL.md, says to install or update uv first (link to the install page), and adds the
library with the `[tool.uv]` cooldown block plus `uv add`. The pip line is gone. The description
says "both installed with uv". `pkg-config` joins the `[journald]` build needs. "Further reading"
uses `pwshpy --help` and `uv run python` in a project, and lists `INSTALL.md`.
Twin: pwshpy `skills/using-pwsh`, the same text apart from `name:`.

- [x] Ledger read (`skill_decisions.py show`, both forms): no entries.
- [x] Skill type: reference. Test: retrieval probes, text only, each asked for "Skill gaps".
- [x] RED (old Install and Further reading, `haiku`, 6 questions): no way to get uv (NONE), `pip
      install` inside a uv project, no command with a cooldown (NONE), and a plain `python -c
      "import pwshpy"` for a CLI-only install, which cannot import it.
- [x] GREEN (new text, `haiku` and `opus`, 7 questions, 14 answers): every install line whole, the
      `[tool.uv]` block before `uv add "pwshpy[full]"`, the five exempt packages named. Nothing the
      old text gave was lost.
- [x] Re-probe after the fixes (`haiku`, 3 questions on the changed sentences): the `[journald]`
      line, the merged `[tool.uv]` table and the "not importable" sentence all right, each quoted.
- [x] Gaps closed: event log named for library and CLI; merge into an existing `[tool.uv]`; library
      help needs a project.
- [x] Gaps declined: how to install uv, a missing PATH entry and replacing an install are on the
      linked INSTALL.md (sections "Install or update uv" and "Install pwshpy", "Update"); Debian
      package names, and installing .NET and PowerShell, are out of scope.
- [x] Commands: the three commands and the TOML block are extracted from INSTALL.md by script and
      occur once each. Resolved with `uv pip compile` for Python 3.15 (pwshpy 1.25.0, pythonnet
      3.2.1, systemd-python 235); `uv add --no-sync "pwshpy[full]"` resolved in an empty project;
      a doubled `[tool.uv]` table is refused by uv. The install and uvx lines were not executed.
- [x] Every `ps.<name>`, public type, command and option in SKILL.md exists in pwshpy 1.25.0; every
      `ps.<name>` and `pwshpy <command>` in `references/` too.
- [x] Description 739 characters, front matter parses with a YAML loader, ASCII only.
- [x] Width and fence check over the added lines: only the description line, one line by format, and
      the commands inside fences. No version history, no private address, host or path.

Decisions: d-20261227-cd54e451, d-20261227-643e89b6, d-20261227-dab6df4f
