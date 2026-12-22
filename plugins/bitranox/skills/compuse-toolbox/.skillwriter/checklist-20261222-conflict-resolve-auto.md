# skill-writer checklist - compuse-toolbox (2026-12-22, conflict_resolve: automatic mode and parse check)

Decisions: none - the choices are about the scripts and stand in the Decisions blocks of their module docstrings

- [x] Step 0b: `show compuse-toolbox` read before the edit. The one-line-per-tool rule
      (d-20261126-6b023d25) holds: the row stays one line, the detail is in references/tools.md.
- [x] RED, retrieval scenario (nine conflict hunks after a rebase, most of them trivial; six
      questions, a quote or NONE each), the old row and section, opus and haiku: neither found a
      command that resolves the trivial hunks without a rule per hunk, nor a parse check.
- [x] GREEN, same questions, the new row and section, opus and haiku: both answered
      `--all auto`, the all-or-nothing refusal, `git checkout --conflict=diff3` for a hand-edited
      file, `--no-parse-check`, `auto-theirs-first`, and "Exit 0 is not proof that the merge is
      right".
- [x] GREEN on the final text, twelve questions (the six above plus one key with two values, a name
      used inside a string, a wildcard import, edits of two different base lines, a `.css` file,
      one key added in two hunks), opus and haiku: 24 of 24 answers right.
- [x] Skill gaps from GREEN, each decided:
      - a line both sides rewrote was not named as refused: closed, the section says so.
      - whether a YAML key counts as a named item: closed, "a key of a data file".
      - what a `file:` file holds: closed, "only the lines that replace that hunk, without
        markers".
      - edits outside the hunks under default markers: closed, "any edit anywhere in the file".
      - which edits count under `zdiff3` markers: closed, "`zdiff3` ones that differ from the diff3
        form"; run for both cases, and an edit is kept or the run refused, never dropped.
      - "newer entry on top" against "reads no dates": closed, the text says incoming.
      - "the three combine" against the refusal beside `auto`: closed, the condition stands there.
      - the row reads as if `auto` wrote the trivial hunks first: declined, the section states the
        all-or-nothing rule and the tool's refusal repeats it.
      - which rule to pick for a refused hunk, restoring hand edits, continuing the rebase, the
        directory of `scripts/`: declined, the reader's own call or stated by the skill's intro.
- [x] Every documented command was run in scratch repositories against the final scripts: `--list`,
      `--show N --json`, `--all auto`, `--all auto-theirs-first` with a `--hunk` rule after the diff3
      checkout, `--expect-hunks`, a result that does not parse, a hand-edited file, a CHANGELOG join.
- [x] The shape rules are pinned by tests, and each guard was removed in turn: every removal turned
      a test red.
- [x] Mechanical checks over the added lines: no split code span, no open fence, no version-history
      wording.
