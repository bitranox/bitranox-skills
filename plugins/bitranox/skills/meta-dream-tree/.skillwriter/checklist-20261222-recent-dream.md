# checklist - a recent dream of the same tree narrows this one

`dream_state.py due` names the newest dream of this tree from the last 7 days on stderr. Step 0c
says what a new dream does with that line.

- [x] Decisions: d-20261222-08dd06cb

## Verified

- [x] RED (opus, haiku; text only, the text without the new paragraph, the stderr line given):
      haiku ran steps 4 to 7 over the whole tree again; opus narrowed them, but marked the scope as
      its largest guess, and neither had a rule for a dream still running.
- [x] GREEN (opus, haiku): with results for steps 4 and 5 both narrowed those two and ran 6 and 7 in
      full; with only a manifest and a nap's commits both ran every step; with a session still
      running that dream both only captured.
- [x] Gaps the probes named and the text now closes: the running dream is checked first, a
      `manifest.json` is no result, the commit is recognised by its time stamp, the earlier
      dream's own edits do not count as changed, and step 7 is never narrowed.
- [x] The script: 18 new test cases, 8 red before the change; each of 6 mutations killed.
- [x] The added commands run on a real tree: `due` printed the line on stderr with the word and
      the exit code unchanged, and `git log --since` with the start time listed the commits.
- [x] `skill_decisions.py check`: 0 findings. No line over 100 columns, plain ASCII.
