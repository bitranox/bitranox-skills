# Review checklist - corrected statements, details moved into reference pages (2026-12-21)

Change: a review ran the skill's statements against pwshpy and found six wrong ones, six gaps and
four minor points; all are corrected. The details moved from SKILL.md into seven files in
`references/`. `references/pack-runner.md` describes the packed runner of pwshpy 1.23.0. The
description also names a script for a machine without Python and a relaunch with admin rights.
Twin: pwshpy `skills/using-pwsh/` (pwshpy 1.23.0), the whole directory.

- [x] Decisions: none - the text documents what pwshpy does; no rule of the skill was dropped.
- [x] Ledger read (`skill_decisions.py show coding-python-pwshpy`): no entries.
- [x] RED: each wrong statement was shown wrong by running pwshpy or by its source, for example
      `pwshpy cmdlet` printing `[]` with exit 0 while the backend reported an error, and iterating
      `ps.get_content(f)` giving characters where `Get-Content` gives lines.
- [x] RED, size: the old body had 48,577 characters, so a compaction (it keeps the first 20,000)
      dropped the exception order, all exit codes, the `.ps1` traps and the pack section.
- [x] GREEN, size: the body has fewer than 20,000 characters (checked at commit time).
- [x] GREEN, routing (text-only probes: which file do you read for this task): opus 15 of 15, haiku
      14 of 15; after keywords were added to the reference list, haiku 8 of 8 on a second set.
- [x] The runner page was checked against `pack_runner.ps1` of pwshpy 1.23.0: the machine folder,
      the version check at every start, the three notice lines, the dropped variables, exit 127.
- [x] Not checked: nothing of the review ran on macOS, and the .NET backend was not available, so
      statements about `[full]` rest on the source and the docs.
- [x] Every page is named in SKILL.md with when to read it, and every link target exists.
- [x] ASCII only; present tense, no version history; no host names or private paths.
