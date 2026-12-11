# Review checklist - queued contributions, batch b02 (2026-12-11)

Change: entry E038. sinks-and-deployment.md, journald section: a field value is sent as
`str(value)`, so a nested dict or list lands as one field holding its Python repr and
`None`/`True`/`False` arrive as text; flatten a value in the app to query it. Frontmatter and
SKILL.md unchanged.

- [x] Decisions: none - documents measured adapter behaviour; no rule removed or reversed
- [x] Ledger read (`skill_decisions.py show coding-python-logging`, one rule entry, untouched);
      `check` reports 0 findings.
- [x] Measured with lib_log_rich 8.2.2: the journald field encoder gives a nested dict as one
      field holding its repr, and `None`/`True` as the text `None`/`True`.
- [x] Width check over the added lines: no line over 100 columns, ASCII only.
- [x] GREEN, haiku text-only probe, 3 scenarios: flattened `pass_findings` into
      `pass_findings_unreachable`, quoting "flatten it in the app before logging"; matched
      `journalctl OK=True`; said `json.dumps` still gives one opaque field.
- [x] Probe gaps declined: a "greater than" query is journalctl's own matching, outside the
      skill; whether a None extra is kept is answered by the sentence ("arrive as the text `None`").
- [x] Twin step DEFERRED: the lib_log_rich repo has an uncommitted `handover.md` and a local
      backlog branch, so its `skills/python-logging` twin was not touched; it needs this same
      text once that repo is free.
