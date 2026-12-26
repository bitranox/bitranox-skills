# coding-python-input-sanitization: dream batch of 2026-12-26

Rules added: `Decimal.is_finite`, a command printed for pasting, `shlex.split` against
`shlex.quote`, a root job walking a tree other accounts can write.

Executed before GREEN:
- `math.isfinite` on `Decimal("1E+999")` and on `10**400`.
- repr, `shlex.quote` and the `\xNN` form of a hostile name through a real `bash -c`: only repr ran
  the command.
- `os.fwalk`, `os.chmod(dir_fd=)`, `O_PATH | O_NOFOLLOW` on a symlink, chmod through
  `/proc/self/fd`, a hard link's `st_nlink`.

Gaps closed:
- The walk starts at the opened root; an entry failing the `fstat` check counts as skipped; the
  Decimal test names its value.

Gaps declined:
- The depth number, other errno values, directories' own modes, systems other than Linux, an int
  check: left to the program.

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
- [x] Weak tier: the same text on `haiku`, text only, 7 questions over the changed text of this
      group, 7 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
