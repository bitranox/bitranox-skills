# coding-python-use-modern-libraries: dream batch of 2026-12-26

Rules added: `click.Choice` and Enum names; the `--help` of a lazy click group.

Executed before GREEN:
- click 8.5.1: `click.Choice` over enums whose names and values differ, over names alone and over
  the values.
- A lazy group with a stub in `get_command` and the import in `resolve_command`, on `click.Group`
  8.5.1 and `rich_click.RichGroup` 1.9.9: `--help` lists both commands and imports nothing, a
  command runs with its options, an unknown name exits 2. An overridden `format_commands` is never
  called by `RichGroup`.

Gaps closed:
- The remedy covers `rich-click`, the library this skill recommends; `list_commands` is named.

Gaps declined:
- Method signatures and `None` for an unknown command: the ordinary `click.Group` API.
- A default value for the option, and the attribute name of the command object in its module:
  choices of the project.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed, and `skill_decisions.py check` reports 0 findings afterwards.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): every added rule's key term
      has zero hits. No behavioural RED arm was run.
- [x] GREEN: application questions on `opus` (effort medium), the edited text pasted inline, ending
      in a `Skill gaps` list; every answer was correct.
- [x] Every gap is closed or declined above.
- [x] The lazy-group passage was rewritten for `rich-click` and probed again on `opus`; the answers
  were correct. The clause naming `list_commands` was restored afterwards and is covered by the run
  above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added; the grep for them over the added
      lines had no hit.

- [x] Decisions: none - reference facts were added; no rule was reversed and no alternative rejected
- [x] Weak tier: the same text on `haiku`, text only, 7 questions over the changed text of this
      group, 7 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
