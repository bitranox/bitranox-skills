# skill-writer checklist - coding-python-use-modern-libraries (2026-12-12, declare pydantic-core too)

Change: the "JSON through pydantic-core" note told readers to declare `pydantic` and not
`pydantic-core`. It now says to declare both: `"pydantic>=2.14.4"` and a bare `"pydantic-core"`
with no version, and why each is written that way.

- [x] Receipt held; this agent loaded meta-skill-writer itself
- [x] Step 0b: the two live rejections (httpx2 status codes, Windows bare argv0) are unrelated;
      the live rule d-20261212-ece79e5b anchored the reworded sentence and is superseded
- [x] Claims executed: in a repo with a declared-dependency test, `pydantic` alone failed
      `test_every_runtime_import_is_a_declared_dependency` (`pydantic_core` imported, not
      declared); adding a bare `"pydantic-core"` passed the whole `make test`, and bmk's dependency
      update left the bare line without a version (read back from pyproject.toml after the gate)
- [x] RED (pre-edit text, headless `opus` and `haiku`): haiku declared `pydantic` only, which that
      test refuses; opus inferred the bare line itself and reported the text as conflicting
- [x] GREEN (edited text, both tiers): both declared `"pydantic>=2.14.4"` and a bare
      `"pydantic-core"`, quoting the new sentences for each reason
- [x] Skill gaps from GREEN, each closed or declined:
  - whether raising the `pydantic` floor is safe - declined: pydantic's own exact pin moves with
    it, the same way for every pydantic user; not specific to this note
  - other updaters than bmk - declined: the note states the mechanism (a floor that outruns the
    pin), which applies to any updater that raises floors
  - how a declared-dependency test maps module to distribution - declined: a property of that
    test, not of the dependency choice
- [x] Width check over the added lines prints nothing; fences balanced; ASCII only

Decisions: d-20261212-c7a67529
