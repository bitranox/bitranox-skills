# checklist - edit: coding-clean-architecture joins the writer skills

"Skills Every Writer Loads" and implementer-prompt.md's "Load These Skills First" gain
`bitranox:coding-clean-architecture`; a task that changes no code (documentation only) skips it,
like TDD, so the template's skips are four.

Decisions: d-20261210-13214783, d-20261210-f6d9e3c9

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit.
- [x] Probe on the 12.6.0 text (claude -p, opus and haiku; the writer section and the template
      section): both list eight skills for a new repository class in a layered Python service;
      haiku answers NOT STATED for coding-clean-architecture and names "no skill for layered
      architecture" as a gap.
- [x] `test_plan_executor_modes_text.py` fails on the 12.6.0 text (4 tests).

## GREEN

- [x] Probe on the edited text, opus and haiku: both list nine skills including
      coding-clean-architecture, and for a README-only task skip TDD and clean architecture with
      the quoted line.
- [x] `test_plan_executor_modes_text.py` passes; the two lists stay equal and in order.

## REFACTOR

- [x] Declined: the probe's "misplaced heading" gap (an artifact of the excerpt, which ran into
      the Lens Review heading); Python targets of each router (each router names its companions);
      a README task still loading the five unskippable skills (the list's skip rule is unchanged
      apart from this addition).
- [x] Lens Review and Dedicated Skill Reviews left unchanged: the decision adds the skill to the
      writers' list only. The final whole-branch reviewer loads the writers' list, so it loads
      the skill too.
- [x] Fix-round checks over the added lines: none over 100 columns, ASCII only; the reflowed
      paragraph keeps the anchor of the superseded entry; `skill_decisions.py check` 0 findings;
      on-invoke size 25.4k before, 25.5k after; "Skills Every Writer Loads" still ends inside the
      first 20,000 body characters.
