# meta-skill-writer: a RED against the old source that loads the fixed one

Added under "Verify RED - Watch It Fail": how an arm that runs a new test on the unfixed checkout
imports the fixed tree instead, and how to pin and prove the import.

Executed before the text was written, with two trees holding a package of the same name:
- pytest's `pythonpath` setting beats `PYTHONPATH`: with `PYTHONPATH` at the old tree the test
  imported the new one, while `python -c` with the same environment imported the old one.
- `-o "pythonpath=<old>/src tests"` alone gives the old tree inside pytest and no package in a
  child; with `PYTHONPATH` as well, both are the old tree.
- An environment with an editable install of one checkout imports that checkout when the tests of
  the other one run.

Gaps declined:
- Separator of the setting's entries, the test file name, `-s`: pytest usage, not this rule.
- Which tree the `tests` entry points at: the one that holds the new test, which the reader decides.
- A child given its own `env` or working directory, and how to print inside a `-m` child: the text
  already asks for `__file__` inside such a child, which exposes both cases.
- What to do when the path is right and the test passes: the "Test passes?" line above it covers it.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no recorded
  decision is reversed, and `check` reports 0 findings on the edited text.
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): `pythonpath`,
  `editable install` and `__file__` have zero hits. No behavioural RED was run: the memory store
  on this machine already teaches the lesson, so an agent here cannot fail honestly.
- [x] GREEN: three application questions on `opus` (effort medium) with the edited text pasted
  inline, the report ending in a `Skill gaps` section; all three were answered from the text.
- [x] Every gap is declined above with its reason; the text did not change after the probe.
- [x] Width, fence, backtick and ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added.

- [x] Decisions: none - one addition; no alternative was weighed and rejected
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
