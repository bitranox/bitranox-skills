# coding-rust-data-architecture: doc comment of an Option field

Rules added: the doc comment of a public `Option` field says what makes it `None` and what the code
then does.

Executed before GREEN:
- Nothing to run: it is a documentation rule. The probe applied it to a proxy field and rejected a
  comment that only restated the type.

Gaps declined:
- Private and `pub(crate)` fields: "public" sets the scope.
- Several causes of `None`: "which configuration or code path" covers a list.
- A second example with good wording: one bad example is enough for one bullet.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "doc comment" have zero hits. A
      behavioural RED cannot fail honestly on a machine whose memory store teaches the same lesson,
      so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] The rule states no tool mechanism.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - two sentences in an existing bullet; no listed decision is touched
- [x] Weak tier: the same text on `haiku`, text only, 6 questions over the changed text of these
      skills, 6 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
