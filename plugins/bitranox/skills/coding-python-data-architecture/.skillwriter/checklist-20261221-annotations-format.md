# Checklist 2026-12-21: reading annotations without resolving them

Change: `references/annotations-at-runtime-and-contextmanager.md` gains a section on reading a
signature or an annotation without resolving it on 3.14 and on the check before removing
`from __future__ import annotations`; its first example gains `import typing` and its version-gated
example an `else` branch. SKILL.md routes an `inspect.signature` `NameError` to the page.

- [x] Decisions: d-20261221-80c27f56
- [x] Ledger read first (`show --kind rejected,removed --full`): the one rejected entry
      (`validate_python(..., strict=True)`) is unrelated to this change.
- [x] Every snippet the change adds was executed on Python 3.14 and 3.15 against a module that
      imports `Mapping` only under `TYPE_CHECKING`: plain `inspect.signature(f)` raises
      `NameError: name 'Mapping' is not defined`; with `annotation_format=Format.FORWARDREF` the
      default reads `3`; `get_annotations(f, format=Format.STRING)["key"]` equals
      `'Mapping[int, str | bytes]'`. The removal claims were run too: with the future import
      `get_type_hints(f, globalns=ns)` and `inspect.signature(f)` succeed, without it both raise on
      3.14, `get_annotations(f)` with the default format raises on 3.14, and on 3.10 and 3.13 the
      module raises `NameError` at import.
- [x] RED (old page, headless `claude -p`, haiku and opus, `--setting-sources project`, no
      tools): both tiers answered NOT STATED to all three questions (signature default, annotation
      as written, check before removing the import).
- [x] GREEN (new page plus the SKILL.md paragraph, both tiers): Q1 to Q3 answered with the new
      calls and quoted their governing sentences; Q4 routed to the reference page by quoting the
      new SKILL.md clause.
- [x] Fix round 1 from GREEN gaps: the removal paragraph named three calls but said "both"; it
      gave no action per hit and was silent on 3.10 to 3.13. Closed with "all three raise", the
      per-hit forms, and the import-time failure on 3.10 to 3.13 (measured). Quote-back on both
      tiers quoted the new sentences.
- [x] Fix round 2: no rule for choosing FORWARDREF or STRING, and no remedy for a project still on
      3.10 to 3.13. Closed with the "Pick the form by what the caller needs" sentence and the
      keep-the-import clause. The final re-probe on both tiers quoted both; no new undecided gap.
- [x] Declined gaps: what a caller does with a `ForwardRef` it gets back (caller-specific, out of
      scope); combining `globalns` with `FORWARDREF` for real types (covered by the page's
      `get_type_hints(Record, globalns=ns, format=annotationlib.Format.FORWARDREF)` example);
      version branch versus keeping the import (compatible: the branch guards the calls, the import
      guards the module); direct `__annotations__` access and third-party readers (out of scope;
      SKILL.md covers `TypeAdapter`); "fix where read" versus "import at run time" (the page
      already scopes the second to an owned module read on purpose).
- [x] Width and fence check over the added lines: no line over 100 columns, ASCII only.
- [x] Tiers: haiku and opus, 4 rounds (RED, GREEN, two quote-backs), 8 cells.
