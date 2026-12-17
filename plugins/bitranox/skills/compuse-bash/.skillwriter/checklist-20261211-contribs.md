# Checklist: compuse-bash - contribution batch 2026-12-11

- [x] Change: New row: lines that look duplicated in output built from two reads of one file.
- [x] Entries: E231 (E027 dropped: already covered)
- [x] Decisions: none - one table row added; show listed no rule it touches
- [x] Verified:
  - Overlap reproduced locally with sed -n A,Bp plus tail on a scratch file; it also occurs when B
    is inside the file (the entry limited it to B past EOF; widened).
- [x] GREEN probe (haiku, text-only): Applied: counted with grep -c -F before deleting anything.
      Quote: "Before fixing duplicate lines, confirm with ONE read".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check compuse-bash`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
