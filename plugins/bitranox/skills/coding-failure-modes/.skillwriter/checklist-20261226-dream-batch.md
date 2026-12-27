# coding-failure-modes: a stored time in the future

Rules added: axis 4 covers a stored time that lies in the future: the range test for a cache, and
the kept original plus first sighting for a cooldown. The lead-in count is now six.

Executed before GREEN:
- A file dated one hour ahead read fresh under `age < 60` and not under `0 <= age < 60`.
- Clamp-and-save with one pass on a clock five hours behind acted again inside a six hour window;
  keeping the original time did not.

Gaps declined:
- A cooldown served from the sighting starts once more when the clock passes the stored time: it
  errs toward not repeating the action.
- A sighting that is itself in the future, and a file that stays dated ahead after a reload: a
  second clock fault on top of the first, left to the author.
- A send overwrites the stored time and clears the sighting: follows from "store when it happened".

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "in the future" and "clamp"
      have zero hits. A behavioural RED cannot fail honestly on a machine whose memory store teaches
      the same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] The freshness and clamp claims were run, as listed above; the first-sighting rule was walked
      through by the probe for a clock behind and a clock ahead, not run as code.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - an added case under an existing axis; the ten axes and the example policy are unchanged
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
