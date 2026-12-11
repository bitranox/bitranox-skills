# checklist - move guards both ways, retiring a level, applier briefs, ref_map wording

"Before moving a fact" and memory-backend.md now say `move` refuses a down-move that dangles an
inbound ref AND an up-move that strands an outbound one; ref_map.py's help and output say the same.
memory-backend.md gains the procedure for retiring a level whose directory is deleted (no verb:
list, move the only-here slugs as one set to the surviving ancestor, delete, `--check-tree`).
upstream-propagation.md gains "Applying a batch through subagents".

Entries: E057, E081, E109.

- [x] Decisions: none - the rejected entry name-based-misplacement is untouched; no rule anchor
      changed.

## Verified

- [x] move CLI flags read from memory_engine.py (`--from-level`, `--to-level`, `--slug`,
      `--force`) and the topic-placed refusal (memory_engine.py:2145); topics.json `levels` read
      only per existing level (memory_engine.py topics-stale path).
- [x] ref_map tests (skills/meta-self-improve/tests) pass; `skill_decisions.py check`: 0 findings.
      Width and ASCII clean. on-invoke 17.4k unchanged.

## GREEN probe (haiku, text-only)

- [x] Answered: the retire order, s1+s3 to the surviving ancestor as one set, s2 needs nothing,
      leave topics.json, a sibling move is two moves.
- [x] Fixed: "(a target in the same `--slug` set ... does not count)" read two ways, and a target
      at the target level was unanswered; now "A cited fact moving in the same `--slug` set, one
      placed by topic, and one already at the target level or above are not refused."
- [x] Declined: "map both halves" (pre-existing wording, the next lines define them).
