# Review checklist - listings that skip an item, and `strict` (2026-12-22)

Change: SKILL.md and `references/errors.md` say that `get_volume()` and
`get_child_item(..., recurse=True)` skip an unreadable item with a WARNING and take `strict=True`,
like `get_service()` and `get_scheduled_task()`; that the path given to `get_child_item` is never
skipped; and that a Windows drive with no medium is left out of `get_volume()` without a warning.
Twin: pwshpy `skills/using-pwsh`, the same text.

- [x] Decisions: none - the text documents what pwshpy does; no rule of the skill was dropped
- [x] Ledger read (`skill_decisions.py show coding-python-pwshpy`): no entries.
- [x] RED (text-only probe on the old SKILL.md plus `errors.md`, 6 questions, `opus` and `haiku`):
      both said the two listings skip silently and that no `get_child_item` call can prove a file is
      absent; the unlistable start path was a guess and the empty drive got NONE.
- [x] GREEN (the same questions on the new text, `opus` and `haiku`, 12 answers): all correct, each
      with a quote; both wrote `ps.get_child_item("/data", recurse=True, strict=True)`. The
      `get_service()` answer is right in both arms, so nothing was lost.
- [x] Claims run against pwshpy 1.25.0 on Linux with an unreadable subfolder: the default listing
      logs `skipped (pass strict=True to raise instead)` and goes on; `strict=True` and the
      unreadable start path, with and without `recurse`, raise `NativeAccessDeniedError`. The empty
      drive is read from the code (`psutil_disk.py`, winerror 21) and not run here.
- [x] Skill gaps declined: the logger name, the exact exception type, the timing of a lazy raise and
      `strict` on an empty drive are in `help()` of each verb (the `get_volume` docstring says an
      empty drive is "left out in both modes"), and the page has to match its twin.
- [x] SKILL.md front matter unchanged.
- [x] ASCII only; present tense; no host names or private paths. One line of `errors.md` is over 100
      columns: the mirror check compares that page byte for byte with the released twin.
