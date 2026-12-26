# meta-skill-writer: a block placed below a top-level `exit`

Added under "Moving or renaming a function": why such a block is dead without a failure, how to find
the `exit` or `exec` that ends a script, where to insert, and how to record a failure.

Executed before or beside the text:
- A script with `exit "$rc"` followed by an `echo`: `bash -n` exits 0, the run prints nothing from
  the added line and exits 0; `shellcheck` reports SC2317 at info level, `shellcheck -S warning`
  exits 0.
- The `grep` on three scripts: it finds a plain `exit "$rc"`, an indented `exit` in a branch, and
  `main "$@"; exit $?`, which a pattern anchored at the line start misses.

Gaps closed: a redirect-only `exec` does not end a script; where to insert when nothing ends it;
every match is read, since the last one can sit in a function below the `exit` that ends the
script.

Gaps declined:
- Cleanup that must also run on an early exit: that is a trap, another subject.
- Running a deploy script safely to check one block: it depends on the script.
- A file with no `rc` convention: the text says to follow the file, and the reader sees what it
  does.
- Whether to report a function defined below the `exit`: outside this rule.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; it lists no
  rejected or removed decision, and `check` reports 0 findings on the edited text.
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): `SC2317` and `top-level exit`
  have zero hits. No behavioural RED was run: the memory store on this machine already teaches the
  lesson, so an agent here cannot fail honestly.
- [x] GREEN: three application questions on `opus` (effort medium) with the edited text pasted
  inline, the report ending in a `Skill gaps` section.
- [x] Every gap is closed or declined above.
- [x] After the fix round four questions were run on the final text and answered from it.
- [x] `test_refactoring_skill_family_text.py` passes.
- [x] Width, fence, backtick and ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added.

- [x] Decisions: none - one addition; no alternative was weighed and rejected
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
