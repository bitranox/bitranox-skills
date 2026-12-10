# Subagent-Driven Development: a worked example and the trade-offs

Supporting reference for `SKILL.md`. It shows one plan run end to end and what the method
costs against executing the plan yourself (Attended Mode in `SKILL.md`).

## Example Workflow

```
You: I'm using Subagent-Driven Development to execute this plan.

[Read plan file once: docs/plans/feature-plan.md]
[Create todos for all tasks]

Task 1: Hook installation script

[Run task_brief.py for Task 1; dispatch implementer with brief + report paths + context]

Implementer: "Before I begin - should the hook be installed at user or system level?"

You: "User level (~/.config/app/hooks/)"

Implementer: "Got it. Implementing now..."
[Later] Implementer:
  - Implemented install-hook command
  - Added tests, 5/5 passing
  - Self-review: Found I missed --force flag, added it
  - Committed

[Read the report file: gate line ALL GATES PASSED, gate file newer than BASE]
[Record Task 1 in the progress ledger: gate checked]

Task 2: Recovery modes

[Run task_brief.py for Task 2; dispatch implementer with brief + report paths + context]

Implementer: [No questions, proceeds]
Implementer:
  - Added verify/repair modes
  - 8/8 tests passing
  - Self-review: All good
  - Committed

[Read the report file: gate line ALL GATES PASSED, gate file newer than BASE]
[Record Task 2 in the progress ledger: gate checked]

...

[After all tasks]
[Run review_package.py MERGE_BASE HEAD, dispatch the final 11-lens reviewer with the printed path]
Final reviewer: DEFECTS:
  - Important: Missing progress reporting (design says "report every 100 items")
  - Important: --json flag added, not in the plan and recorded nowhere
  - Minor: magic number (100)
[Run each Important finding's input: both confirmed]
[Dispatch ONE fix subagent with the confirmed list]
Fixer: added progress reporting, removed --json flag, each with a test that fails without the fix
[Check the fixer's diff against each finding; name the Minor in the final message]

[Quality mode only: dispatch the four dedicated skill reviewers together, confirm their
 findings, ONE fix subagent for the confirmed Critical and Important ones]

[Dispatch failure-modes reviewer over the whole branch]
Failure-modes reviewer: variant table (path), one finding rated Medium
[Run the finding's input: the code handles it, nothing to fix; named in the final message]

[Dispatch the fix-diff reviewer over the last fix round that committed (here the final review's),
 from the commit that fixer started from]
Fix-diff reviewer: one Minor (a docstring still names the removed --json flag)
[Confirmed; Minor, so named in the final message, not fixed]

Done!
```

## Advantages

**vs. Manual execution:**
- Subagents follow TDD naturally
- Fresh context per task (no confusion)
- Context-isolated (each task gets its own context; no cross-task confusion). Note this is
  NOT a licence to run implementers concurrently - see "Dispatch multiple implementation
  subagents in parallel" under Red Flags in SKILL.md; the isolation is per-task, not per-worktree.
- Subagent can ask questions (before AND during work)

**vs. Attended Mode:**
- Continuous progress (no waiting between batches)
- Independent reviews of the whole branch at the end, without your partner reading every batch

**Efficiency gains:**
- Controller curates exactly what context is needed; bulk artifacts move
  as files, not pasted text
- Subagent gets complete information upfront
- Questions surfaced before work begins (not after)

**Quality gates:**
- Self-review catches issues before handoff
- You check every report's gate line and gate evidence before the next dispatch
- The final review checks the whole branch against the design and the plan, on 11 lenses
- Quality mode adds four dedicated skill reviews of the whole branch
- The failure-modes review finds variants that span tasks
- The fix-diff review reads the last fix round, which no other reviewer reads

**Cost:**
- More subagent invocations (an implementer per task, the reviewers and fixers at the end)
- Controller does more prep work (extracting all tasks upfront)
- No reviewer reads a task before the next one starts, so a defect surfaces at the end reviews
