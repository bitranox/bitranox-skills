# Checklist: coding-python-data-architecture - contribution batch 2026-12-11

- [x] Change: Sentence after the TypeAdapter paragraph pointing to the new
      references/annotations-at-runtime-and-contextmanager.md; short section on @contextmanager with
      -> Iterator[T] being reportDeprecated.
- [x] Entries: E161, E162
- [x] Decisions: none - additions only; rejected d-20261202-83d77542 (strict=True) untouched
- [x] Verified:
  - pyright 1.1.414 strict, pythonVersion 3.10: Iterator[T] under @contextmanager reports
    reportDeprecated; Generator[T, None, None] and Generator[T] pass.
  - Python 3.10 and 3.14: get_type_hints NameError on a TYPE_CHECKING-only name, resolved with the
    declaring module's namespace; on 3.14 without the __future__ import only format=FORWARDREF
    resolves it (the entry's fix alone does not).
- [x] GREEN probe (haiku, text-only): Applied: namespace fix at the reader, refused the pyright
      ignore. Gap fixed: annotationlib is now imported inside a 3.14 version branch.
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check coding-python-data-architecture`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
