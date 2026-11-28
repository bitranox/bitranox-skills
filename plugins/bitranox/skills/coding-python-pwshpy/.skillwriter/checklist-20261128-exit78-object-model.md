# skill-writer checklist - coding-python-pwshpy (2026-11-28, exit 78 and the object model)

Change: regenerated from the tool repo's `skills/using-pwsh/SKILL.md` at pwshpy 1.13.2 (tag
`v1.13.2`), with the `name:` line set back to `coding-python-pwshpy`. Two paragraphs change: the
exit-code list gains exit 78 (a configuration `config` or `logdemo` cannot load, or a permission
setting `config-deploy` refuses), and the "Every public name" paragraph gains the object model
(`Pipeline`, `PSRecord`), the enums `AceType`, `AclEntryKind` and `FileItemType` with one-phrase
meanings, and the records `CimInstance`, `CimMethodResult`, `PSObjectRecord`, `PSInvocationResult`.
Frontmatter unchanged; no other section touched.

- [x] Receipt held (`skill_receipt.py start meta-skill-writer`).
- [x] Step 0b: `skill_decisions.py show coding-python-pwshpy` (all, and rejected/removed) printed
      no entries, so no decision is reversed.
- [x] Diff before the change, tool copy against this copy: only the `name:` line and the two
      paragraphs above differed, so the regeneration carries no other text.
- [x] RED/GREEN: run on the byte-identical text in the tool repo, recorded in its
      `skills/using-pwsh/.skillwriter/checklist-20261127-exit78-object-model.md`. RED on the
      pre-edit text (`opus`, `haiku`): NONE or a guess for the exit code of a configuration that
      cannot load, for what the listing calls return, for the base of every record and for the
      input of `new_item`. GREEN (`haiku`, `opus`, 6 cells): every answer a verbatim quote of the
      new text, `AceType` told apart from `AclEntryKind`.
- [x] Claims checked by running the released tool: `pwshpy --set lib_log_rich.console_level=NOPE
      config` and `LOG_CONSOLE_LEVEL=NOPE pwshpy logdemo` each print one `Error: lib_log_rich: ...`
      line and exit 78; `Pipeline`, `PSRecord`, `AclEntryKind` and `FileItemType` are in
      `pwshpy.__all__` at 1.13.2.
- [x] Gaps DECLINED (reasons in the tool repo's checklist): where `--set` goes (routed to
      `CONFIG.md` by the Further reading table), `Pipeline` methods (the "Core idea" and "Library"
      sections), the scope of "From `pwshpy`:", "Errors: listed above", the exit 13 phrasing.
- [x] Width check over the added lines: no line over 100 columns, no fence changed.
- [x] Version-history finder over the added lines: no hit (control phrase hits).
- [x] Address sweep over the added lines: no address, MAC, home or temp path.
- [x] No session narrative or private provenance in the skill or this artifact.

Decisions: none - a regeneration from the twin, no rule added, removed or rejected
