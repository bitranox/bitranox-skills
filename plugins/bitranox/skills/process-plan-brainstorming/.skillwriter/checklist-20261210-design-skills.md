# checklist - edit: a brainstorm that settles a design loads the design-side skills

When the brainstorm settles any part of a design (structure, data model, failure handling), it
loads coding-clean-architecture, coding-data-architecture and coding-failure-modes, plus
coding-resilience and coding-input-sanitization on their conditions, before proposing approaches
or the design.

Decisions: d-20261210-4895c692

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit.
- [x] Probe on the 12.6.0 text (claude -p, opus and haiku, an order-import service whose layers,
      data model and supplier-timeout handling are being settled): both tiers found no skill to
      load before proposing the design ("No routing to domain skills").
- [x] `test_plan_design_skills_text.py::test_a_brainstorm_that_settles_a_design_loads_the_same_skills_first`
      fails on the 12.6.0 text.

## GREEN

- [x] Probe on the edited text, opus and haiku: both quote the rule, load the three design skills
      and resilience for the supplier API, and leave input sanitization to its condition.
- [x] The test passes.

## REFACTOR

- [x] Gap closed: a brainstorm settling only one part of a design ("any part of a design");
      re-probed on both tiers, both load the three skills for a data-model-only brainstorm.
- [x] Declined: what counts as untrusted input (owned by coding-input-sanitization); keeping the
      two lists from drifting (the test pins both); loading the elephants-review questions and
      conflicts between the loaded skills (not part of this change); loading again in a later
      brainstorm (judgement left open).
- [x] Fix-round checks over the added lines: none over 100 columns, ASCII only;
      `skill_decisions.py check` 0 findings; on-invoke size 2.5k before, 2.7k after.
