# coding-input-sanitization: dream batch of 2026-12-26

Rules added: what an elevated process still reads from the account that started it, the relaunch
marker, creating a folder below a user-writable one.

Executed before GREEN:
- `PYTHONPATH` with a planted `sitecustomize.py` runs it; `python -I` does not, and `-I -m` does not
  find a package in the start folder.
- NOT run here: the Windows parts. The start folder, the launcher that honours `PYTHONPATH` and the
  junction rest on recorded Windows measurements, and the text gives the conditions of the first
  two. The endless relaunch with UAC off was found by reading code, not by running it.

Gaps closed:
- The program itself: an installation the user can write is the user's code.

Gaps declined:
- Windows API names, a named start folder, the channel for handing data on: this skill is
  language-neutral.
- `sudo` and its environment rules: they depend on the sudoers policy.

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
