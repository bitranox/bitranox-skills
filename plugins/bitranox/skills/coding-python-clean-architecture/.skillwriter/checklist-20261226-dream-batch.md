# coding-python-clean-architecture: dream batch of 2026-12-26

Rules added: the output envelope and exit-code traps of a CLI in `script-mode.md`, and the class
attribute of a slotted dataclass.

Executed before GREEN:
- click 8.5.1: the exception type and `str()` against `format_message()` for four usage errors; the
  group callback running first; the envelope built around `cli.main(...)` for all of them, unknown
  subcommand included.
- A closed reader: small output exits 120, click exits 1, the guarded flush returns the chosen code.
- `raise SystemExit("text")` exits 1. With `slots=True` the class attribute is a member descriptor;
  `dataclasses.fields()` holds the default.
- NOT run here: the bare `OSError` with `EINVAL` on Windows; it is a recorded measurement.

Gaps closed:
- The envelope for a usage error is built where `ClickException` is caught, not in a `parse_args`
  override.

Gaps declined:
- The exit code for a broken config or a crash: the table above the section decides it.
- `command` for an unknown subcommand, the shape of `type`, a closed stream, the code of a guarded
  writer: choices of the CLI.
- The slotted-dataclass sentence was not part of the probe; it states one measured fact.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed, and `skill_decisions.py check` reports 0 findings afterwards.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): every added rule's key term
      has zero hits, except `parse_args`, whose one hit is the argparse call in the script template.
      No behavioural RED arm was run.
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
