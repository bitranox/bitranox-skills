# Checklist: coding-python-use-modern-libraries - contribution batch 2026-12-11

- [x] Change: Description gains "writing a subagent brief or design that names a library API" (588
      characters); two Notes bullets: the mcp SDK import cost, lazy click group and the pywin32
      free-threaded Windows gap; a brief that names an API passes it on as fact.
- [x] Entries: E017, E019
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - mcp 2.3.0 requires pywin32>=311 on win32; pywin32 312 has no cp314t/cp315t wheel and no sdist:
    checked on PyPI metadata and with uv tree --invert.
  - Import of mcp.server.mcpserver about 0.36 s warm with mcp 2.3.0: measured locally.
  - Description length 588: measured with yaml.safe_load of the frontmatter.
- [x] GREEN probe (haiku, text-only): Applied: put the import inside get_command, named pywin32 as
      the cause, rewrote the brief off mcp.server.fastmcp. Quote: "Check every library API a brief
      names against this table or the installed package before sending it."
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check coding-python-use-modern-libraries`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
