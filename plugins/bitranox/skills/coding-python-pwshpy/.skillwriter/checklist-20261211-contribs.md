# Review checklist - queued contributions, batch b02 (2026-12-11)

Change: entries E095 and E164. After the `get_process` note: a `ProcessInfo` carries no command
line; read it from `ps.get_cim_instance("Win32_Process", where=...)` and
`properties["CommandLine"]`, not `wmic`. The `.ps1` traps table gains two rows
(`Get-Content -Raw | ConvertTo-Json` on 5.1; `-File s.ps1 a,b` as one string on 5.1 and 7), its
heading counts eleven traps, and the note below the table names the versions checked.
Frontmatter unchanged.

- [x] Decisions: none - additions describe measured behaviour; no recorded decision touched
- [x] Ledger read (`skill_decisions.py show coding-python-pwshpy`: no entries); `check` reports 0.
- [x] Verified in pwshpy origin/master: `ProcessInfo` fields (pid, ppid, name, status, username,
      memory_rss, create_time; no command line); `get_cim_instance(class_name, *, where=...,
      namespace=...)`.
- [x] Measured on a Windows host: Windows PowerShell 5.1.26100 serialises
      `Get-Content -Raw | ConvertTo-Json` as an object with `PSPath` and the other provider
      properties, a `[string]` cast and `[IO.File]::ReadAllText` give a plain string, pwsh 7.6.3
      does not show the trap; `-File c.ps1 a,b` into `[string[]]` gives one element on both.
- [x] Narrowed: the entry's hashtable form was not measured, so the row names only the piped form.
- [x] Width check over the added non-table lines: no line over 100 columns, ASCII only.
- [x] GREEN, haiku text-only probe, 3 scenarios: used `get_cim_instance` and
      `properties["CommandLine"]` to find the `-m watchdog_b` pid; cast with `[string]` on 5.1;
      split with `-split ','` or passed separate arguments.
- [x] Probe gaps declined: the stop call (`stop_process`) is in the skill's command table, outside
      the excerpt; the nine elided rows stand in the skill.
- [x] Twin step DEFERRED: the pwshpy repo has a dirty `uv.lock`, a local master ahead of origin
      with a commit from 2026-12-11 and another worktree, so its `skills/using-pwsh` twin was not
      touched; it needs this same text once that repo is free.
