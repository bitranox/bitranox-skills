# checklist - map promotion keys to paths, applier briefs for a subagent batch

Step 4 now gives the one-liner that maps candidate level paths to the opaque promotion-store keys
with the store's own `proj_key`, and says a key no path produces is another spelling, not a second
project. Step 7 points at the new "Applying a batch through subagents" paragraph in
meta-self-improve/references/upstream-propagation.md (receipt before dispatch, appliers invoke
meta-skill-writer, a checklist per skill with a changed SKILL.md).

Entries: E109, E168.

- [x] Decisions: none - the ledger holds no rule on the promotion store keys or on applier briefs.

## Verified

- [x] Key form read from hooks/self_improve_signals.py `proj_key` (sha1 of the abspath, first 16
      hex, symlinks not resolved) and `promotion_file`; the one-liner run against two real level
      paths printed one 16-hex key per path.
- [x] The gate's checklist trigger read from repo-gate.py `check_skill_review` (a changed SKILL.md
      only), and the reference text worded to match.
- [x] `skill_decisions.py show` before, `check` after: 0 findings. Width and ASCII checks clean.
      on-invoke 9.2k -> 9.4k.

## GREEN probe (haiku, text-only)

- [x] Answered: the command shape for the keys, "another spelling to find, not a second project"
      then hold, arm the receipt before dispatch and tell each applier to load meta-skill-writer.
- [x] Fixed: "each changed skill's `.skillwriter/`" read as covering a references-only change; now
      "a marketplace commit that changes a skill's `SKILL.md`".
- [x] Declined: `<plugin>` and Step 0 undefined in the excerpt (both defined in the full texts).
