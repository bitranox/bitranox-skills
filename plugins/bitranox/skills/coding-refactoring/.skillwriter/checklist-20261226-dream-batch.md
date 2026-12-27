# meta-skill-writer: reading a pure move with `git diff --color-moved`

Added to `references/refactoring-job.md`, "Splitting a module": how to read a move's diff for lines
that were changed on the way. Added to `SKILL.md`, step 3 of "Prove nothing observable moved": a
pointer to it.

Executed before the text was written:
- A 40-function file split in two, with one operator changed in a moved body: under `plain`,
  `blocks` and `zebra` the changed line is the only one left plain red or green on each side.
- A block moved once and pasted a second time: both copies carry a moved colour, so the duplicate
  shows nowhere as an added line.

Gaps closed: the base argument for a committed split, and names instead of a count, since one
duplicate plus one loss gives an equal count.

Gaps declined:
- `SKILL.md` names the short form of the command: it is the pointer, the reference holds the form.
- A command that lists definitions: it depends on the language.
- What to do with a real edit: "Keep the hats apart" in `SKILL.md` covers it.
- Reordered blocks and changed indentation: both show in the diff, and the page's size budget is
  spent.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; the two rejected
      decisions (an always-on simplifier, hard size gates) are untouched, and `check` reports 0
      findings on the edited text.
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): `color-moved` has zero hits. No
      behavioural RED was run: the memory store on this machine already teaches the lesson, so an
      agent here cannot fail honestly.
- [x] GREEN: three application questions on `opus` (effort medium) with the edited text pasted
  inline, the report ending in a `Skill gaps` section.
- [x] Every gap is closed or declined above.
- [x] After the fix round the same questions were re-run on the final text and answered from it.
- [x] `test_refactoring_skill_family_text.py` passes, both word budgets included.
- [x] Width, fence, backtick and ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added.

- [x] Decisions: none - one addition and its pointer; no alternative was weighed and rejected
- [x] Weak tier: the same text on `haiku`, text only, 6 questions over the changed text of these
      skills, 6 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
