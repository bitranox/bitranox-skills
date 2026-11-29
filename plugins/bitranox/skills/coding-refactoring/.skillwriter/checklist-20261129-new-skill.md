# checklist - new skill: coding-refactoring (language-neutral router)

When to refactor inside a task, keeping refactors apart from behaviour changes, a written
definition of behaviour, the proof steps (pinned behaviour, a mutation that must go red, same test
ids after), differing duplicates, what a rename or move must reach, dead code, auto-fixers.

Decisions: d-20261129-ca34491a, d-20261129-f8a2c43a, d-20261129-71a0eb47, d-20261129-69033035

## RED

- [x] Catalogue survey first (opus subagent, 11 sources: code-simplifier agent, built-in /simplify,
      code-modernization plugin, rohitg00 toolkit commands and agents, brooks-lint, AgentSys
      deslop, Google small CLs, Fowler preparatory refactoring); anthropics/skills and two awesome
      lists hold no refactoring skill. Rules taken and rules rejected are in the ledger.
- [x] Baseline probes WITHOUT skill text, opus and haiku, a Python and a Rust implementer scenario
      (4 cells). Both tiers left the unrelated items alone and refused the repo-wide fixers, but
      each invented its own place for skipped candidates (report, TODO, tracker, docs file), haiku
      proved the TASK and not the refactor when asked how it proves a refactor, and haiku called
      `too_many_arguments` pedantic (it is a default lint, measured).

## GREEN

- [x] Retrieval probes with router plus companion, two rounds, opus and haiku (8 cells): round
      two 0 NONE answers on three of four cells, one on round one.
- [x] Routing probe, 10 tasks over 12 skill descriptions, opus and haiku (20 cells): every
      refactoring task reached its language companion on both tiers; opus loaded the router with
      it 8 of 8 times, haiku 6 of 8 (the companion's first paragraph sends the reader to the
      router); consistency, performance and data-architecture tasks loaded no refactoring skill.
- [x] Family test `test_refactoring_skill_family_text.py` passes.

## REFACTOR

- [x] Round one closed: backlog location, script homes and the `--cmd` mode of `mutation_arm.py`,
      the project's own gate as "full gate", fixer output under the same scope rule, a task that
      itself changes an interface (report and ask, carry on with the rest), a bug found while
      implementing.
- [x] Round two closed: the backlog line format inline, `mutation_arm.py --mutate FILE OLD NEW`
      syntax, "published" defined, preparatory vs ride-along size.
- [x] Declined: a severity scale for found bugs (the reporting rule is the same); a test for
      "smaller or safer" (judgement, stated as such); TDD order for the task's own change
      (bitranox:process-test-driven-development).
- [x] ASCII only; lines fit 100 columns; `skill_decisions.py check` 0 findings.
