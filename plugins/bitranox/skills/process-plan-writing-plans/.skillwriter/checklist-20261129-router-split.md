# Review checklist: process-plan-writing-plans, schedule a skill split before it grows (2026-11-29)

Change covered: one bullet under File Structure. When a plan's tasks would take a SKILL.md past
about 10,000 on-invoke tokens (current size plus the text the plan adds), the plan schedules the
split as its own task before the tasks that add the text, per meta-skill-writer's size rule
(router plus companion skills when the bulk divides by language or domain, reference pages
otherwise); the later tasks write into the companion or page and the last re-measures.

Decisions: d-20261129-e72e296d

## Evidence

- [x] Step 0b ran: `show process-plan-writing-plans --kind rejected,removed --full` (1 entry:
      memory-bound-self-review numbers; unrelated) and `show process-plan-writing-plans`.
- [x] RED on the pre-edit text (all of the skill, `git show HEAD:`), opus and haiku: a plan task
      adding 4,000 tokens to an 8,000-token skill. Haiku: "SKILL C: NONE. It has no rule about
      skill token size."; opus: "A plan writer who follows only SKILL C would miss the split."
      Opus also proposed splitting first so the new text lands in its final place, which the
      bullet adopts.
- [x] GREEN on the edited text, both tiers: the split scheduled as its own task before the adding
      task, quoting "plan the split as its own task BEFORE the tasks that add the text"; Task 4
      writes into the companion or page.
- [x] Fix round: "measured size" became "current on-invoke size" (opus noted the threshold is the
      printed estimate, not request usage); the bullet reflowed to 100 columns.
- [x] Gaps declined: how to estimate the tokens of text not written yet (the bullet says to add
      it to the current size; a closer estimate is the author's call), and whether one Rust part
      on a language-neutral skill makes a family (left to meta-skill-writer's test).
- [x] Width and fence check over the added lines: nothing reported.
- [x] Size: ~9.9k on-invoke after the change (`plugin details`), still under the limit.
