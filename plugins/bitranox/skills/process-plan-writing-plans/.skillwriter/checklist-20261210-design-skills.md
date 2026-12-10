# checklist - edit: design skills before the tasks, and a Skills line per task

A plan that adds or changes code is written after loading coding-clean-architecture,
coding-data-architecture and coding-failure-modes (plus coding-resilience and
coding-input-sanitization on the executor's conditions), and each task names, on one
`**Skills:**` line, the coding skills it needs beyond the executor's standing list.

Decisions: d-20261210-d351a197, d-20261210-64280a8a

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit.
- [x] Probe on the 12.6.0 text (claude -p, opus and haiku, question: a plan for a Python service
      storing orders in Postgres and taking webhook input): both tiers answered that no line
      names a skill to load before writing tasks, and NOT STATED for what a task says about
      skills ("There is no "Skills:" field in the task template").
- [x] `test_plan_design_skills_text.py` fails on the 12.6.0 text (4 of its tests).

## GREEN

- [x] Probe on the edited text, opus and haiku: both list the five skills with the quoted
      "Before writing tasks for a plan that adds or changes code, load with the Skill tool"
      line, apply resilience (Postgres) and input sanitization (webhook), quote the
      `**Skills:**` rule and the template line, and quote the documentation-only skip.
- [x] `test_plan_design_skills_text.py` passes, including the section ending inside the first
      19,700 body characters.

## REFACTOR

- [x] Gap closed: whether the Skills line repeats the design skills ("which already holds the
      five above").
- [x] Gap closed: a documentation-only plan read as a writer loading nothing (now "The author of
      a documentation-only plan loads none of them").
- [x] Gap closed: the Remember bullet's REQUIRED-marker rule beside the new Skills line; it now
      sends coding skills to the Skills line and other skills to the REQUIRED marker.
- [x] Declined: the Python targets of each router (each router skill names its companions);
      which framework or library skill exists (a judgement per plan); what counts as untrusted
      input (owned by coding-input-sanitization); a Skills line in a documentation-only plan's
      tasks (the line's own text allows `none`); load order against Global Constraints (the
      section sits before File Structure, judgement left open).
- [x] Re-probe on the final text, opus and haiku: no new undecided gap.
- [x] Fix-round checks over the added lines: none over 100 columns, ASCII only;
      `skill_decisions.py check` 0 findings; on-invoke size 10.6k before, 11.1k after.
