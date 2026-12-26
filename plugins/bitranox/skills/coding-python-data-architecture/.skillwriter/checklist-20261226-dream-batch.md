# coding-python-data-architecture: dream batch of 2026-12-26

Rules added: a cached property surviving `model_copy`, a redacted repr, the generated `__eq__` in a
pytest diff, raising outside the `except`.

Executed before GREEN:
- pydantic 2.14.4: the cached value and an unknown key after `model_copy(update=)`; the rebuild from
  `model_fields` and the revalidated copy, each with and without `by_name=True`, on a model with an
  aliased field, with `extra` at its default and at `forbid`; `model_fields_set` afterwards.
- The generated repr in an f-string, `pprint` and rich against `field(repr=False)`, a custom
  `__repr__` and `SecretStr`.
- pytest 9.2 at `-vv`, secrets read outside the assert: the generated `__eq__` printed them 8 times,
  a hand-written one 0 times.
- `from None` leaves `__context__` with the file's bytes; raising after the `except` leaves it
  `None`.

Gaps closed:
- Which copy recipe applies to a model with a cached property, and `by_name=True` for an aliased
  field.
- The secret case is named as the exception to keeping `__cause__`, here and in
  `references/validation-error-messages.md`.

Gaps declined:
- The pointer sentence in `references/validation-error-messages.md` was not part of the probe.
- Whether a given file can hold a secret, and the wording of the refusal: the author decides.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed, and `skill_decisions.py check` reports 0 findings afterwards.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): every added rule's key term
      has zero hits. No behavioural RED arm was run.
- [x] GREEN: application questions on `opus` (effort medium), the edited text pasted inline, ending
      in a `Skill gaps` list; every answer was correct.
- [x] Every gap is closed or declined above.
- [x] Passages changed because of a gap were probed again on `opus`; every answer was correct.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added; the grep for them over the added
      lines had no hit.

- [x] Decisions: none - reference facts were added; no rule was reversed and no alternative rejected
- [x] Weak tier: the same text on `haiku`, text only, 7 questions over the changed text of this
      group, 7 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
