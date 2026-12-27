# web-frontend-responsive-ux: value sliders on touch

Rules added: native range inputs jump on a tap and move on a scroll; `touch-action: pan-y`; a
drag-only overlay that moves by distance; keep the input and add buttons. SKILL.md routes "value
sliders" to the page.

Executed before GREEN:
- Headless Chromium 160 with touch, 390 px wide: taps beside the centre, a scroll from the handle
  with and without `pan-y`, the overlay with taps, a scroll and a 60 px drag. The figures in the
  text are from these runs.
- `preventDefault()` in `pointerdown` stopped the jump with a mouse and not on touch; cancelling
  `touchstart` stopped the jump and the scroll.
- Setting `value` from script fired neither `input` nor `change`.

Gaps declined:
- The distance formula, vertical and right-to-left sliders, button size and step: ordinary UI work.
- A mouse that leaves the overlay before the threshold: capturing earlier or a `pointerleave`
  handler solves it; the page is about touch.
- Other browsers: stated in the text as not measured.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): `type="range"`, "pointercancel"
      and "2.5.7" have zero hits. A behavioural RED cannot fail honestly on a machine whose memory
      store teaches the same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] Every browser claim was run in Chromium, as listed above; the WCAG number is the Dragging
      Movements criterion.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - the skill has no ledger entry on sliders and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
