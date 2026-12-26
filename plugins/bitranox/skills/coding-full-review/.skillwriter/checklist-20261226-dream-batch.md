# coding-full-review: every language, generated files, finding ids

Rules added: each reviewer loads the companion of every language in the change and returns what it
read; generated files are told by their marker, never by directory; findings carry ids that are
listed from the file before the fix and before the report.

Executed before GREEN:
- The skills directory was listed: Bash companions exist for input sanitization, clean architecture
  and refactoring, Python and Rust ones for the reviewer skills named in the ledger.
- The text tests of this skill passed on the final text, the compaction size limit included.

Gaps declined:
- A generator outside the range or third-party, and generated files without a marker: they stay with
  the reviewers as ordinary files, which loses nothing.
- Rating after a merge, and the form of "marked for the report": the coordinator's judgement.
- "Rows 1-9" against "reviewers 1-8": an excerpt artifact; row 9 is the stage 2 consistency
  reviewer.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "EVERY language", "@generated",
      "R3-2" and "grep" have zero hits. A behavioural RED cannot fail honestly on a machine whose
      memory store teaches the same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] The companion list was checked against the skills directory.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - the stages, the reviewer table and the fixer rules are unchanged
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
