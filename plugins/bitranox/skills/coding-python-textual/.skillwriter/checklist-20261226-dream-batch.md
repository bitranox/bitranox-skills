# coding-python-textual: dream batch of 2026-12-26

Rules added: `scroll_to` and `immediate=True`, the alpha of a disabled option, the font size of an
exported picture, waiting for a refit after `resize_terminal`.

Executed before GREEN:
- textual 8.2.8: `scroll_y` read in the same turn with and without `immediate=True`; the resolved
  style of a disabled option (alpha 0.38).
- The export: rich's `export_svg` fixes the character height at 20 and derives each x from it (read
  in the source).
- A refit delayed by 0.3 s: one `pause()` reads 80, the bounded wait reads 50; with `call_later` one
  `pause()` already reads 50.

Gaps closed:
- The widget's own width is already new after one `pause()`, so the loop cannot end at the old
  width.

Gaps declined:
- Full CSS for the option classes and the loop's numbers: each app has its own.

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
- [x] Weak tier: the same text on `haiku`, text only, 6 questions over the changed text of these
      skills, 6 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
