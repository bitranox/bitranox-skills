# coding-rust-use-modern-libraries: declare the features a crate uses

Rules added: declare every dependency feature in the crate that uses it; check each touched crate
alone and read the declaration.

Executed before GREEN:
- cargo 1.95.0, resolver 2: a crate using an undeclared feature passed `cargo check --workspace`
  because a sibling declared it, and failed `cargo check -p` with E0425.
- The same crate shape passed `cargo check -p` once another of its dependencies enabled the feature.

Gaps declined:
- Manifest syntax for a feature and how to find the gating feature: standard Cargo knowledge.
- Dev-dependencies, `--all-targets`, dependents of the touched crate: the workspace gate covers
  them.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "union of the features" and
      "cargo check -p" have zero hits. A behavioural RED cannot fail honestly on a machine whose
      memory store teaches the same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] Both Cargo claims were run in a scratch workspace, as listed above.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - one added bullet; no listed decision is touched and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
