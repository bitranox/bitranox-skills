# meta-skill-writer: cutting decorated code by AST, and a re-export before `ruff --fix`

Added under "Moving or renaming a name": the start line of a decorated definition, and the order of
re-export, `__all__` and `ruff --fix`.

Executed before or beside the text:
- `ast.get_source_segment` and `node.lineno` on a decorated function begin at the `def` line.
- The `min([...])` expression on a class under a multi-line decorator and a second one gives the
  first decorator's line; on an undecorated function it gives the `def` line. Cutting from it to
  `end_lineno` returns the whole class; deleting from `node.lineno` leaves both decorators in
  front of the next function.
- `ruff check --isolated --fix` deletes an imported name that is used nowhere, and keeps it when
  `__all__` lists it.

Gaps declined:
- `end_lineno` inclusive and the slice conversion: standard `ast`, and the probe wrote them
  correctly.
- Where a bad deletion shows, comments above the decorator, finding the needed imports, a module
  without `__all__`: the reader's judgement on the file at hand; the full gate follows every move.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; it lists no
  rejected or removed decision, and `check` reports 0 findings on the edited text.
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): `decorator_list` and
  `get_source_segment` have zero hits; `F401` has one, in the ruff section, about the unsafe fix
  in `__init__.py`, not the fix in an ordinary module. No behavioural RED was run: the memory
  store on this machine already teaches the lesson, so an agent here cannot fail honestly.
- [x] GREEN: four application questions on `opus` (effort medium) with the edited text pasted
  inline, the report ending in a `Skill gaps` section; all four were answered from the text.
- [x] Every gap is declined above with its reason; the wording did not change after the probe.
- [x] `test_refactoring_skill_family_text.py` passes.
- [x] Width, fence, backtick and ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added.

- [x] Decisions: none - two additions; no alternative was weighed and rejected
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
