# checklist - process-agents-subagent-driven-development: writer skills in the implementer template

`implementer-prompt.md` gains a "Load These Skills First" section: the eight writer skills in
SKILL.md's order, the language-companion rule with one named example, skills the brief names for
the task's domain, the three skip conditions, and a line that the SUBAGENT-STOP note does not
exempt the writer. The report format asks for the skills loaded and each skip with its condition.
`references/reviewer-prompts.md` makes a fix dispatch copy that section, and SKILL.md's "Skills
Every Writer Loads" says the template carries the list. Three tests pin it: the template list
equals SKILL.md's, the skip conditions and report line exist, the fix dispatch copies the section.

Decisions: d-20261129-f80cd96e

## RED

- [x] Probe, opus and haiku, given the current `implementer-prompt.md` only, filled for a Python
      CSV-upload task: "which bitranox skills do you load before writing code?" Both answered
      NONE. Haiku added that the session's SUBAGENT-STOP note exempts a dispatched subagent from
      the skill-discovery rule, so nothing outside the template makes it load them.

## GREEN and fix rounds

- [x] GREEN, both tiers, same question on the new template: both listed all eight skills,
      quoted the governing line, kept all three skippable skills for the task (untrusted upload,
      PostgreSQL at run time, code change) and quoted the report line.
- [x] Gaps closed after GREEN: the language companion was unnamed (now one named example,
      checked: coding-refactoring's routing table names `bitranox:coding-python-refactoring`);
      domain skills for the task (load what the brief names); a skip reason could be vague (it
      names the condition that holds); the report line now matches that wording and says "none
      skipped" when nothing is skipped.
- [x] Final probe, both tiers, on the finished text: both named the Python companion; no new gap
      in the changed lines.

## Declined gaps

- [x] Order of "ask questions" and "load skills": both come before writing code, and the text
      says so for each; no conflict to resolve.
- [x] Proof that a skill was loaded: the Skill tool call is in the writer's transcript; the
      report lists names, as for every other report field.
- [x] The meta skill's "1% chance" rule against "skip only these three": the three are the only
      skips from this list; the meta skill governs other skills, untouched here.

## Checks

- [x] Both new tests turn RED under mutation_arm (a skill line dropped from the template; the
      section name dropped from the fix-dispatch sentence), and the files were restored.
- [x] `test_plan_executor_modes_text.py`: 17 passed. `skill_decisions.py check`: 0 findings.
      Added lines within 100 columns; no typographic tells.
