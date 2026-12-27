# coding-performance-review: swap the first arm each round

Rules added: swap which arm goes first each round; no conclusion from the first round alone.

Executed before GREEN:
- No new measurement was made for this text. The ground is the source finding: the first round's
  first arm read slowest on all six metrics, and a 26 percent win in round one was within 2.6
  percent over three rounds.

Gaps declined:
- Which arm starts, and an odd number of rounds: either is fine once the order is swapped.
- Whether round one counts in the median: the text forbids only a conclusion from it alone.
- What to report when the arms overlap: the same step says a difference is then not real.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "goes first" and "warm-up" have
      zero hits. A behavioural RED cannot fail honestly on a machine whose memory store teaches the
      same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] The rule states no tool mechanism. The heading order A, B, B, A, A, B matches the body.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - a refinement of step 4; the anchored sentences are unchanged
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
